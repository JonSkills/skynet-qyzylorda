"""Scenario Engine — prepared, reproducible demo scenarios.

Scenarios are stored in backend/app/data/demo_scenarios.json and mirrored to
the `scenarios` table. Starting a scenario:
  * creates the first call immediately (scripted caller answers),
  * schedules the rest on the SIMULATION clock (reproducible timing),
  * schedules dynamic events (caller updates, road blocks, notes).

No random critical events: everything is scripted.
"""
import logging

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Call, Caller, Scenario
from . import ai_engine, caller_engine
from .simulation_engine import sim
from ..ws import emit

logger = logging.getLogger("skynet.scenario")


def get_scenario_config(db: Session, scenario_id: str) -> dict:
    sc = db.get(Scenario, scenario_id)
    if sc is None:
        raise HTTPException(status_code=404, detail=f"Scenario '{scenario_id}' not found")
    import json

    return json.loads(sc.configuration or "{}")


async def attach_analysis(db: Session, call: Call) -> None:
    """Run AI triage on a call (fallback/Groq) and persist the result.
    Scenario calls get the same instant analysis as free-form calls, so the
    AI ANALYSIS panel is filled as soon as the dispatcher opens the call."""
    import json

    try:
        analysis = await ai_engine.analyze(call.text, [], call.language)
        call.analysis = json.dumps(analysis.model_dump(), ensure_ascii=False)
        call.status = "in_progress"
        db.commit()
        db.refresh(call)
        await emit(
            "ai_analysis_completed",
            {"call_id": call.id, "analysis": analysis.model_dump(), "engine": analysis.engine},
        )
    except Exception:  # noqa: BLE001
        logger.exception("Scenario call #%s: AI triage failed", call.id)


async def create_call_from_def(db: Session, call_def: dict, scenario_id: str | None, call_index: int | None = None) -> Call:
    """Create a Call + scripted Caller from a scenario definition."""
    language = call_def.get("language", "ru")
    caller_def = call_def.get("caller", {})
    caller = Caller(
        display_name=caller_def.get("name", caller_engine.random_caller_name(language)),
        language=language,
        dialogue_state=caller_engine.make_dialogue_state(
            caller_def.get("facts"), caller_def.get("answers"), language
        ),
        is_demo=True,
    )
    db.add(caller)
    db.flush()
    call = Call(
        text=call_def["text"],
        language=language,
        caller_id=caller.id,
        scenario_id=scenario_id,
        scenario_index=call_index,
        status="new",
        is_demo=True,
    )
    db.add(call)
    db.commit()
    db.refresh(call)
    await attach_analysis(db, call)
    return call


async def start_scenario(db: Session, scenario_id: str) -> dict:
    cfg = get_scenario_config(db, scenario_id)
    created: list[int] = []
    scheduled = 0
    for i, call_def in enumerate(cfg.get("calls", [])):
        delay = float(call_def.get("delay_sec", 0))
        if delay <= 0:
            call = await create_call_from_def(db, call_def, scenario_id, i)
            created.append(call.id)
        else:
            sim.schedule(
                sim.clock + delay,
                "scenario_call",
                {**call_def, "scenario_id": scenario_id, "call_index": i},
            )
            scheduled += 1
    for ev in cfg.get("dynamic_events", []):
        sim.schedule(
            sim.clock + float(ev.get("at_sec", 0)),
            ev["type"],
            {k: v for k, v in ev.items() if k not in ("at_sec", "type")},
        )
    logger.info("Scenario %s started: %d calls now, %d scheduled", scenario_id, len(created), scheduled)
    return {
        "scenario_id": scenario_id,
        "started": True,
        "created_call_ids": created,
        "scheduled_calls": scheduled,
        "message": f"Сценарий «{cfg.get('name', scenario_id)}» запущен",
    }


def scenario_point_for(db: Session, call: Call) -> tuple[float, float, str | None] | None:
    """Prepared DEMO coordinates for a scenario call (used if the dispatcher
    did not pick a point on the map). Returns (lat, lng, address_text)."""
    if not call.scenario_id:
        return None
    try:
        cfg = get_scenario_config(db, call.scenario_id)
    except HTTPException:
        return None
    pts = cfg.get("points") or {}
    key = str(call.scenario_index) if call.scenario_index is not None else "0"
    pt = pts.get(key) or (pts.get("default") if len(cfg.get("calls", [])) == 1 else None)
    if pt:
        return (pt["lat"], pt["lng"], pt.get("address"))
    return None


def list_scenarios(db: Session) -> list[dict]:
    import json

    out = []
    for sc in db.scalars(select(Scenario).order_by(Scenario.id)).all():
        cfg = json.loads(sc.configuration or "{}")
        out.append(
            {
                "id": sc.id,
                "name": sc.name,
                "description": sc.description,
                "call_count": len(cfg.get("calls", [])),
                "has_dynamic_events": len(cfg.get("dynamic_events", [])) > 0,
            }
        )
    return out
