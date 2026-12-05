"""Routes API — route calculation, comparison, recalculation, and persisted route history."""
import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Dispatch, Incident, Route, Unit
from ..services import gis_engine
from ..services.dispatch_engine import add_event
from ..services.simulation_engine import sim
from ..ws import emit

logger = logging.getLogger("skynet.api.routes")
router = APIRouter(prefix="/api/routes", tags=["routes"])


class RouteCalcRequest(BaseModel):
    start_lat: float = Field(ge=-90, le=90)
    start_lng: float = Field(ge=-180, le=180)
    end_lat: float = Field(ge=-90, le=90)
    end_lng: float = Field(ge=-180, le=180)
    mode: str = Field(default="optimal", pattern=r"^(fastest|shortest|optimal)$")
    respect_closures: bool = True
    unit_speed_kmh: float | None = Field(default=None, gt=0, le=200)


class RouteRecalcRequest(BaseModel):
    dispatch_id: int
    mode: str = Field(default="fastest", pattern=r"^(fastest|shortest|optimal)$")


@router.get("")
def list_routes(limit: int = 100, db: Session = Depends(get_db)):
    """List persisted routes (latest first)."""
    rows = db.scalars(select(Route).order_by(Route.id.desc()).limit(min(limit, 300))).all()
    return [
        {
            "id": r.id,
            "unit_id": r.unit_id,
            "incident_id": r.incident_id,
            "distance": r.distance,
            "duration": r.duration,
            "route_type": r.route_type,
            "routing_provider": r.routing_provider,
            "geometry": json.loads(r.geometry or "{}"),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/calculate")
async def calculate_route(body: RouteCalcRequest):
    """Calculate a single route between two coordinates using OSRM or road_graph."""
    blocked = sim.blocked_edges() if body.respect_closures else frozenset()
    rt = await gis_engine.build_route(
        (body.start_lat, body.start_lng),
        (body.end_lat, body.end_lng),
        mode=body.mode,
        blocked_edges=blocked,
    )
    spd = (body.unit_speed_kmh / 3.6) if body.unit_speed_kmh else None
    eta_real = round(rt["distance_m"] / spd, 1) if spd else rt.get("duration_sec", 0.0)
    return {
        **rt,
        "eta_real_sec": eta_real,
        "eta_sim_sec": round(eta_real / max(1, sim.speed), 1),
        "has_restrictions": bool(blocked),
        "routing": gis_engine.routing_status(),
    }


@router.post("/compare")
async def compare_routes(body: RouteCalcRequest):
    """Compare FASTEST / SHORTEST / OPTIMAL + alternatives between two points."""
    blocked = sim.blocked_edges() if body.respect_closures else frozenset()
    opts = await gis_engine.compare_routes(
        (body.start_lat, body.start_lng),
        (body.end_lat, body.end_lng),
        blocked_edges=blocked,
        unit_speed_kmh=body.unit_speed_kmh,
        sim_speed=sim.speed,
    )
    if not opts:
        raise HTTPException(status_code=422, detail="Не удалось построить дорожные маршруты")
    return {
        "options": opts,
        "closures_active": len(sim.closures),
        "routing": gis_engine.routing_status(),
    }


@router.post("/recalculate")
async def recalculate_dispatch_route(body: RouteRecalcRequest, db: Session = Depends(get_db)):
    """Recalculate route for an active en_route dispatch avoiding active closures."""
    d = db.get(Dispatch, body.dispatch_id)
    if d is None:
        raise HTTPException(status_code=404, detail="Dispatch not found")
    if d.status != "en_route":
        raise HTTPException(status_code=409, detail=f"Dispatch status is {d.status}, expected en_route")
    unit = db.get(Unit, d.unit_id)
    inc = db.get(Incident, d.incident_id)
    if not unit or not inc or inc.latitude is None or inc.longitude is None:
        raise HTTPException(status_code=404, detail="Unit or incident coordinates missing")

    old_pts = json.loads(d.route_points or "[]")
    old_ahead = sim._ahead_points(old_pts, d.traveled_m or 0.0) or old_pts
    old_remaining = max(0.0, (d.distance_m or 0.0) - (d.traveled_m or 0.0))
    old_eta = old_remaining / (unit.speed_kmh / 3.6) if unit.speed_kmh else None

    route = await gis_engine.build_route(
        (unit.latitude, unit.longitude),
        (inc.latitude, inc.longitude),
        mode=body.mode,
        blocked_edges=sim.blocked_edges(),
    )
    eta_new = round(route["distance_m"] / (unit.speed_kmh / 3.6), 0) if unit.speed_kmh else route.get("duration_sec")
    route_row = Route(
        unit_id=unit.id,
        incident_id=inc.id,
        geometry=json.dumps({"type": "LineString", "coordinates": [[p[1], p[0]] for p in route["points"]]}),
        distance=round(route["distance_m"], 1),
        duration=eta_new or 0.0,
        route_type=body.mode,
        routing_provider=route["method"],
    )
    db.add(route_row)
    db.flush()

    d.route_points = json.dumps(route["points"])
    d.distance_m = round(route["distance_m"], 1)
    d.traveled_m = 0.0
    d.route_method = route["method"]
    d.route_mode = body.mode
    d.route_id = route_row.id
    d.estimated_sec = eta_new

    msg = f"{unit.name}: маршрут пересчитан вручную ({body.mode.upper()})"
    add_event(db, inc.id, "route_recalculated", msg)
    db.commit()

    payload = {
        "dispatch_id": d.id,
        "unit_id": unit.id,
        "unit_name": unit.name,
        "unit_type": unit.type,
        "incident_id": inc.id,
        "closure_id": sim.closures[-1]["id"] if sim.closures else "MANUAL",
        "old_route": old_ahead,
        "new_route": route["points"],
        "old_remaining_m": round(old_remaining, 1),
        "new_distance_m": d.distance_m,
        "old_eta_sec": round(old_eta, 1) if old_eta is not None else None,
        "new_eta_sec": d.estimated_sec,
        "new_eta_sim_sec": round(d.estimated_sec / max(1, sim.speed), 1) if d.estimated_sec is not None else None,
        "message": msg,
    }
    await emit("route_recalculated", payload)
    return payload
