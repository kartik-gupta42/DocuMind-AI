from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Record


class GraphEntity(Record):
    __tablename__ = "graph_entities"
    __table_args__ = (
        UniqueConstraint("owner_id", "kind", "normalized"),
        UniqueConstraint("owner_id", "id"),
        Index("ix_graph_lookup", "owner_id", "normalized"),
    )
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))
    normalized: Mapped[str] = mapped_column(String(768))
    name: Mapped[str] = mapped_column(String(240))


class GraphMention(Record):
    __tablename__ = "graph_mentions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner_id", "entity_id"],
            ["graph_entities.owner_id", "graph_entities.id"],
            name="fk_graph_entity_id",
            ondelete="CASCADE",
        ),
        UniqueConstraint("page_id", "entity_id", "start_offset", "end_offset"),
        Index("ix_graph_mentions_owner", "owner_id", "entity_id"),
        CheckConstraint(
            "start_offset>=0 AND end_offset>start_offset", name="mention_span"
        ),
    )
    owner_id: Mapped[UUID]
    entity_id: Mapped[UUID]
    page_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_pages.id", ondelete="CASCADE")
    )
    start_offset: Mapped[int]
    end_offset: Mapped[int]
    original: Mapped[str] = mapped_column(String(240))


class GraphRelationship(Record):
    __tablename__ = "graph_relationships"
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner_id", "subject_id"],
            ["graph_entities.owner_id", "graph_entities.id"],
            name="fk_graph_subject_id",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["owner_id", "object_id"],
            ["graph_entities.owner_id", "graph_entities.id"],
            name="fk_graph_object_id",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "page_id",
            "kind",
            "subject_id",
            "object_id",
            "start_offset",
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_graph_out", "owner_id", "subject_id", "kind"),
        Index("ix_graph_in", "owner_id", "object_id", "kind"),
        CheckConstraint(
            "start_offset>=0 AND end_offset>start_offset", name="relation_span"
        ),
        CheckConstraint(
            "kind IN ('MENTIONS','USES','WORKS_FOR','LOCATED_IN','RELATED_TO')",
            name="relation_kind",
        ),
    )
    owner_id: Mapped[UUID]
    page_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_pages.id", ondelete="CASCADE")
    )
    subject_id: Mapped[UUID | None]
    object_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(24))
    start_offset: Mapped[int]
    end_offset: Mapped[int]
