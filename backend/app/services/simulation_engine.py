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
from ..models import Call, Caller, Dispatch, Incident, RoadClosure, Route, Unit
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
        self.closures: list[dict] = []  # demo road closures (in-memory, per run)
        self._blocked: set = set()  # canonical edge keys blocked by closures
        self._closure_seq: int = 0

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
        self.clear_closures()

    def set_speed(self, mult: int) -> None:
        self.speed = max(1, min(8, mult))

    def schedule(self, at_sim_sec: float, event_type: str, payload: dict) -> None:
        self._scheduled.append({"at": max(0.0, at_sim_sec), "type": event_type, "payload": payload, "done": False})

    def clear_schedule(self) -> None:
        self._scheduled = []

    def state_out(self) -> dict:
        from .gis_engine import routing_status

        return {
            "state": self.state,
            "speed": self.speed,
            "sim_clock_sec": round(self.clock, 1),
            "running_units": 0,
            "closures": len(self.closures),
            "routing": routing_status(),
        }

    # ---------------- road closures (DEMO) ----------------
    def blocked_edges(self) -> frozenset:
        return frozenset(self._blocked)

    def clear_closures(self) -> None:
        self.closures = []
        self._blocked = set()
        self._closure_seq = 0

    @staticmethod
    def _ahead_points(pts: list, traveled_m: float) -> list:
        """Route points that lie ahead of the traveled distance."""
        if not pts or len(pts) < 2:
            return []
        acc = 0.0
        for i in range(len(pts) - 1):
            seg = gis_engine.haversine_m(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
            if acc + seg >= traveled_m:
                return pts[i + 1:]
            acc += seg
        return []

    @staticmethod
    def _point_at_frac(pts: list, frac: float) -> tuple[float, float] | None:
        if not pts or len(pts) < 2:
            return None
        total = sum(
            gis_engine.haversine_m(p1[0], p1[1], p2[0], p2[1]) for p1, p2 in zip(pts, pts[1:])
        )
        target = total * max(0.0, min(1.0, frac))
        acc = 0.0
        for p1, p2 in zip(pts, pts[1:]):
            seg = gis_engine.haversine_m(p1[0], p1[1], p2[0], p2[1])
            if acc + seg >= target and seg > 0:
                t = (target - acc) / seg
                return (p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t)
            acc += seg
        return (pts[-1][0], pts[-1][1])

    async def close_road(self, lat: float, lng: float, message: str,
                         radius_m: float = 90.0, source: str = "manual") -> dict | None:
        """Create a DEMO road closure around a point and recalculate the routes
        of all en-route units whose remaining path crosses it.
        Emits `road_closure` and (per unit) `route_recalculated` events."""
        from .road_graph import _canon, edges_near

        found = edges_near(lng, lat, radius_m)
        if not found and radius_m < 220.0:
            found = edges_near(lng, lat, 220.0)
        if not found:
            logger.warning("close_road: no road edges within 220m of (%.5f, %.5f)", lat, lng)
            return None
        new_keys: set = set()
        geo: list = []
        for a, b, _w, _s in found:
            new_keys.add(_canon(a, b))
            geo.append([[a[1], a[0]], [b[1], b[0]]])  # [lat, lng]
        if new_keys <= self._blocked:
            return None  # segment already closed — no duplicate
        self._blocked |= new_keys
        self._closure_seq += 1
        closure = {
            "id": f"C-{self._closure_seq:02d}",
            "point": [round(lat, 6), round(lng, 6)],
            "geo": geo,
            "message": message,
            "source": source,
            "demo": True,
            "created_at_clock": round(self.clock, 1),
        }
        self.closures.append(closure)
        # Persist closure in DB for auditability
        db_cl: Session = SessionLocal()
        try:
            db_cl.merge(
                RoadClosure(
                    id=closure["id"],
                    geometry=json.dumps({"point": closure["point"], "geo": geo}),
                    reason=message[:300],
                    source=source,
                    is_simulated=True,
                    active=True,
                )
            )
            db_cl.commit()
        except Exception:  # noqa: BLE001
            db_cl.rollback()
        finally:
            db_cl.close()

        logger.info("road closure %s: %d edges (%s)", closure["id"], len(new_keys), source)
        # Журнал событий: фиксируем перекрытие (видимо в нижней панели)
        from .dispatch_engine import add_event

        db_ev: Session = SessionLocal()
        try:
            add_event(
                db_ev,
                None,
                "road_closure",
                f"ПЕРЕКРЫТИЕ ДОРОГИ {closure['id']} (DEMO, {source}): {message[:140]}",
            )
            db_ev.commit()
        except Exception:  # noqa: BLE001
            db_ev.rollback()
        finally:
            db_ev.close()
        await emit("road_closure", {"closure": closure})
        await emit("road_closure_added", {"closure": closure})
        recalc = await self._recalc_affected(closure)
        return {"closure": closure, "recalculated": recalc}

    async def _recalc_affected(self, closure: dict) -> list[dict]:
        """Rebuild road routes for en-route units whose remaining path hits the
        closure. Emits `route_recalculated` per affected unit."""
        from .dispatch_engine import add_event
        from .road_graph import point_to_segment_m

        db: Session = SessionLocal()
        out: list[dict] = []
        try:
            for d in db.scalars(select(Dispatch).where(Dispatch.status == "en_route")).all():
                unit = db.get(Unit, d.unit_id)
                inc = db.get(Incident, d.incident_id)
                if not unit or not inc or not inc.latitude:
                    continue
                pts = json.loads(d.route_points or "[]")
                if len(pts) < 2:
                    continue
                ahead = self._ahead_points(pts, d.traveled_m or 0.0)
                if not ahead or len(ahead) < 2:
                    continue
                cl_lat, cl_lng = closure["point"]
                hit = any(
                    point_to_segment_m(cl_lng, cl_lat, (p1[1], p1[0]), (p2[1], p2[0])) <= 120.0
                    for p1, p2 in zip(ahead, ahead[1:])
                )
                if not hit:
                    continue
                old_remaining = max(0.0, (d.distance_m or 0.0) - (d.traveled_m or 0.0))
                old_eta = old_remaining / (unit.speed_kmh / 3.6) if unit.speed_kmh else None
                route = await gis_engine.build_route(
                    (unit.latitude, unit.longitude),
                    (inc.latitude, inc.longitude or 0.0),
                    mode="fastest",
                    blocked_edges=self.blocked_edges(),
                )
                if not route["method"].startswith("road_network"):
                    continue  # no road alternative available — keep old route
                eta_new = round(route["distance_m"] / (unit.speed_kmh / 3.6), 0) if unit.speed_kmh else None
                route_row = Route(
                    unit_id=unit.id,
                    incident_id=inc.id,
                    geometry=json.dumps({"type": "LineString", "coordinates": [[p[1], p[0]] for p in route["points"]]}),
                    distance=round(route["distance_m"], 1),
                    duration=eta_new or 0.0,
                    route_type="fastest",
                    routing_provider="road_network_blocked",
                )
                db.add(route_row)
                db.flush()
                d.route_points = json.dumps(route["points"])
                d.distance_m = round(route["distance_m"], 1)
                d.traveled_m = 0.0
                d.route_method = "road_network_blocked"
                d.route_mode = "fastest"
                d.route_id = route_row.id
                d.estimated_sec = eta_new
                rec = {
                    "dispatch_id": d.id,
                    "unit_id": unit.id,
                    "unit_name": unit.name,
                    "unit_type": unit.type,
                    "incident_id": inc.id,
                    "closure_id": closure["id"],
                    "old_route": ahead,
                    "new_route": route["points"],
                    "old_remaining_m": round(old_remaining, 1),
                    "new_distance_m": round(route["distance_m"], 1),
                    "old_eta_sec": round(old_eta, 1) if old_eta is not None else None,
                    "new_eta_sec": d.estimated_sec,
                    "new_eta_sim_sec": round(d.estimated_sec / max(1, self.speed), 1) if d.estimated_sec is not None else None,
                    "message": f"{unit.name}: маршрут пересчитан — перекрытие {closure['id']} (DEMO)",
                }
                out.append(rec)
                add_event(db, inc.id, "route_recalculated", rec["message"])
            db.commit()
        finally:
            db.close()
        for rec in out:
            await emit("route_recalculated", rec)
        return out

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
                    rem_m = max(0.0, total - d.traveled_m)
                    moved.append(
                        {
                            "unit_id": unit.id,
                            "dispatch_id": d.id,
                            "incident_id": d.incident_id,
                            "lat": round(unit.latitude, 6),
                            "lng": round(unit.longitude, 6),
                            "progress": round(progress, 4),
                            "remaining_m": round(rem_m, 1),
                            "eta_sec": round(eta_left, 0),
                            "eta_sim_sec": round(eta_left / max(1, self.speed), 1),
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
            # авто-анализ, как у свободных вызовов (lazy import: scenario_engine
            # импортирует simulation_engine)
            from .scenario_engine import attach_analysis

            await attach_analysis(db, call)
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
            if inc is None:
                # Fallback if category differed slightly: pick any active incident with en_route units
                en_any = db.scalars(select(Dispatch).where(Dispatch.status == "en_route")).first()
                if en_any:
                    inc = db.get(Incident, en_any.incident_id)
            if inc:
                en_route = db.scalars(
                    select(Dispatch).where(Dispatch.incident_id == inc.id, Dispatch.status == "en_route")
                ).all()
                msg = p.get("message", "Дорога перекрыта — маршрут пересчитан")
                # One closure per road_block event (deterministic, single visible
                # marker). Pick the en_route dispatch with the most remaining
                # distance so the recalculation is the most visible on the map.
                best = None
                best_remaining = -1.0
                for d in en_route:
                    unit = db.get(Unit, d.unit_id)
                    if not unit:
                        continue
                    pts = json.loads(d.route_points or "[]")
                    if len(pts) < 2 or not (d.distance_m or 0.0):
                        continue
                    remaining = (d.distance_m or 0.0) - (d.traveled_m or 0.0)
                    if remaining > best_remaining:
                        best, best_remaining = d, remaining
                if best is not None:
                    pts = json.loads(best.route_points or "[]")
                    ahead = self._ahead_points(pts, best.traveled_m or 0.0)
                    if len(ahead) >= 2:
                        # place the closure ~40% ahead of the unit so the
                        # recalculation is visible on the map
                        cp = self._point_at_frac(ahead, 0.4)
                        res = await self.close_road(cp[0], cp[1], msg, source="scenario")
                        if res is None:
                            mid = ahead[len(ahead) // 2]
                            await self.close_road(mid[0], mid[1], msg, source="scenario")
                from .dispatch_engine import add_event

                add_event(db, inc.id, "dynamic_event", msg)
                db.commit()
                await emit("dynamic_event", {"incident_id": inc.id, "message": msg, "type": "road_block"})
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
