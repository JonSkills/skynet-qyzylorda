from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class Route(Base):
    """Persisted route calculation / selection / recalculation record."""

    __tablename__ = "routes"

    id: Mapped[int] = mapped_column(primary_key=True)
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("units.id"), nullable=True, index=True)
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), nullable=True, index=True)
    geometry: Mapped[str] = mapped_column(Text, default="{}")  # GeoJSON LineString
    distance: Mapped[float] = mapped_column(Float, default=0.0)  # meters
    duration: Mapped[float] = mapped_column(Float, default=0.0)  # simulated seconds
    route_type: Mapped[str] = mapped_column(String(24), default="optimal")  # fastest|shortest|optimal|alternative
    routing_provider: Mapped[str] = mapped_column(String(32), default="road_network_demo")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
