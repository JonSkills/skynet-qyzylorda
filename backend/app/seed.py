"""Demo data seeding (idempotent — safe to run on every startup).

All units, scenarios and city objects are SYNTHETIC DEMO DATA (marked DEMO in
the UI). No real emergency facilities, no real persons, no real incidents.
"""
import json
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import Scenario, Unit

logger = logging.getLogger("skynet.seed")

DATA_DIR = Path(__file__).resolve().parent / "data"


def _load_units() -> list[dict]:
    with open(DATA_DIR / "demo_units.json", encoding="utf-8") as f:
        return json.load(f)


def _load_scenarios() -> list[dict]:
    with open(DATA_DIR / "demo_scenarios.json", encoding="utf-8") as f:
        return json.load(f)


def seed_demo_data(db: Session | None = None) -> None:
    """Seed demo units + scenarios. Never duplicates on re-run."""
    own_session = db is None
    if own_session:
        db = SessionLocal()
    try:
        _seed_units(db)
        _seed_scenarios(db)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Demo seed failed")
        raise
    finally:
        if own_session:
            db.close()


def _seed_units(db: Session) -> None:
    existing = set(db.scalars(select(Unit.id)).all())
    if existing:
        return  # units already seeded
    for u in _load_units():
        db.add(
            Unit(
                id=u["id"],
                name=u["name"],
                type=u["type"],
                latitude=u["lat"],
                longitude=u["lng"],
                base_latitude=u["lat"],
                base_longitude=u["lng"],
                status="available",
                speed_kmh=u.get("speed_kmh", 42.0),
                is_demo=True,
            )
        )
    logger.info("Seeded %d demo units", len(_load_units()))


def _seed_scenarios(db: Session) -> None:
    existing = {sc.id: sc for sc in db.scalars(select(Scenario)).all()}
    added = updated = 0
    for s in _load_scenarios():
        cfg_json = json.dumps(s, ensure_ascii=False)
        sc = existing.get(s["id"])
        if sc is None:
            db.add(
                Scenario(
                    id=s["id"],
                    name=s["name"],
                    description=s.get("description", ""),
                    configuration=cfg_json,
                )
            )
            added += 1
        elif sc.configuration != cfg_json:
            # scenario definitions are DEMO data — keep the DB in sync with the file
            sc.name = s["name"]
            sc.description = s.get("description", "")
            sc.configuration = cfg_json
            updated += 1
    if added or updated:
        logger.info("Scenarios: %d added, %d updated from demo_scenarios.json", added, updated)
