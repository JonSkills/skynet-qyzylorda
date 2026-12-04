"""SKYNET QYZYLORDA — demo game economy constants (911-Operator style).

Mirrors the rules in app/api/shift.py so mission results can show the exact
payout / reputation the shift summary will grant for a resolved incident.
Keep in sync with /api/shift/summary.
"""

# Payout per resolved incident by priority (dollars) — see api/shift.py.
PAYOUT_BY_PRIORITY: dict[str, float] = {"critical": 1200.0, "high": 800.0, "medium": 500.0, "low": 300.0}

# Reputation: full coverage vs partial (some required services not dispatched).
REP_GOOD, REP_PARTIAL, REP_IGNORED = 3.0, 1.0, -3.0


def incident_payout(priority: str) -> float:
    return PAYOUT_BY_PRIORITY.get(priority, 300.0)


def incident_rep(priority: str, missing_services: list[str]) -> float:
    return REP_PARTIAL if missing_services else REP_GOOD
