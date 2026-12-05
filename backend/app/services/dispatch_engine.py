"""Dispatch Engine — unit recommendation, assignment, cancellation, resolution.

Server-side invariants:
  * one unit can serve at most ONE active incident (double dispatch -> 409);
  * status transitions are validated here, not in the UI;
  * every action is journaled in incident_events and broadcast via WS.
"""
import json
import logging
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Dispatch, Incident, IncidentEvent, Route, Unit
from . import gis_engine
from .economy import incident_payout, incident_rep

logger = logging.getLogger("skynet.dispatch")

ACTIVE_INCIDENT_STATUSES = {"new", "analyzing", "awaiting_dispatch", "dispatched", "responding"}
SERVICE_TYPES = {"fire", "ambulance", "police", "rescue"}


def add_event(db: Session, incident_id: int | None, event_type: str, message: str, data: dict | None = None) -> IncidentEvent:
    ev = IncidentEvent(
        incident_id=incident_id,
        event_type=event_type,
        message=message,
        data=json.dumps(data, ensure_ascii=False) if data else None,
    )
    db.add(ev)
    db.flush()
    return ev


def required_services(incident: Incident) -> list[str]:
    try:
        return json.loads(incident.services_required or "[]")
    except json.JSONDecodeError:
        return []


async def recommend(db: Session, incident: Incident) -> dict:
    """Nearest available unit per required service by ROAD ROUTE ETA + alternatives + reasoning."""
    from .simulation_engine import sim

    if incident.latitude is None or incident.longitude is None:
        raise HTTPException(status_code=422, detail="Incident has no coordinates")
    needed = [s for s in required_services(incident) if s in SERVICE_TYPES] or ["police"]
    blocked = sim.blocked_edges()
    recs = []
    warnings = []
    for svc in needed:
        units = db.scalars(
            select(Unit).where(Unit.type == svc, Unit.status == "available")
        ).all()
        if not units:
            warnings.append(f"Нет свободных подразделений типа «{svc}»")
            continue
        evaluated = []
        for u in units:
            route = await gis_engine.build_route(
                (u.latitude, u.longitude),
                (incident.latitude, incident.longitude),
                mode="optimal",
                blocked_edges=blocked,
            )
            eta = route["distance_m"] / (u.speed_kmh / 3.6) if u.speed_kmh else route["duration_sec"]
            evaluated.append((eta, route["distance_m"], u, route))
        evaluated.sort(key=lambda item: (item[0], item[1]))
        eta, dist_m, best, route = evaluated[0]
        alts = [
            {
                "unit_id": alt_u.id,
                "unit_name": alt_u.name,
                "distance_m": round(alt_d, 1),
                "eta_sec": round(alt_eta, 0),
                "route_method": alt_r["method"],
            }
            for alt_eta, alt_d, alt_u, alt_r in evaluated[1:]
        ]
        recs.append(
            {
                "service": svc,
                "unit_id": best.id,
                "unit_name": best.name,
                "distance_m": round(dist_m, 1),
                "eta_sec": round(eta, 0),
                "eta_sim_sec": round(eta / max(1, sim.speed), 1),
                "route_method": route["method"],
                "reason": f"Минимальное дорожное ETA: ~{eta / 60:.1f} мин ({dist_m / 1000:.2f} км)",
                "alternatives": alts,
            }
        )
    return {"incident_id": incident.id, "recommendations": recs, "warnings": warnings}


def _validate_incident(incident: Incident) -> None:
    if incident.status == "resolved":
        raise HTTPException(status_code=409, detail="Incident is already resolved")
    if incident.status not in ACTIVE_INCIDENT_STATUSES:
        raise HTTPException(status_code=409, detail=f"Cannot dispatch: incident status is {incident.status}")


