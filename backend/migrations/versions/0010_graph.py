"""Owner-scoped graph and exact evidence spans."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def base():
    return [
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    ]


def span():
    return [
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column(
            "page_id",
            sa.Uuid(),
            sa.ForeignKey("document_pages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
    ]


def entity(field):
    return sa.ForeignKeyConstraint(
        ["owner_id", field],
        ["graph_entities.owner_id", "graph_entities.id"],
        name="fk_graph_" + field,
        ondelete="CASCADE",
    )


def upgrade():
    op.create_table(
        "graph_entities",
        *base(),
        sa.Column(
            "owner_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("normalized", sa.String(768), nullable=False),
        sa.Column("name", sa.String(240), nullable=False),
        sa.UniqueConstraint("owner_id", "kind", "normalized"),
        sa.UniqueConstraint("owner_id", "id"),
    )
    op.create_index("ix_graph_lookup", "graph_entities", ["owner_id", "normalized"])
    op.create_table(
        "graph_mentions",
        *base(),
        *span(),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("original", sa.String(240), nullable=False),
        entity("entity_id"),
        sa.UniqueConstraint("page_id", "entity_id", "start_offset", "end_offset"),
        sa.CheckConstraint(
            "start_offset>=0 AND end_offset>start_offset", name="mention_span"
        ),
    )
    op.create_index(
        "ix_graph_mentions_owner", "graph_mentions", ["owner_id", "entity_id"]
    )
    op.create_table(
        "graph_relationships",
        *base(),
        *span(),
        sa.Column("subject_id", sa.Uuid()),
        sa.Column("object_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        entity("subject_id"),
        entity("object_id"),
        sa.UniqueConstraint(
            "page_id",
            "kind",
            "subject_id",
            "object_id",
            "start_offset",
            postgresql_nulls_not_distinct=True,
        ),
        sa.CheckConstraint(
            "start_offset>=0 AND end_offset>start_offset", name="relation_span"
        ),
        sa.CheckConstraint(
            "kind IN ('MENTIONS','USES','WORKS_FOR','LOCATED_IN','RELATED_TO')",
            name="relation_kind",
        ),
    )
    op.create_index(
        "ix_graph_out", "graph_relationships", ["owner_id", "subject_id", "kind"]
    )
    op.create_index(
        "ix_graph_in", "graph_relationships", ["owner_id", "object_id", "kind"]
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON graph_entities, graph_mentions, graph_relationships TO documind_user"
    )


def downgrade():
    for name in ("graph_relationships", "graph_mentions", "graph_entities"):
        op.drop_table(name)
