"""Incidents API — create from call, dispatch, resolve, details."""
import json
import logging
from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Call, Dispatch, Incident, IncidentEvent, Route, Unit
from ..schemas.ai import AIAnalysis
from ..schemas.incident import DispatchRequest, IncidentAnalyzeRequest, IncidentCreate, IncidentOut
from ..services import ai_engine, dispatch_engine, gis_engine, road_graph
from ..services.api_helpers import incident_to_out
from ..services.gis_engine import routing_status
from ..services.scenario_engine import scenario_point_for
from ..services.simulation_engine import sim
from ..ws import emit

logger = logging.getLogger("skynet.api.incidents")
router = APIRouter(prefix="/api/incidents", tags=["incidents"])


@router.get("/events")
def list_events(limit: int = 200, db: Session = Depends(get_db)):
    """Journal of system events (latest first)."""
    evs = (
        db.scalars(select(IncidentEvent).order_by(IncidentEvent.id.desc()).limit(min(limit, 500))).all()
    )
    return [
        {
            "id": e.id,
            "incident_id": e.incident_id,
            "type": e.event_type,
            "message": e.message,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in reversed(evs)
    ]


@router.get("/reports")
def list_reports(db: Session = Depends(get_db)):
    """Resolved incidents with their reward (ОТЧЁТЫ)."""
    from ..api.shift import PAYOUT_BY_PRIORITY

    units = {u.id: u for u in db.scalars(select(Unit)).all()}
    dispatches = db.scalars(select(Dispatch)).all()
    resolved = [
        i
        for i in db.scalars(select(Incident).order_by(Incident.resolved_at.desc())).all()
        if i.status == "resolved"
    ]
    out = []
    for i in resolved:
        inc_dispatches = [d for d in dispatches if d.incident_id == i.id]
        needed = [s for s in dispatch_engine.required_services(i) if s in dispatch_engine.SERVICE_TYPES]
        done = {units[d.unit_id].type for d in inc_dispatches if d.status in ("on_scene", "returned") and d.unit_id in units}
        missing = [s for s in needed if s not in done]
        payment = PAYOUT_BY_PRIORITY.get(i.priority, 300)
        rep = 1 if missing else 3
        out.append(
            {
                "id": i.id,
                "category": i.category,
                "priority": i.priority,
                "location_text": i.location_text,
                "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None,
                "payment": payment,
                "rep_reward": rep,
                "services_missing": missing,
                "units": [units[d.unit_id].name for d in inc_dispatches if d.unit_id in units],
            }
        )
    return out

# Server-side allowed transitions (single source of truth)
ALLOWED_TRANSITIONS = {
    "new": {"analyzing", "awaiting_dispatch", "dispatched", "resolved"},
    "analyzing": {"awaiting_dispatch", "dispatched", "resolved"},
    "awaiting_dispatch": {"dispatched", "resolved"},
    "dispatched": {"responding", "awaiting_dispatch", "resolved"},
    "responding": {"resolved"},
    "resolved": set(),
}


def _set_status(db: Session, inc: Incident, new_status: str, reason: str) -> None:
    if new_status not in ALLOWED_TRANSITIONS.get(inc.status, set()):
        raise HTTPException(
            status_code=409,
            detail=f"Запрещённый переход статуса: {inc.status} → {new_status} ({reason})",
        )
    inc.status = new_status


@router.post("/analyze", response_model=AIAnalysis)
async def analyze_incident_text(body: IncidentAnalyzeRequest):
    """Standalone AI triage analysis of emergency text + optional dialogue."""
    return await ai_engine.analyze(body.text, body.dialogue, body.language)


@router.post("", response_model=IncidentOut, status_code=201)
async def create_incident(body: IncidentCreate, db: Session = Depends(get_db)):
    """Create an incident from a call (uses latest AI analysis)."""
    call = db.get(Call, body.call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    if call.incident_id is not None:
        raise HTTPException(status_code=409, detail="Для этого обращения происшествие уже создано")

    analysis = json.loads(call.analysis) if call.analysis else None
    if analysis is None:
        # Run analysis on the fly if it was never done
        analysis = (await ai_engine.analyze(call.text, [], call.language)).model_dump()

    lat = body.latitude if body.latitude is not None else analysis.get("latitude")
    lng = body.longitude if body.longitude is not None else analysis.get("longitude")
    loc_text = body.location_text
    pt = scenario_point_for(db, call)
    if lat is None and pt:
        lat, lng, loc_text = pt[0], pt[1], pt[2] or loc_text
    if lat is None or lng is None:
        raise HTTPException(
            status_code=422,
            detail="Не указана координата: выберите точку на карте или ответьте на уточняющие вопросы",
        )
    if not gis_engine.in_bounds(lat, lng):
        raise HTTPException(
            status_code=422,
            detail="Координата вне пределов демонстрационной области Кызылорды",
        )

    inc = Incident(
        description=call.text[:2000],
        category=analysis.get("category", "other"),
        priority=analysis.get("priority", "medium"),
        language=analysis.get("language", call.language),
        summary=body.summary or analysis.get("summary"),
        location_text=loc_text or analysis.get("location_text"),
        latitude=lat,
        longitude=lng,
        status="awaiting_dispatch",
        services_required=json.dumps(analysis.get("required_services", []), ensure_ascii=False),
        ai_engine=analysis.get("engine", "fallback"),
        is_demo=True,
    )
    db.add(inc)
    db.flush()
    call.incident_id = inc.id
    call.status = "linked"
    dispatch_engine.add_event(db, inc.id, "incident_created", f"Происшествие создано: {inc.summary or inc.description[:80]}")
    dispatch_engine.add_event(db, inc.id, "ai_analysis", f"AI-анализ ({inc.ai_engine}): {inc.category}/{inc.priority}, службы: {', '.join(json.loads(inc.services_required or '[]'))}")
    db.commit()
    db.refresh(inc)
    logger.info("Incident #%d created (%s/%s)", inc.id, inc.category, inc.priority)
    await emit("incident_created", incident_to_out(db, inc))
    return incident_to_out(db, inc)


@router.get("", response_model=list[IncidentOut])
def list_incidents(db: Session = Depends(get_db)):
    incidents = db.scalars(select(Incident).order_by(Incident.created_at.desc())).all()
    return [incident_to_out(db, i) for i in incidents]


@router.get("/{incident_id}", response_model=IncidentOut)
def get_incident(incident_id: int, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident_to_out(db, inc)


@router.get("/{incident_id}/recommend")
async def recommend_units(incident_id: int, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return await dispatch_engine.recommend(db, inc)


@router.post("/{incident_id}/dispatch")
async def dispatch(incident_id: int, body: DispatchRequest, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    new_dispatches = await dispatch_engine.dispatch_units(db, inc, body.unit_ids, mode=body.mode)
    units_out = []
    for d in new_dispatches:
        units_out.append({"dispatch_id": d.id, "unit_id": d.unit_id, "eta_sec": d.estimated_sec, "distance_m": d.distance_m, "route_method": d.route_method, "route_mode": d.route_mode})
        await emit("unit_dispatched", {"dispatch": {k: getattr(d, k) for k in ("id", "incident_id", "unit_id", "status", "estimated_sec", "distance_m", "route_method", "route_mode")}, "incident_id": inc.id})
        await emit("route_created", {"dispatch_id": d.id, "incident_id": inc.id, "unit_id": d.unit_id, "distance_m": d.distance_m, "eta_sec": d.estimated_sec, "mode": d.route_mode})
    await emit("incident_updated", incident_to_out(db, inc))
    return {"dispatched": units_out, "incident": incident_to_out(db, inc)}


@router.post("/{incident_id}/dispatch-all")
async def dispatch_all(incident_id: int, db: Session = Depends(get_db)):
    """ОТПРАВИТЬ ВСЕХ: dispatch every recommended unit in one click."""
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    rec = await dispatch_engine.recommend(db, inc)
    unit_ids = [r["unit_id"] for r in rec["recommendations"]]
    if not unit_ids:
        raise HTTPException(status_code=409, detail="Нет доступных подразделений для назначения")
    new_dispatches = await dispatch_engine.dispatch_units(db, inc, unit_ids)
    for d in new_dispatches:
        await emit("unit_dispatched", {"dispatch": {k: getattr(d, k) for k in ("id", "incident_id", "unit_id", "status", "estimated_sec", "distance_m", "route_method")}, "incident_id": inc.id})
    await emit("incident_updated", incident_to_out(db, inc))
    return {"dispatched": [d.unit_id for d in new_dispatches], "warnings": rec["warnings"]}


@router.post("/{incident_id}/dispatch/{dispatch_id}/cancel")
async def cancel_dispatch(incident_id: int, dispatch_id: int, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    d = db.get(Dispatch, dispatch_id)
    if inc is None or d is None:
        raise HTTPException(status_code=404, detail="Not found")
    unit = db.get(Unit, d.unit_id)
    dispatch_engine.cancel_dispatch(db, inc, d)
    await emit("dispatch_cancelled", {"incident_id": inc.id, "dispatch_id": d.id, "unit_id": d.unit_id})
    await emit("incident_updated", incident_to_out(db, inc))
    return {"ok": True, "unit": unit.name if unit else d.unit_id}


@router.post("/{incident_id}/resolve", response_model=IncidentOut)
async def resolve(incident_id: int, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if inc.status == "resolved":
        raise HTTPException(status_code=409, detail="Already resolved")
    dispatch_engine.resolve_incident(db, inc)
    db.refresh(inc)
    out = incident_to_out(db, inc)
    logger.info("Incident #%d resolved (score=%s)", inc.id, (out.get("mission_result") or {}).get("score"))
    await emit("incident_resolved", out)
    await emit("mission_completed", out.get("mission_result") or {"incident_id": inc.id})
    return out


# ---------------------------------------------------------------------------
# Smart routing: route options (Route A/B/C) + manual route selection
# ---------------------------------------------------------------------------
@router.get("/{incident_id}/route-options")
async def route_options(incident_id: int, unit_id: int | None = None, db: Session = Depends(get_db)):
    """Compare road routes for a unit (given or the top recommended one):
    FASTEST / SHORTEST / OPTIMAL + alternatives, with distances and ETA.
    ETAs are SIMULATION estimates from the demo road network."""
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if inc.latitude is None or inc.longitude is None:
        raise HTTPException(status_code=422, detail="Incident has no coordinates")
    unit: Unit | None = db.get(Unit, unit_id) if unit_id else None
    if unit_id and unit is None:
        raise HTTPException(status_code=404, detail="Unit not found")
    if unit is None:
        rec = await dispatch_engine.recommend(db, inc)
        if not rec["recommendations"]:
            raise HTTPException(status_code=409, detail="Нет доступных подразделений для расчёта маршрута")
        unit = db.get(Unit, rec["recommendations"][0]["unit_id"])
    opts = await gis_engine.compare_routes(
        (unit.latitude, unit.longitude),
        (inc.latitude, inc.longitude),
        blocked_edges=sim.blocked_edges(),
        unit_speed_kmh=unit.speed_kmh,
        sim_speed=sim.speed,
    )
    if not opts:
        raise HTTPException(status_code=422, detail="Дорожный маршрут недоступен — используйте резервный режим")
    return {
        "incident_id": inc.id,
        "unit_id": unit.id,
        "unit_name": unit.name,
        "unit_type": unit.type,
        "from": [round(unit.latitude, 6), round(unit.longitude, 6)],
        "to": [inc.latitude, inc.longitude],
        "options": opts,
        "routing": routing_status(),
    }


class SelectRouteRequest(BaseModel):
    points: list[list[float]]  # [[lat, lng], ...] from route-options
    mode: str = "optimal"      # fastest|shortest|optimal|alternative_N


@router.post("/dispatches/{dispatch_id}/select-route")
async def select_route(dispatch_id: int, body: SelectRouteRequest, db: Session = Depends(get_db)):
    """Dispatcher picks one of the offered routes; the unit follows it."""
    d = db.get(Dispatch, dispatch_id)
    if d is None:
        raise HTTPException(status_code=404, detail="Dispatch not found")
    if d.status != "en_route":
        raise HTTPException(status_code=409, detail=f"Dispatch is {d.status}")
    if len(body.points) < 2:
        raise HTTPException(status_code=422, detail="Route must have at least 2 points")
    unit = db.get(Unit, d.unit_id)
    if unit is None:
        raise HTTPException(status_code=404, detail="Unit not found")
    dist = sum(road_graph._hav(p1[0], p1[1], p2[0], p2[1]) for p1, p2 in zip(body.points, body.points[1:]))
    eta_val = round(dist / (unit.speed_kmh / 3.6), 0) if unit.speed_kmh else None
    provider = "road_network_blocked" if sim.blocked_edges() else "road_network_demo"
    route_row = Route(
        unit_id=unit.id,
        incident_id=d.incident_id,
        geometry=json.dumps({"type": "LineString", "coordinates": [[p[1], p[0]] for p in body.points]}),
        distance=round(dist, 1),
        duration=eta_val or 0.0,
        route_type=body.mode,
        routing_provider=provider,
    )
    db.add(route_row)
    db.flush()
    d.route_points = json.dumps(body.points)
    d.distance_m = round(dist, 1)
    d.traveled_m = 0.0
    d.route_method = provider
    d.route_mode = body.mode
    d.route_id = route_row.id
    d.estimated_sec = eta_val
    dispatch_engine.add_event(db, d.incident_id, "route_selected", f"Маршрут {body.mode.upper()} выбран диспетчером для {unit.name}")
    db.commit()
    await emit(
        "route_updated",
        {
            "dispatch_id": d.id,
            "unit_id": unit.id,
            "unit_name": unit.name,
            "incident_id": d.incident_id,
            "points": body.points,
            "distance_m": d.distance_m,
            "eta_sec": d.estimated_sec,
            "mode": body.mode,
        },
    )
    return {"ok": True, "dispatch_id": d.id, "distance_m": d.distance_m, "eta_sec": d.estimated_sec, "mode": body.mode}
