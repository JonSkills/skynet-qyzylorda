from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class Dispatch(Base):
    __tablename__ = "dispatches"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("units.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="en_route")  # en_route|on_scene|cancelled|returned
    estimated_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    route_method: Mapped[str] = mapped_column(String(24), default="straight_demo")  # osrm|road_network_demo|road_network_blocked|straight_demo
    route_mode: Mapped[str] = mapped_column(String(24), default="optimal")  # fastest|shortest|optimal|alternative_*
    route_id: Mapped[int | None] = mapped_column(ForeignKey("routes.id"), nullable=True)
    route_points: Mapped[str] = mapped_column(Text, default="[]")  # JSON [[lat, lon], ...]
    traveled_m: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    arrived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # время прибытия на место (для скоринга)
