"""Units API — list, status, manual recall."""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Dispatch, Incident, Unit
from ..services.api_helpers import unit_to_out
from ..services.dispatch_engine import add_event
from ..ws import emit

logger = logging.getLogger("skynet.api.units")
router = APIRouter(prefix="/api/units", tags=["units"])


@router.get("")
def list_units(db: Session = Depends(get_db)):
    units = db.scalars(select(Unit).order_by(Unit.type, Unit.id)).all()
    return [unit_to_out(u) for u in units]


@router.post("/{unit_id}/recall")
async def recall_unit(unit_id: int, db: Session = Depends(get_db)):
    """Manually return a unit to base (only en_route; on_scene needs incident resolve)."""
    unit = db.get(Unit, unit_id)
    if unit is None:
        raise HTTPException(status_code=404, detail="Unit not found")
    if unit.status == "available":
        raise HTTPException(status_code=409, detail="Unit is already available")
    if unit.status == "on_scene":
        raise HTTPException(status_code=409, detail="Бригада на месте — завершите происшествие")
    d = db.scalars(select(Dispatch).where(Dispatch.unit_id == unit.id, Dispatch.status == "en_route")).first()
    if d:
        d.status = "cancelled"
        from datetime import datetime

        d.completed_at = datetime.utcnow()
        add_event(db, d.incident_id, "dispatch_cancelled", f"Бригада {unit.name} отозвана диспетчером")
        inc = db.get(Incident, d.incident_id)
        if inc and inc.status == "dispatched":
            still = db.scalars(select(Dispatch).where(Dispatch.incident_id == inc.id, Dispatch.status.in_(["en_route", "on_scene"]))).first()
            if not still:
                inc.status = "awaiting_dispatch"
    unit.status = "available"
    unit.current_incident_id = None
    unit.latitude = unit.base_latitude
    unit.longitude = unit.base_longitude
    db.commit()
    await emit("unit_recalled", unit_to_out(unit))
    return unit_to_out(unit)
