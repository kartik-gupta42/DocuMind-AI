from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    event,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Record

if TYPE_CHECKING:
    from app.models.accounts import User
    from app.models.vectors import Embedding


class Document(Record):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "classification_confidence BETWEEN 0 AND 1", name="classification_range"
        ),
        CheckConstraint("size_bytes > 0", name="positive_size"),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="valid_sha256"),
        UniqueConstraint("owner_id", "sha256"),
        CheckConstraint(
            "status IN ('pending','processing','ready','failed')", name="valid_status"
        ),
        Index("ix_documents_owner_time", "owner_id", "created_at"),
        Index("ix_documents_owner_status", "owner_id", "status"),
    )
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(512))
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(512), unique=True)
    media_type: Mapped[str] = mapped_column(String(128))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    category: Mapped[str | None] = mapped_column(String(64))
    category_override: Mapped[str | None] = mapped_column(String(64))
    classification_confidence: Mapped[float | None]
    model_version: Mapped[str | None] = mapped_column(String(80))
    language: Mapped[str | None] = mapped_column(String(16))
    file_metadata: Mapped[dict] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
    owner: Mapped[User] = relationship(back_populates="documents")
    pages: Mapped[list[DocumentPage]] = relationship(
        back_populates="document",
        order_by="DocumentPage.page_number",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    jobs: Mapped[list[ProcessingJob]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )


class DocumentPage(Record):
    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_id", "page_number"),
        CheckConstraint("page_number >= 1", name="one_based"),
        CheckConstraint("method IN ('digital','ocr','docx','blank')", name="method"),
        CheckConstraint(
            "confidence IS NULL OR (method = 'ocr' AND confidence BETWEEN 0 AND 1)",
            name="ocr_range",
        ),
    )
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE")
    )
    page_number: Mapped[int]
    method: Mapped[str | None] = mapped_column(String(16))
    confidence: Mapped[float | None]
    content: Mapped[str]
    locator: Mapped[str | None] = mapped_column(String(300))
    document: Mapped[Document] = relationship(back_populates="pages")
    chunks: Mapped[list[DocumentChunk]] = relationship(
        back_populates="page",
        order_by="DocumentChunk.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    entities: Mapped[list[ExtractedEntity]] = relationship(
        back_populates="page", cascade="all, delete-orphan", passive_deletes=True
    )


class DocumentChunk(Record):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("page_id", "position"),
        Index("ix_chunks_terms", "term_counts", postgresql_using="gin"),
        CheckConstraint(
            "position >= 0 AND start_offset >= 0 AND end_offset > start_offset AND char_length(content) = end_offset - start_offset",
            name="valid_span",
        ),
    )
    page_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_pages.id", ondelete="CASCADE")
    )
    heading: Mapped[str | None] = mapped_column(String(240))
    term_counts: Mapped[dict] = mapped_column(JSONB)
    token_count: Mapped[int]
    lexemes: Mapped[str] = mapped_column(Text)
    position: Mapped[int]
    content: Mapped[str]
    start_offset: Mapped[int]
    end_offset: Mapped[int]
    page: Mapped[DocumentPage] = relationship(back_populates="chunks")
    embeddings: Mapped[list[Embedding]] = relationship(
        back_populates="chunk", cascade="all, delete-orphan", passive_deletes=True
    )


class ExtractedEntity(Record):
    __tablename__ = "extracted_entities"
    __table_args__ = (
        CheckConstraint(
            "start_offset >= 0 AND end_offset > start_offset", name="valid_span"
        ),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
        UniqueConstraint("page_id", "start_offset", "end_offset", "label"),
    )
    page_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_pages.id", ondelete="CASCADE")
    )
    label: Mapped[str] = mapped_column(String(64), index=True)
    value: Mapped[str]
    start_offset: Mapped[int]
    end_offset: Mapped[int]
    confidence: Mapped[float | None]
    page: Mapped[DocumentPage] = relationship(back_populates="entities")


class ProcessingJob(Record):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','running','completed','failed','cancelled')",
            name="valid_status",
        ),
        CheckConstraint("attempts >= 0", name="valid_attempts"),
        CheckConstraint(
            "finished_at IS NULL OR (started_at IS NOT NULL AND finished_at >= started_at)",
            name="ordered_times",
        ),
        Index(
            "uq_jobs_embed",
            "document_id",
            unique=True,
            postgresql_where=text("kind = 'embed'"),
        ),
        Index("ix_jobs_queue", "status", "created_at"),
    )
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    index_profile: Mapped[str | None] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    attempts: Mapped[int] = mapped_column(server_default="0")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(80))
    document: Mapped[Document] = relationship(back_populates="jobs")


@event.listens_for(DocumentChunk, "before_insert")
@event.listens_for(DocumentChunk, "before_update")
def index_terms(mapper, connection, target):
    from app.ml.lexical_v1 import fields

    for key, value in fields(target.content).items():
        setattr(target, key, value)
