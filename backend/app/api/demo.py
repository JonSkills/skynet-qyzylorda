"""Demo reset API — clears ONLY demo (synthetic) state, keeps user data intact."""
import logging
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Call, Caller, Dispatch, Incident, IncidentEvent, RoadClosure, Route, Unit
from ..services.simulation_engine import sim
from ..ws import emit

logger = logging.getLogger("skynet.api.demo")
router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.post("/reset")
async def reset_demo(db: Session = Depends(get_db)):
    """Wipe all demo records (is_demo=True), return units to base, re-seed clean state.

    Non-demo records (if any exist) are never touched.
    """
    calls = db.scalars(select(Call).where(Call.is_demo == True)).all()  # noqa: E712
    for c in calls:
        db.delete(c)
    for caller in db.scalars(select(Caller).where(Caller.is_demo == True)).all():  # noqa: E712
        db.delete(caller)
    for d in db.scalars(select(Dispatch)).all():
        db.delete(d)
    for r in db.scalars(select(Route)).all():
        db.delete(r)
    for rc in db.scalars(select(RoadClosure)).all():
        db.delete(rc)
    for e in db.scalars(select(IncidentEvent)).all():
        db.delete(e)
    incidents = db.scalars(select(Incident).where(Incident.is_demo == True)).all()  # noqa: E712
    for i in incidents:
        db.delete(i)
    for u in db.scalars(select(Unit)).all():
        u.status = "available"
        u.current_incident_id = None
        u.latitude = u.base_latitude
        u.longitude = u.base_longitude
    db.commit()
    sim.state = "stopped"
    sim.clock = 0.0
    sim.clear_schedule()
    sim.clear_closures()
    logger.info("Demo reset: %d calls, %d incidents wiped", len(calls), len(incidents))
    await emit("demo_reset", {"wiped_calls": len(calls), "wiped_incidents": len(incidents)})
    await emit("simulation_reset", sim.state_out())
    return {"ok": True, "wiped_calls": len(calls), "wiped_incidents": len(incidents), "at": datetime.utcnow().isoformat()}