async def dispatch_units(db: Session, incident: Incident, unit_ids: list[int], mode: str = "optimal") -> list[Dispatch]:
    """Assign units to the incident. Atomic: all-or-nothing."""
    from .simulation_engine import sim

    _validate_incident(incident)
    if incident.latitude is None or incident.longitude is None:
        raise HTTPException(status_code=422, detail="Incident has no coordinates")

    units = db.scalars(select(Unit).where(Unit.id.in_(unit_ids))).all()
    if len(units) != len(set(unit_ids)):
        raise HTTPException(status_code=422, detail="Duplicate unit ids in request")

    now = datetime.utcnow()
    blocked = sim.blocked_edges()
    new_dispatches: list[Dispatch] = []
    for uid in unit_ids:
        unit = next((u for u in units if u.id == uid), None)
        if unit is None:
            db.rollback()
            raise HTTPException(status_code=404, detail=f"Unit {uid} not found")
        # --- double-dispatch protection ---
        if unit.status != "available" or unit.current_incident_id is not None:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail=f"Бригада {unit.name} занята (статус: {unit.status}) — нельзя назначить повторно",
            )
        route = await gis_engine.build_route(
            (unit.latitude, unit.longitude),
            (incident.latitude, incident.longitude),
            mode=mode,
            blocked_edges=blocked,
        )
        eta = route["distance_m"] / (unit.speed_kmh / 3.6) if unit.speed_kmh else route["duration_sec"]
        route_row = Route(
            unit_id=unit.id,
            incident_id=incident.id,
            geometry=json.dumps({"type": "LineString", "coordinates": [[p[1], p[0]] for p in route["points"]]}),
            distance=round(route["distance_m"], 1),
            duration=round(eta, 1),
            route_type=mode,
            routing_provider=route["method"],
            created_at=now,
        )
        db.add(route_row)
        db.flush()
        d = Dispatch(
            incident_id=incident.id,
            unit_id=unit.id,
            status="en_route",
            estimated_sec=round(eta, 0),
            distance_m=round(route["distance_m"], 1),
            route_method=route["method"],
            route_mode=mode,
            route_id=route_row.id,
            route_points=json.dumps(route["points"]),
            traveled_m=0.0,
            created_at=now,
        )
        db.add(d)
        new_dispatches.append(d)
        unit.status = "en_route"
        unit.current_incident_id = incident.id
        add_event(db, incident.id, "unit_dispatched", f"Назначено подразделение: {unit.name} (ETA ~{eta / 60:.1f} мин, {route['method']})")

    if incident.status in ("new", "analyzing", "awaiting_dispatch"):
        incident.status = "dispatched"
    db.commit()
    for d in new_dispatches:
        db.refresh(d)
    return new_dispatches


def cancel_dispatch(db: Session, incident: Incident, dispatch: Dispatch) -> None:
    if dispatch.incident_id != incident.id:
        raise HTTPException(status_code=404, detail="Dispatch does not belong to this incident")
    if dispatch.status != "en_route":
        raise HTTPException(status_code=409, detail=f"Dispatch is {dispatch.status}, only en_route can be cancelled")
    unit = db.get(Unit, dispatch.unit_id)
    dispatch.status = "cancelled"
    dispatch.completed_at = datetime.utcnow()
    if unit is not None:
        unit.status = "available"
        unit.current_incident_id = None
        unit.latitude = unit.base_latitude
        unit.longitude = unit.base_longitude
    add_event(db, incident.id, "dispatch_cancelled", f"Назначение отменено: {unit.name if unit else dispatch.unit_id}")
    if not db.scalars(select(Dispatch).where(Dispatch.incident_id == incident.id, Dispatch.status.in_(["en_route", "on_scene"]))).first():
        if incident.status == "dispatched":
            incident.status = "awaiting_dispatch"
    db.commit()


def resolve_incident(db: Session, incident: Incident) -> None:
    """Mark incident resolved; units return to base."""
    if incident.status == "resolved":
        raise HTTPException(status_code=409, detail="Already resolved")
    incident.status = "resolved"
    incident.resolved_at = datetime.utcnow()
    active = db.scalars(
        select(Dispatch).where(Dispatch.incident_id == incident.id, Dispatch.status.in_(["en_route", "on_scene"]))
    ).all()
    for d in active:
        d.status = "returned"
        d.completed_at = datetime.utcnow()
        unit = db.get(Unit, d.unit_id)
        if unit is not None:
            unit.status = "available"
            unit.current_incident_id = None
            unit.latitude = unit.base_latitude
            unit.longitude = unit.base_longitude
    add_event(db, incident.id, "incident_resolved", "Происшествие завершено, подразделения возвращены на базу")
    db.commit()


