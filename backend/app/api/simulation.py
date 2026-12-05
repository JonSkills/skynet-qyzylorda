"""Simulation control API + sync endpoint for polling fallback."""
import json
import logging
from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Call, Dispatch, Incident, IncidentEvent, RoadClosure, Unit
from ..schemas.sim import SimulationStateOut, SpeedRequest
from ..services.api_helpers import call_to_out, incident_to_out, unit_to_out
from ..services.dispatch_engine import add_event
from ..services.gis_engine import routing_status
from ..services.simulation_engine import sim
from ..ws import emit

logger = logging.getLogger("skynet.api.simulation")
router = APIRouter(prefix="/api/simulation", tags=["simulation"])


@router.get("/state", response_model=SimulationStateOut)
def state(db: Session = Depends(get_db)):
    st = sim.state_out()
    st["running_units"] = len(db.scalars(select(Dispatch).where(Dispatch.status == "en_route")).all())
    st["routing"] = routing_status()
    return st


@router.post("/pause", response_model=SimulationStateOut)
async def pause():
    sim.pause()
    st = sim.state_out()
    await emit("simulation_paused", st)
    return st


@router.post("/resume", response_model=SimulationStateOut)
async def resume():
    if sim.state == "stopped":
        sim.clock = 0.0  # fresh start
    sim.resume() if sim.state == "paused" else sim.start()
    st = sim.state_out()
    await emit("simulation_resumed", st)
    return st


@router.post("/stop", response_model=SimulationStateOut)
async def stop():
    sim.stop()
    st = sim.state_out()
    await emit("simulation_stopped", st)
    return st


@router.post("/speed")
async def set_speed(body: SpeedRequest):
    sim.set_speed(body.multiplier)
    st = sim.state_out()
    await emit("simulation_speed", st)
    return st


@router.post("/reset", response_model=SimulationStateOut)
async def reset(db: Session = Depends(get_db)):
    """Reset the simulation: cancel active dispatches, units back to base,
    unresolved incidents returned to awaiting_dispatch, clock cleared."""
    from datetime import datetime

    active = db.scalars(select(Dispatch).where(Dispatch.status.in_(["en_route", "on_scene"]))).all()
    for d in active:
        d.status = "cancelled"
        d.completed_at = datetime.utcnow()
        unit = db.get(Unit, d.unit_id)
        if unit:
            unit.status = "available"
            unit.current_incident_id = None
            unit.latitude = unit.base_latitude
            unit.longitude = unit.base_longitude
    for inc in db.scalars(select(Incident).where(Incident.status != "resolved")).all():
        if inc.status in ("dispatched", "responding"):
            inc.status = "awaiting_dispatch"
    for rc in db.scalars(select(RoadClosure)).all():
        db.delete(rc)
    add_event(db, None, "simulation_reset", "Симуляция сброшена: подразделения на базах, время обнулено")
    db.commit()
    sim.state = "stopped"
    sim.clock = 0.0
    sim.clear_schedule()
    sim.clear_closures()
    st = sim.state_out()
    await emit("simulation_reset", st)
    return st


# ---------------------------------------------------------------------------
# Road closures (DEMO) — manual trigger for the dispatcher / guided demo
# ---------------------------------------------------------------------------
@router.get("/closures")
def closures():
    return {"closures": sim.closures, "count": len(sim.closures)}


class CloseRoadRequest(BaseModel):
    dispatch_id: int | None = None  # closure ~40% ahead on this dispatch's route
    point: list[float] | None = None  # [lat, lng] manual location
    message: str = "Участок перекрыт (DEMO-событие) — маршрут перестраивается"


@router.post("/close-road")
async def close_road(body: CloseRoadRequest, db: Session = Depends(get_db)):
    """Create a DEMO road closure and trigger real route recalculation for
    every en-route unit whose remaining path crosses it."""
    if body.dispatch_id is not None:
        d = db.get(Dispatch, body.dispatch_id)
        if d is None or d.status != "en_route":
            raise HTTPException(status_code=409, detail="Назначение не активно")
        pts = json.loads(d.route_points or "[]")
        ahead = sim._ahead_points(pts, d.traveled_m or 0.0)
        if len(ahead) < 2:
            raise HTTPException(status_code=409, detail="Оставшаяся часть маршрута слишком коротка")
        cp = sim._point_at_frac(ahead, 0.4)
    elif body.point and len(body.point) == 2:
        cp = (float(body.point[0]), float(body.point[1]))
    else:
        raise HTTPException(status_code=422, detail="Нужно dispatch_id или point [lat, lng]")
    res = await sim.close_road(cp[0], cp[1], body.message, source="dispatcher")
    if res is None:
        raise HTTPException(status_code=404, detail="Рядом с точкой нет дорожных сегментов (DEMO-сеть)")
    return res


# ---------------------------------------------------------------------------
# Sync endpoint — full state snapshot (polling fallback when WS is down)
# ---------------------------------------------------------------------------
@router.get("/sync")
def sync(db: Session = Depends(get_db)):
    incidents = db.scalars(select(Incident).order_by(Incident.created_at.desc())).all()
    calls = db.scalars(select(Call).order_by(Call.created_at.desc())).all()
    units = db.scalars(select(Unit).order_by(Unit.type, Unit.id)).all()
    events = db.scalars(
        select(IncidentEvent).order_by(IncidentEvent.created_at.desc()).limit(200)
    ).all()
    st = sim.state_out()
    st["running_units"] = len(db.scalars(select(Dispatch).where(Dispatch.status == "en_route")).all())
    return {
        "sim": st,
        "incidents": [incident_to_out(db, i) for i in incidents],
        "calls": [call_to_out(db, c) for c in calls],
        "units": [unit_to_out(u) for u in units],
        "events": [
            {"id": e.id, "incident_id": e.incident_id, "type": e.event_type, "message": e.message, "created_at": e.created_at.isoformat() if e.created_at else None}
            for e in events
        ],
    }
