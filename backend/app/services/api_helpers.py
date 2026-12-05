"""Serializers shared by REST + WebSocket (single source of truth)."""
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Call, Dispatch, Incident, Unit


def _parse_json(s: str | None, default):
    if not s:
        return default
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        return default


def call_to_out(db: Session, call: Call) -> dict:
    analysis = _parse_json(call.analysis, None)
    dialogue = []
    if call.caller and call.caller.dialogue_state:
        st = _parse_json(call.caller.dialogue_state, {})
        dialogue = st.get("dialogue", []) if isinstance(st, dict) else []
    return {
        "id": call.id,
        "text": call.text,
        "language": call.language,
        "scenario_id": call.scenario_id,
        "status": call.status,
        "incident_id": call.incident_id,
        "caller_name": call.caller.display_name if call.caller else None,
        "caller_language": call.caller.language if call.caller else call.language,
        "analysis": analysis,
        "dialogue": dialogue,
        "created_at": call.created_at.isoformat() if call.created_at else None,
    }


def unit_to_out(u: Unit) -> dict:
    return {
        "id": u.id,
        "name": u.name,
        "type": u.type,
        "latitude": u.latitude,
        "longitude": u.longitude,
        "base_latitude": u.base_latitude,
        "base_longitude": u.base_longitude,
        "status": u.status,
        "current_incident_id": u.current_incident_id,
        "speed_kmh": u.speed_kmh,
    }


def dispatch_to_out(d: Dispatch) -> dict:
    return {
        "id": d.id,
        "incident_id": d.incident_id,
        "unit_id": d.unit_id,
        "status": d.status,
        "estimated_sec": d.estimated_sec,
        "distance_m": d.distance_m,
        "traveled_m": round(d.traveled_m or 0.0, 1),
        "route_method": d.route_method,
        "route_mode": getattr(d, "route_mode", "optimal") or "optimal",
        "route_id": getattr(d, "route_id", None),
        "route_points": _parse_json(d.route_points, []),
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "completed_at": d.completed_at.isoformat() if d.completed_at else None,
    }


def incident_to_out(db: Session, inc: Incident, with_mission: bool = True) -> dict:
    dispatches = db.scalars(select(Dispatch).where(Dispatch.incident_id == inc.id)).all()
    unit_ids = [d.unit_id for d in dispatches]
    units = (
        {u.id: unit_to_out(u) for u in db.scalars(select(Unit).where(Unit.id.in_(unit_ids))).all()}
        if unit_ids
        else {}
    )
    calls = db.scalars(select(Call).where(Call.incident_id == inc.id)).all()
    out = {
        "id": inc.id,
        "description": inc.description,
        "category": inc.category,
        "priority": inc.priority,
        "language": inc.language,
        "summary": inc.summary,
        "location_text": inc.location_text,
        "latitude": inc.latitude,
        "longitude": inc.longitude,
        "status": inc.status,
        "services_required": _parse_json(inc.services_required, []),
        "ai_engine": inc.ai_engine,
        "created_at": inc.created_at.isoformat() if inc.created_at else None,
        "updated_at": inc.updated_at.isoformat() if inc.updated_at else None,
        "resolved_at": inc.resolved_at.isoformat() if inc.resolved_at else None,
        "dispatches": [dispatch_to_out(d) for d in dispatches],
        "units": [units[u] for u in units if u in units],
        "events": [
            {
                "id": e.id,
                "type": e.event_type,
                "message": e.message,
                "data": _parse_json(e.data, None),
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in inc_events(db, inc.id)
        ],
        "call_text": calls[0].text if calls else None,
    }
    if with_mission and inc.status == "resolved":
        from .dispatch_engine import build_mission_result

        out["mission_result"] = build_mission_result(db, inc)
    else:
        out["mission_result"] = None
    return out


def inc_events(db: Session, incident_id: int):
    from ..models import IncidentEvent

    return (
        db.scalars(select(IncidentEvent).where(IncidentEvent.incident_id == incident_id).order_by(IncidentEvent.created_at))
        .all()
    )
