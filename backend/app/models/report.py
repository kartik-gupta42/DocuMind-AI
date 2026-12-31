from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Record


class Report(Record):
    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("owner_id", "fingerprint"),
        Index("ix_reports_owner_created", "owner_id", "created_at"),
        CheckConstraint("status IN ('running','ready','failed')", name="report_status"),
    )
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    document_ids: Mapped[list[UUID]] = mapped_column(ARRAY(PGUUID()))
    options: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(12))
    result: Mapped[dict | None] = mapped_column(JSONB)
    attempt: Mapped[UUID]
