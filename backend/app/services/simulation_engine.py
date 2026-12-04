"""Simulation Engine — clock, unit movement, dynamic events, broadcast.

Everything is ACCELERATED demo time: the sim clock advances faster than real
time (speed multiplier 1x/2x/4x/8x). Movement, arrivals and scenario dynamic
events run on the sim clock, so scenarios are reproducible.
"""
import asyncio
import json
import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import SessionLocal
from ..models import Call, Caller, Dispatch, Incident, Unit
from ..ws import emit
from . import gis_engine
from .caller_engine import make_dialogue_state, patch_facts

logger = logging.getLogger("skynet.sim")


class SimulationEngine:
    def __init__(self) -> None:
        self.state: str = "stopped"  # stopped | running | paused
        self.speed: int = max(1, settings.time_scale)
        self.clock: float = 0.0  # simulated seconds
        self._task: asyncio.Task | None = None
        self._scheduled: list[dict] = []

    # ---------------- control ----------------
    async def start_loop(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="skynet-sim-loop")

    async def stop_loop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    def start(self) -> None:
        if self.state != "running":
            self.state = "running"

    def pause(self) -> None:
        if self.state == "running":
            self.state = "paused"

    def resume(self) -> None:
        if self.state == "paused":
            self.state = "running"

    def stop(self) -> None:
        self.state = "stopped"

    def set_speed(self, mult: int) -> None:
        self.speed = max(1, min(8, mult))

    def schedule(self, at_sim_sec: float, event_type: str, payload: dict) -> None:
        self._scheduled.append({"at": max(0.0, at_sim_sec), "type": event_type, "payload": payload, "done": False})

    def clear_schedule(self) -> None:
        self._scheduled = []

    def state_out(self) -> dict:
        return {"state": self.state, "speed": self.speed, "sim_clock_sec": round(self.clock, 1), "running_units": 0}

    # ---------------- main loop ----------------
    async def _run(self) -> None:
        while True:
            await asyncio.sleep(settings.sim_tick_sec)
            if self.state != "running":
                continue
            try:
                await self.tick()
            except Exception:  # noqa: BLE001 — keep the loop alive
                logger.exception("Simulation tick failed")

    async def tick(self) -> None:
        dt = settings.sim_tick_sec * self.speed
        self.clock += dt
        db: Session = SessionLocal()
        try:
            moved: list[dict] = []
            arrivals: list[dict] = []
            active = db.scalars(select(Dispatch).where(Dispatch.status == "en_route")).all()
            for d in active:
                unit = db.get(Unit, d.unit_id)
                if unit is None:
                    continue
                points = json.loads(d.route_points or "[]")
                if len(points) < 2:
                    continue
                total = d.distance_m or 0.0
                speed_mps = unit.speed_kmh / 3.6  # km/h -> m/s
                d.traveled_m = min(total, (d.traveled_m or 0.0) + speed_mps * dt)
                lat, lng, progress = gis_engine.position_along(points, d.traveled_m)
                unit.latitude, unit.longitude = lat, lng
                eta_left = max(0.0, (total - d.traveled_m) / speed_mps)
                if d.traveled_m >= total - settings.arrival_radius_m:
                    d.status = "on_scene"
                    d.arrived_at = datetime.utcnow()
                    d.completed_at = datetime.utcnow()
                    unit.status = "on_scene"
                    incident = db.get(Incident, d.incident_id)
                    if incident and incident.status in ("dispatched", "awaiting_dispatch"):
                        incident.status = "responding"
                    from .dispatch_engine import add_event

                    add_event(db, d.incident_id, "unit_arrived", f"Подразделение на месте: {unit.name}")
                    db.flush()
                    arrivals.append(
                        {
                            "unit_id": unit.id,
                            "unit_name": unit.name,
                            "dispatch_id": d.id,
                            "incident_id": d.incident_id,
                            "lat": unit.latitude,
                            "lng": unit.longitude,
                        }
                    )
                else:
                    moved.append(
                        {
                            "unit_id": unit.id,
                            "dispatch_id": d.id,
                            "incident_id": d.incident_id,
                            "lat": round(unit.latitude, 6),
                            "lng": round(unit.longitude, 6),
                            "progress": round(progress, 4),
                            "eta_sec": round(eta_left, 0),
                        }
                    )
            db.commit()

            # dynamic scenario events due
            for ev in list(self._scheduled):
                if not ev["done"] and self.clock >= ev["at"]:
                    ev["done"] = True
                    await self._fire_event(db, ev)

            if moved:
                await emit("unit_moving", {"clock": round(self.clock, 1), "moves": moved})
            for a in arrivals:
                await emit("unit_arrived", a)
        except Exception:  # noqa: BLE001
            db.rollback()
            raise
        finally:
            db.close()

    # ---------------- dynamic events ----------------
    async def _fire_event(self, db: Session, ev: dict) -> None:
        t, p = ev["type"], ev["payload"]
        logger.info("Dynamic event: %s %s", t, p.get("message", ""))
        if t == "scenario_call":
            caller = Caller(
                display_name=p.get("caller_name", "Анонимный заявитель"),
                language=p.get("language", "ru"),
                dialogue_state=make_dialogue_state(p.get("facts"), p.get("answers"), p.get("language", "ru")),
                is_demo=True,
            )
            db.add(caller)
            db.flush()
            call = Call(
                text=p["text"],
                language=p.get("language", "ru"),
                caller_id=caller.id,
                scenario_id=p.get("scenario_id"),
                scenario_index=p.get("call_index"),
                status="new",
                is_demo=True,
            )
            db.add(call)
            db.commit()
            db.refresh(call)
            await emit("new_call", _call_out_stub(db, call))
        elif t == "caller_update":
            call = None
            if p.get("call_id"):
                call = db.get(Call, p["call_id"])
            elif p.get("scenario_id") is not None:
                call = db.scalars(
                    select(Call).where(
                        Call.scenario_id == p["scenario_id"],
                        Call.scenario_index == p.get("call_index", 0),
                    )
                ).first()
            if call and call.caller_id:
                caller = db.get(Caller, call.caller_id)
                if caller:
                    patch_facts(caller, p.get("facts", {}))
                incident_id = call.incident_id
                if incident_id:
                    inc = db.get(Incident, incident_id)
                    if inc and inc.status != "resolved":
                        if p.get("min_priority") == "critical" and inc.priority != "critical":
                            inc.priority = "critical"
                        from .dispatch_engine import add_event

                        add_event(db, incident_id, "dynamic_event", p["message"])
                        db.commit()
                        await emit(
                            "dynamic_event",
                            {
                                "incident_id": incident_id,
                                "message": p["message"],
                                "type": "caller_update",
                                "priority": inc.priority,
                            },
                        )
            db.commit()
        elif t == "road_block":
            inc = db.scalars(
                select(Incident).where(
                    Incident.category == p.get("category", "accident"),
                    Incident.status.in_(["dispatched", "responding"]),
                )
            ).first()
            if inc:
                en_route = db.scalars(
                    select(Dispatch).where(Dispatch.incident_id == inc.id, Dispatch.status == "en_route")
                ).all()
                for d in en_route:
                    unit = db.get(Unit, d.unit_id)
                    if not unit:
                        continue
                    route = await gis_engine.build_route(
                        (unit.latitude, unit.longitude), (inc.latitude or 0, inc.longitude or 0), blocked=True
                    )
                    d.route_points = json.dumps(route["points"])
                    d.distance_m = round(route["distance_m"], 1)
                    d.traveled_m = 0.0
                    d.route_method = "straight_demo_detour"
                    d.estimated_sec = round(route["distance_m"] / (unit.speed_kmh / 3.6), 0)
                from .dispatch_engine import add_event

                add_event(db, inc.id, "dynamic_event", p.get("message", "Дорога перекрыта — маршрут пересчитан"))
                db.commit()
                await emit("dynamic_event", {"incident_id": inc.id, "message": p.get("message"), "type": "road_block"})
        elif t == "incident_note":
            inc = db.scalars(
                select(Incident).where(
                    Incident.category == p.get("category", "other"),
                    Incident.status != "resolved",
                )
            ).first()
            if inc:
                from .dispatch_engine import add_event

                add_event(db, inc.id, "dynamic_event", p.get("message", ""))
                db.commit()
                await emit("dynamic_event", {"incident_id": inc.id, "message": p.get("message"), "type": "note"})
        await emit("simulation_tick", {"clock": round(self.clock, 1)})


def _call_out_stub(db: Session, call: Call) -> dict:  # placeholder, real builder in api.calls
    from .api_helpers import call_to_out

    return call_to_out(db, call)


sim = SimulationEngine()
