from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Record
from app.models.documents import DocumentChunk

DIMENSIONS = 384
MODEL = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"


class Embedding(Record):
    __tablename__ = "embeddings"
    __table_args__ = (
        UniqueConstraint("chunk_id", "model_name", "revision"),
        CheckConstraint("dimensions = vector_dims(embedding)", name="dimensions"),
        CheckConstraint("vector_norm(embedding) > 0", name="nonzero"),
        Index("ix_embeddings_model", "model_name", "revision"),
        Index(
            "ix_embeddings_cosine",
            "embedding",
            postgresql_where=text(
                f"model_name = '{MODEL}' AND revision = '{REVISION}'"
            ),
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
    dimensions: Mapped[int] = mapped_column(server_default="384")
    chunk_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="CASCADE")
    )
    model_name: Mapped[str] = mapped_column(String(200))
    revision: Mapped[str] = mapped_column(String(128))
    embedding: Mapped[list[float]] = mapped_column(Vector(DIMENSIONS))
    chunk: Mapped[DocumentChunk] = relationship(back_populates="embeddings")
