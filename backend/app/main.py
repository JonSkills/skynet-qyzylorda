"""SKYNET QYZYLORDA — FastAPI application entrypoint."""
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

# allow running as `uvicorn app.main:app` from backend/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import cors_origin_list, settings  # noqa: E402
from app.database import init_db  # noqa: E402
from app.ws import emit, manager  # noqa: E402
from app.api import analytics, calls, demo, incidents, map as map_api, routes, scenarios, shift, simulation, units  # noqa: E402
from app.services.api_helpers import call_to_out, incident_to_out, unit_to_out  # noqa: E402
from app.services.simulation_engine import sim  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Call, Incident, Unit  # noqa: E402
from sqlalchemy import select  # noqa: E402

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
logger = logging.getLogger("skynet.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    await sim.start_loop()
    logger.info("%s backend started (demo_mode=%s, ai=%s)", settings.app_name, settings.demo_mode, "groq" if settings.groq_api_key else "fallback-only")
    yield
    await sim.stop_loop()
    logger.info("%s backend stopped", settings.app_name)


app = FastAPI(
    title="SKYNET QYZYLORDA API",
    description="AI-Powered Urban Emergency Digital Twin — demo dispatch center (NOT a real 112 service)",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origin_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(calls.router)
app.include_router(incidents.router)
app.include_router(routes.router)
app.include_router(units.router)
app.include_router(map_api.router)
app.include_router(analytics.router)
app.include_router(shift.router)
app.include_router(scenarios.router)
app.include_router(simulation.router)
app.include_router(demo.router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "app": settings.app_name,
        "demo_mode": settings.demo_mode,
        "ai_engine": "groq" if settings.groq_api_key else "fallback",
        "groq_model": settings.groq_model if settings.groq_api_key else None,
        "simulation": sim.state_out(),
    }


@app.websocket("/ws/events")
async def ws_events(ws: WebSocket):
    await manager.connect(ws)
    try:
        # hello: full state snapshot
        db = SessionLocal()
        try:
            incidents_rows = db.scalars(select(Incident).order_by(Incident.created_at.desc())).all()
            calls_rows = db.scalars(select(Call).order_by(Call.created_at.desc())).all()
            units_rows = db.scalars(select(Unit).order_by(Unit.type, Unit.id)).all()
            st = sim.state_out()
            await ws.send_json(
                {
                    "type": "hello",
                    "data": {
                        "sim": st,
                        "incidents": [incident_to_out(db, i) for i in incidents_rows],
                        "calls": [call_to_out(db, c) for c in calls_rows],
                        "units": [unit_to_out(u) for u in units_rows],
                        "ai_engine": "groq" if settings.groq_api_key else "fallback",
                        "demo_mode": settings.demo_mode,
                    },
                }
            )
        finally:
            db.close()
        while True:
            # keep-alive: client may send pings
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_json({"type": "pong", "data": {}})
    except WebSocketDisconnect:
        await manager.disconnect(ws)
    except Exception:  # noqa: BLE001
        await manager.disconnect(ws)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
