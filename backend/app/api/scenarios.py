"""Scenarios API — list prepared demo scenarios and start them."""
import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.sim import ScenarioOut, ScenarioStartOut
from ..services import scenario_engine
from ..services.simulation_engine import sim
from ..ws import emit

logger = logging.getLogger("skynet.api.scenarios")
router = APIRouter(prefix="/api/scenarios", tags=["scenarios"])


@router.get("", response_model=list[ScenarioOut])
def list_scenarios(db: Session = Depends(get_db)):
    return scenario_engine.list_scenarios(db)


@router.post("/{scenario_id}/start", response_model=ScenarioStartOut)
async def start_scenario(scenario_id: str, db: Session = Depends(get_db)):
    """Start a prepared scenario: calls appear (scripted), dynamic events scheduled."""
    result = await scenario_engine.start_scenario(db, scenario_id)
    # Auto-start the simulation clock so scheduled calls/dynamic events fire.
    if sim.state != "running":
        sim.start()
    await emit("scenario_started", result)
    await emit("simulation_resumed", sim.state_out())
    return result
