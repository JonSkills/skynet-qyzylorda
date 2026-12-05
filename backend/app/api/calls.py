"""Calls API — incoming calls, caller dialogue, AI analysis."""
import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Call, Incident
from ..schemas.ai import AIAnalysis
from ..schemas.call import AnalyzeRequest, CallCreate, CallOut, ReplyOut, ReplyRequest
from ..services import ai_engine
from ..services.api_helpers import call_to_out
from ..services.caller_engine import answer_question, random_caller_name
from ..services.scenario_engine import get_scenario_config
from ..ws import emit
from ..config import settings

logger = logging.getLogger("skynet.api.calls")
router = APIRouter(prefix="/api/calls", tags=["calls"])


@router.post("", response_model=CallOut, status_code=201)
async def create_call(body: CallCreate, db: Session = Depends(get_db)):
    """Create an incoming call. Runs AI triage immediately (Groq or fallback)."""
    if len(body.text) > settings.max_call_text_len:
        raise HTTPException(status_code=422, detail="Текст обращения слишком длинный")

    language = body.language
    scenario_cfg = None
    if body.scenario_id:
        try:
            scenario_cfg = get_scenario_config(db, body.scenario_id)
        except HTTPException:
            raise HTTPException(status_code=404, detail=f"Сценарий '{body.scenario_id}' не найден")
        if not language:
            language = (scenario_cfg.get("calls") or [{}])[0].get("language", "ru")
    if not language:
        language = ai_engine.detect_language(body.text)

    caller_name = body.caller_name or random_caller_name(language)
    from ..models import Caller
    from ..services.caller_engine import make_dialogue_state

    # Scripted answers only for scenario callers; free-form caller knows nothing extra.
    answers, facts = {}, {}
    if scenario_cfg:
        first = (scenario_cfg.get("calls") or [{}])[0]
        caller_def = first.get("caller", {})
        answers = caller_def.get("answers", {})
        facts = caller_def.get("facts", {})

    caller = Caller(
        display_name=caller_name,
        language=language,
        dialogue_state=make_dialogue_state(facts, answers, language),
        is_demo=True,
    )
    db.add(caller)
    db.flush()

    call = Call(
        text=body.text[: settings.max_call_text_len],
        language=language,
        caller_id=caller.id,
        scenario_id=body.scenario_id,
        scenario_index=0 if body.scenario_id else None,
        status="new",
        is_demo=True,
    )
    db.add(call)
    db.commit()
    db.refresh(call)

    # AI triage (blocking is fine: SQLite + local LLM call with timeout)
    analysis = await ai_engine.analyze(call.text, [], language)
    call.analysis = json.dumps(analysis.model_dump(), ensure_ascii=False)
    call.status = "in_progress"
    db.commit()
    db.refresh(call)

    logger.info("Call #%d created (%s/%s, engine=%s)", call.id, analysis.category, analysis.priority, analysis.engine)
    await emit("new_call", call_to_out(db, call))
    await emit(
        "ai_analysis_completed",
        {"call_id": call.id, "analysis": analysis.model_dump(), "engine": analysis.engine},
    )
    return call_to_out(db, call)


@router.get("", response_model=list[CallOut])
def list_calls(db: Session = Depends(get_db)):
    calls = db.scalars(select(Call).order_by(Call.created_at.desc())).all()
    return [call_to_out(db, c) for c in calls]


@router.get("/{call_id}", response_model=CallOut)
def get_call(call_id: int, db: Session = Depends(get_db)):
    call = db.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    return call_to_out(db, call)


@router.post("/{call_id}/reply", response_model=ReplyOut)
async def reply_to_caller(call_id: int, body: ReplyRequest, db: Session = Depends(get_db)):
    """Dispatcher asks a clarifying question; the (scripted) caller answers."""
    from ..models import Caller

    call = db.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    caller = db.get(Caller, call.caller_id) if call.caller_id else None
    if caller is None:
        raise HTTPException(status_code=409, detail="No caller attached to this call")
    result = answer_question(caller, body.question, call.text)
    call.status = "in_progress"
    db.commit()
    db.refresh(call)
    await emit("call_reply", {"call_id": call_id, "call": call_to_out(db, call), **result})
    return result


@router.post("/{call_id}/ignore")
async def ignore_call(call_id: int, db: Session = Depends(get_db)):
    """ИГНОРИРОВАТЬ: close the call without creating an incident (attracts a fine)."""
    from ..models import IncidentEvent

    call = db.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    if call.status in ("linked", "closed"):
        raise HTTPException(status_code=409, detail="Вызов уже обработан")
    call.status = "ignored"
    ev = IncidentEvent(incident_id=None, event_type="call_ignored", message=f"Обращение #{call.id} проигнорировано диспетчером")
    db.add(ev)
    db.commit()
    db.refresh(call)
    await emit("call_ignored", {"call_id": call.id})
    return {"ok": True, "call": call_to_out(db, call)}


@router.post("/{call_id}/analyze", response_model=AIAnalysis)
async def analyze_call(body: AnalyzeRequest, call_id: int, db: Session = Depends(get_db)):
    """Full AI re-analysis with dialogue context (Groq or fallback)."""
    call = db.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    from ..models import Caller

    caller = db.get(Caller, call.caller_id) if call.caller_id else None
    dialogue = []
    if caller:
        from ..services.caller_engine import load_state

        state = load_state(caller)
        dialogue = state.get("dialogue", [])
    analysis = await ai_engine.analyze(call.text, dialogue, call.language)
    if body.latitude is not None and body.longitude is not None:
        analysis.latitude = body.latitude
        analysis.longitude = body.longitude
        analysis.missing_information = [m for m in analysis.missing_information if "адрес" not in m.lower() and "мекенжай" not in m.lower()]
    if body.location_text:
        analysis.location_text = body.location_text
    call.analysis = json.dumps(analysis.model_dump(), ensure_ascii=False)
    db.commit()
    await emit("ai_analysis_completed", {"call_id": call.id, "analysis": analysis.model_dump(), "engine": analysis.engine})
    return analysis
