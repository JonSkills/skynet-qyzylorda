from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ScenarioOut(BaseModel):
    id: str
    name: str
    description: str
    call_count: int = 0
    has_dynamic_events: bool = False


class ScenarioStartOut(BaseModel):
    scenario_id: str
    started: bool
    created_call_ids: list[int]
    scheduled_calls: int
    message: str


class RoutingStatusOut(BaseModel):
    engine: str
    osrm_configured: bool = False
    nodes: int | None = None
    edges: int | None = None
    demo: bool = True


class SimulationStateOut(BaseModel):
    state: str  # stopped|running|paused
    speed: int
    sim_clock_sec: float
    running_units: int
    closures: int = 0
    routing: RoutingStatusOut | None = None


class SpeedRequest(BaseModel):
    multiplier: int = Field(ge=1, le=8)


class AnalyticsSummary(BaseModel):
    total_incidents: int
    active_incidents: int
    resolved_incidents: int
    by_category: dict[str, int]
    by_priority: dict[str, int]
    units_available: int
    units_busy: int
    avg_response_sec: float | None
    repeat_calls: int
    open_calls: int
    total_calls: int
    route_recalculations: int = 0
    completed_scenarios: int = 0
