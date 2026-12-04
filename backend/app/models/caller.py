from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class Caller(Base):
    """A (synthetic/demo) caller. dialogue_state is a JSON string with scripted facts."""

    __tablename__ = "callers"

    id: Mapped[int] = mapped_column(primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120), default="Анонимный заявитель")
    language: Mapped[str] = mapped_column(String(8), default="ru")
    dialogue_state: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(default=True)
