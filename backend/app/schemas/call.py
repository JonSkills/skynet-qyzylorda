from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CallCreate(BaseModel):
    text: str = Field(min_length=3, max_length=2000, description="Текст обращения (ru/kk)")
    language: str | None = Field(default=None, pattern=r"^(ru|kk)$", description="Язык, если известен заранее")
    caller_name: str | None = Field(default=None, max_length=120)
    scenario_id: str | None = Field(
        default=None,
        description="ID демо-сценария: заявитель отвечает по сценарию, точка и события заданы заранее",
    )


class CallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    language: str
    scenario_id: str | None
    status: str
    incident_id: int | None
    caller_name: str | None = None
    caller_language: str | None = None
    analysis: dict | None = None
    dialogue: list[dict] = []
    created_at: datetime


class ReplyRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500, description="Уточняющий вопрос диспетчера")


class ReplyOut(BaseModel):
    answer: str
    topic: str
    known: bool
    exchange_count: int
    caller_name: str
    caller_language: str


class AnalyzeRequest(BaseModel):
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_text: str | None = Field(default=None, max_length=300)
