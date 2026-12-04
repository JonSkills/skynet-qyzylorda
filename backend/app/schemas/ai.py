"""AI analysis result — validated Pydantic schema (same for Groq and fallback)."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Category = Literal["fire", "accident", "medical", "crime", "flood", "infrastructure", "other"]
Priority = Literal["critical", "high", "medium", "low"]
Service = Literal["fire", "ambulance", "police", "rescue"]


class AIAnalysis(BaseModel):
    """Result of AI triage of an incoming call (+ dialogue context).

    latitude/longitude must come ONLY from geocoding or an explicit user
    pick on the map — the AI itself must never invent coordinates.
    """

    category: Category = "other"
    priority: Priority = "medium"
    language: Literal["ru", "kk", "other"] = "ru"
    summary: str = Field(default="", max_length=500)
    location_text: str | None = Field(default=None, max_length=300)
    latitude: float | None = None
    longitude: float | None = None
    people_at_risk: bool = False
    injured_count: int | None = None
    required_services: list[Service] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    reasoning_summary: str = Field(default="", max_length=800)
    engine: Literal["groq", "fallback"] = "fallback"

    @field_validator("required_services")
    @classmethod
    def _dedupe(cls, v: list[Service]) -> list[Service]:
        seen: list[Service] = []
        for s in v:
            if s not in seen:
                seen.append(s)
        return seen
