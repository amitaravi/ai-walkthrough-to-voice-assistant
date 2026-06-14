import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class Query(Base):
    __tablename__ = "queries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    app_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("apps.id"), nullable=False)
    input_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_language: Mapped[str | None] = mapped_column(String(2), nullable=True)
    audio_input_r2_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_audio_r2_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    matched_step_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    steps_matched_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    was_answered: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
