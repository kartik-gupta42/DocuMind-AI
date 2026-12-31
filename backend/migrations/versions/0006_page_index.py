"""Pin the cosine index to one embedding space and schedule existing analyses."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def cosine(predicate=None):
    op.drop_index("ix_embeddings_cosine", table_name="embeddings")
    op.create_index(
        "ix_embeddings_cosine",
        "embeddings",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
        postgresql_where=predicate,
    )


def upgrade():
    op.add_column("document_chunks", sa.Column("heading", sa.String(240)))
    op.add_column("processing_jobs", sa.Column("index_profile", sa.String(160)))
    op.add_column(
        "embeddings",
        sa.Column("dimensions", sa.Integer(), server_default="384", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_embeddings_dimensions"),
        "embeddings",
        "dimensions = vector_dims(embedding)",
    )
    op.create_index(
        "uq_jobs_embed",
        "processing_jobs",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("kind='embed'"),
    )
    cosine(
        sa.text(
            "model_name='intfloat/multilingual-e5-small' AND revision='614241f622f53c4eeff9890bdc4f31cfecc418b3'"
        )
    )
    op.execute("""
        INSERT INTO processing_jobs(document_id,kind)
        SELECT id,'embed' FROM documents d WHERE status='ready'
        AND EXISTS (SELECT FROM processing_jobs WHERE document_id=d.id AND kind='understand' AND status='completed')
        ON CONFLICT DO NOTHING
    """)


def downgrade():
    op.execute("DELETE FROM processing_jobs WHERE kind='embed'")
    cosine()
    op.drop_index("uq_jobs_embed", table_name="processing_jobs")
    op.drop_constraint(op.f("ck_embeddings_dimensions"), "embeddings", type_="check")
    op.drop_column("embeddings", "dimensions")
    op.drop_column("processing_jobs", "index_profile")
    op.drop_column("document_chunks", "heading")
