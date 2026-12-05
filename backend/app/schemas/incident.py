from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .ai import AIAnalysis


class IncidentCreate(BaseModel):
    call_id: int
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_text: str | None = Field(default=None, max_length=300)
    summary: str | None = Field(default=None, max_length=500)


class IncidentAnalyzeRequest(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    language: str | None = Field(default=None, pattern=r"^(ru|kk)$")
    dialogue: list[dict] = Field(default_factory=list)


class DispatchRequest(BaseModel):
    unit_ids: list[int] = Field(min_length=1, max_length=10)
    mode: str = Field(default="optimal", pattern=r"^(fastest|shortest|optimal)$")


class DispatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    unit_id: int
    status: str
    estimated_sec: float | None
    distance_m: float | None
    traveled_m: float = 0.0
    route_method: str
    route_mode: str = "optimal"
    route_id: int | None = None
    route_points: list = []
    created_at: datetime
    completed_at: datetime | None


class UnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: str
    latitude: float
    longitude: float
    base_latitude: float
    base_longitude: float
    status: str
    current_incident_id: int | None
    speed_kmh: float


class UnitMoveOut(BaseModel):
    unit_id: int
    dispatch_id: int
    lat: float
    lng: float
    progress: float
    eta_sec: float


class MissionResult(BaseModel):
    incident_id: int
    category: str
    priority: str
    final_status: str
    sim_duration_sec: float
    first_arrival_sec: float | None
    services_required: list[str]
    services_dispatched: list[str]
    services_missing: list[str] = []
    units_involved: list[str]
    score: int
    payment: float | None = None
    rep_reward: float | None = None
    score_breakdown: list[dict]
    mistakes: list[str]
    recommendations: list[str]
    timeline: list[dict]


class IncidentOut(BaseModel):
    id: int
    description: str
    category: str
    priority: str
    language: str
    summary: str | None
    location_text: str | None
    latitude: float | None
    longitude: float | None
    status: str
    services_required: list[str] = []
    ai_engine: str | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    dispatches: list[DispatchOut] = []
    units: list[UnitOut] = []
    events: list[dict] = []
    mission_result: MissionResult | None = None
    call_text: str | None = None
