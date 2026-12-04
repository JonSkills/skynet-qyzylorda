from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


class Call(Base):
    """Incoming call / citizen request."""

    __tablename__ = "calls"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(8), default="ru")
    caller_id: Mapped[int | None] = mapped_column(ForeignKey("callers.id"), nullable=True)
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scenario_index: Mapped[int | None] = mapped_column(nullable=True)  # index of this call inside the scenario
    status: Mapped[str] = mapped_column(String(32), default="new", index=True)  # new|in_progress|linked|closed
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), nullable=True)
    analysis: Mapped[str | None] = mapped_column(Text, nullable=True)  # latest AI analysis JSON
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(default=True)

    caller: Mapped["Caller | None"] = relationship(lazy="joined")  # noqa: F821
    incident: Mapped["Incident | None"] = relationship(lazy="joined")  # noqa: F821