def build_mission_result(db: Session, incident: Incident) -> dict:
    """Explainable effectiveness score based on simulation events."""
    dispatches = db.scalars(select(Dispatch).where(Dispatch.incident_id == incident.id)).all()
    events = db.scalars(
        select(IncidentEvent).where(IncidentEvent.incident_id == incident.id).order_by(IncidentEvent.created_at)
    ).all()
    units = {u.id: u for u in db.scalars(select(Unit)).all()}

    needed = [s for s in required_services(incident) if s in SERVICE_TYPES]
    dispatched_types = []
    for d in dispatches:
        if d.status in ("en_route", "on_scene", "returned") and units.get(d.unit_id):
            t = units[d.unit_id].type
            if t not in dispatched_types:
                dispatched_types.append(t)

    # NOTE: arrived_at = время прибытия (устойчиво к resolve/returned);
    # completed_at у returned = время завершения, поэтому для скоринга берём arrived_at.
    arrival_times = [
        d.arrived_at or d.completed_at
        for d in dispatches
        if d.status in ("on_scene", "returned") and (d.arrived_at or d.completed_at)
    ]
    first_arrival_sec = (min(arrival_times) - incident.created_at).total_seconds() if arrival_times else None
    duration_sec = (
        (incident.resolved_at - incident.created_at).total_seconds() if incident.resolved_at else 0.0
    )

    mistakes: list[str] = []
    recommendations: list[str] = []
    breakdown: list[dict] = []
    score = 100

    # 1. Required services covered
    missing = [s for s in needed if s not in dispatched_types]
    if missing:
        penalty = min(30, 15 * len(missing))
        score -= penalty
        mistakes.append(f"Не направлены нужные службы: {', '.join(missing)}")
        recommendations.append(f"Назначьте подразделения: {', '.join(missing)}")
        breakdown.append({"criterion": "Покрытие нужных служб", "points": -penalty, "comment": f"недо: {missing}"})
    else:
        breakdown.append({"criterion": "Покрытие нужных служб", "points": 0, "comment": "все нужные службы направлены"})

    # 2. Response speed (demo: <45s good, <120s ok)
    if first_arrival_sec is None:
        penalty = 25
        score -= penalty
        mistakes.append("Ни одно подразделение не прибыло до завершения")
        recommendations.append("Завершайте происшествие только после прибытия подразделений")
        breakdown.append({"criterion": "Скорость реагирования", "points": -penalty, "comment": "прибытия не было"})
    elif first_arrival_sec < 45:
        breakdown.append({"criterion": "Скорость реагирования", "points": 0, "comment": f"первое прибытие через {first_arrival_sec:.0f} с — хорошо"})
    elif first_arrival_sec < 120:
        score -= 10
        breakdown.append({"criterion": "Скорость реагирования", "points": -10, "comment": f"первое прибытие через {first_arrival_sec:.0f} с"})
        recommendations.append("Сократите время между анализом и назначением")
    else:
        score -= 20
        mistakes.append(f"Долгое реагирование: первое прибытие через {first_arrival_sec:.0f} с")
        recommendations.append("Сократите время между анализом и назначением")
        breakdown.append({"criterion": "Скорость реагирования", "points": -20, "comment": f"{first_arrival_sec:.0f} с"})

    # 3. Cancelled dispatches (wasted resources)
    cancelled = [d for d in dispatches if d.status == "cancelled"]
    if cancelled:
        score -= min(15, 5 * len(cancelled))
        mistakes.append(f"Отменено назначений: {len(cancelled)} (ресурсы простаивали)")
        recommendations.append("Уточняйте информацию до назначения, чтобы избежать отмен")
        breakdown.append({"criterion": "Эффективность назначений", "points": -min(15, 5 * len(cancelled)), "comment": "были отмены"})

    # 4. Dynamic events handled (had incident events with dynamic_event type and later dispatch)
    dynamic = [e for e in events if e.event_type == "dynamic_event"]
    breakdown.append({"criterion": "Динамические события", "points": 0, "comment": f"зафиксировано: {len(dynamic)}"})

    score = max(20, min(100, score))

    timeline = [
        {
            "t_sec": round((e.created_at - incident.created_at).total_seconds(), 1),
            "type": e.event_type,
            "message": e.message,
        }
        for e in events
    ]

    return {
        "incident_id": incident.id,
        "category": incident.category,
        "priority": incident.priority,
        "final_status": incident.status,
        "sim_duration_sec": round(duration_sec, 1),
        "first_arrival_sec": round(first_arrival_sec, 1) if first_arrival_sec is not None else None,
        "services_required": needed,
        "services_dispatched": dispatched_types,
        "services_missing": missing,
        "units_involved": [units[d.unit_id].name for d in dispatches if units.get(d.unit_id)],
        "score": score,
        "payment": incident_payout(incident.priority),
        "rep_reward": incident_rep(incident.priority, missing),
        "score_breakdown": breakdown,
        "mistakes": mistakes,
        "recommendations": recommendations,
        "timeline": timeline,
    }
