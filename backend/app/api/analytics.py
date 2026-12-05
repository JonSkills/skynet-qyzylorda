"""Analytics API — computed from real DB records only (no hardcoded values)."""
import logging
from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Call, Dispatch, Incident, IncidentEvent, Unit
from ..schemas.sim import AnalyticsSummary

logger = logging.getLogger("skynet.api.analytics")
router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/summary", response_model=AnalyticsSummary)
def summary(db: Session = Depends(get_db)):
    incidents = db.scalars(select(Incident)).all()
    units = db.scalars(select(Unit)).all()
    calls = db.scalars(select(Call)).all()
    dispatches = db.scalars(select(Dispatch)).all()

    total = len(incidents)
    resolved = [i for i in incidents if i.status == "resolved"]
    active = [i for i in incidents if i.status != "resolved"]

    by_category: dict[str, int] = dict(Counter(i.category for i in incidents))
    by_priority: dict[str, int] = dict(Counter(i.priority for i in incidents))

    units_available = sum(1 for u in units if u.status == "available")
    units_busy = len(units) - units_available

    # avg response: created -> first arrival (resolved incidents with arrivals)
    resp_times = []
    for i in resolved:
        arrived = [
            d
            for d in dispatches
            if d.incident_id == i.id and (d.arrived_at or d.completed_at) and d.status in ("on_scene", "returned")
        ]
        if arrived and i.created_at:
            first = min((d.arrived_at or d.completed_at) for d in arrived)
            resp_times.append(max(0.0, (first - i.created_at).total_seconds()))
    avg_response = round(sum(resp_times) / len(resp_times), 1) if resp_times else None

    # repeat calls: multiple calls linked to the same incident
    per_incident = Counter(c.incident_id for c in calls if c.incident_id)
    repeat_calls = sum(v - 1 for v in per_incident.values() if v > 1)

    recalc_events = db.scalars(select(IncidentEvent).where(IncidentEvent.event_type == "route_recalculated")).all()
    resolved_ids = {i.id for i in resolved}
    completed_scenarios = len(
        {c.scenario_id for c in calls if c.scenario_id and c.incident_id in resolved_ids}
    )

    return AnalyticsSummary(
        total_incidents=total,
        active_incidents=len(active),
        resolved_incidents=len(resolved),
        by_category=by_category,
        by_priority=by_priority,
        units_available=units_available,
        units_busy=units_busy,
        avg_response_sec=avg_response,
        repeat_calls=repeat_calls,
        open_calls=sum(1 for c in calls if c.status in ("new", "in_progress")),
        total_calls=len(calls),
        route_recalculations=len(recalc_events),
        completed_scenarios=completed_scenarios,
    )
