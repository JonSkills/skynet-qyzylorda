"""Shift summary — game economy, computed from real DB records (911-Operator style).

Everything is derived (no stored money): income for resolved incidents,
fines for ignored calls / uncovered services, penalties for wasted
dispatches, per-dispatch salary and vehicle maintenance.
"""
import json
import logging

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Call, Dispatch, Incident, Unit

logger = logging.getLogger("skynet.api.shift")
router = APIRouter(prefix="/api/shift", tags=["shift"])

# --- Economy rules (demo, explainable) -------------------------------------
PAYOUT_BY_PRIORITY = {"critical": 1200, "high": 800, "medium": 500, "low": 300}
FINE_IGNORED_CALL = 150          # за проигнорированный вызов
FINE_UNCOVERED_SERVICE = 200     # за каждую не направленную нужную службу
COST_CANCELLED_DISPATCH = 100    # отменённое назначение (ресурсы простаивали)
SALARY_PER_DISPATCH = 100        # зарплата за выезд
MAINT_PER_DISPATCH = 50          # техобслуживание за выезд
REP_GOOD, REP_PARTIAL, REP_IGNORED = 3, 1, -3
# ---------------------------------------------------------------------------

ARRIVED_STATUSES = ("on_scene", "returned")


def _services(inc: Incident) -> list[str]:
    try:
        return json.loads(inc.services_required or "[]")
    except json.JSONDecodeError:
        return []


def _incidents_by_id(incs):
    return {i.id: i for i in incs}


@router.get("/summary")
def shift_summary(db: Session = Depends(get_db)):
    incidents = db.scalars(select(Incident)).all()
    calls = db.scalars(select(Call)).all()
    dispatches = db.scalars(select(Dispatch)).all()
    units = {u.id: u for u in db.scalars(select(Unit)).all()}

    resolved = [i for i in incidents if i.status == "resolved"]
    ignored_calls = [c for c in calls if c.status == "ignored"]
    cancelled = [d for d in dispatches if d.status == "cancelled"]

    income = sum(PAYOUT_BY_PRIORITY.get(i.priority, 300) for i in resolved)

    uncovered_services = 0
    reputation = 0
    for i in resolved:
        needed = [s for s in _services(i) if s in ("fire", "ambulance", "police", "rescue")]
        done = {
            units[d.unit_id].type
            for d in dispatches
            if d.incident_id == i.id and d.status in ARRIVED_STATUSES and d.unit_id in units
        }
        missing = [s for s in needed if s not in done]
        uncovered_services += len(missing)
        reputation += REP_PARTIAL if missing else REP_GOOD
    fines = len(ignored_calls) * FINE_IGNORED_CALL + uncovered_services * FINE_UNCOVERED_SERVICE
    mistakes = len(cancelled) * COST_CANCELLED_DISPATCH
    salary = len([d for d in dispatches if d.status != "cancelled"]) * SALARY_PER_DISPATCH
    maintenance = len([d for d in dispatches if d.status != "cancelled"]) * MAINT_PER_DISPATCH
    for _ in ignored_calls:
        reputation += REP_IGNORED

    profit = income - fines - mistakes - salary - maintenance
    eff_denom = len(resolved) + len(ignored_calls)
    efficiency = round(100 * len(resolved) / eff_denom) if eff_denom else 0

    return {
        "money": {
            "income": income,
            "fines": fines,
            "mistakes": mistakes,
            "salary": salary,
            "maintenance": maintenance,
            "profit": profit,
        },
        "reputation": reputation,
        "efficiency_pct": efficiency,
        "stats": {
            "resolved": len(resolved),
            "active": sum(1 for i in incidents if i.status != "resolved"),
            "in_queue": sum(1 for c in calls if c.status in ("new", "in_progress")),
            "ignored": len(ignored_calls),
            "total_calls": len(calls),
        },
        "rules": {
            "payout": PAYOUT_BY_PRIORITY,
            "fine_ignored_call": FINE_IGNORED_CALL,
            "fine_uncovered_service": FINE_UNCOVERED_SERVICE,
            "cost_cancelled_dispatch": COST_CANCELLED_DISPATCH,
            "salary_per_dispatch": SALARY_PER_DISPATCH,
            "maintenance_per_dispatch": MAINT_PER_DISPATCH,
        },
    }
