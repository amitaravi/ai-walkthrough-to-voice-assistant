import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class KBEntry(Base):
    __tablename__ = "kb_entries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    app_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("apps.id"), nullable=False)
    version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("kb_versions.id"), nullable=True
    )
    step_number: Mapped[int] = mapped_column(Integer, nullable=False)
    instruction_en: Mapped[str] = mapped_column(Text, nullable=False)
    instruction_hi: Mapped[str | None] = mapped_column(Text, nullable=True)
    instruction_ta: Mapped[str | None] = mapped_column(Text, nullable=True)
    element_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    screen_context: Mapped[str | None] = mapped_column(String(120), nullable=True)
    chroma_doc_id_en: Mapped[str | None] = mapped_column(String(120), nullable=True)
    chroma_doc_id_hi: Mapped[str | None] = mapped_column(String(120), nullable=True)
    chroma_doc_id_ta: Mapped[str | None] = mapped_column(String(120), nullable=True)
    audio_en_r2_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    audio_hi_r2_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    audio_ta_r2_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
