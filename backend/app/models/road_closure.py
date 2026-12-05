from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class RoadClosure(Base):
    """Persisted road closure (synthetic / simulated)."""

    __tablename__ = "road_closures"

    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    geometry: Mapped[str] = mapped_column(Text, default="{}")  # JSON point + segments
    reason: Mapped[str] = mapped_column(String(300), default="")
    source: Mapped[str] = mapped_column(String(32), default="manual")
    is_simulated: Mapped[bool] = mapped_column(default=True)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
