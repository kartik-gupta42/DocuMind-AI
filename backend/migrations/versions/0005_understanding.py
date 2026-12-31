"""Schedule only extracted documents, leaving their pages intact."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("classification_confidence", sa.Float()))
    op.add_column("documents", sa.Column("model_version", sa.String(80)))
    op.add_column("documents", sa.Column("category_override", sa.String(64)))
    op.create_check_constraint(
        op.f("ck_documents_classification_range"),
        "documents",
        "classification_confidence BETWEEN 0 AND 1",
    )
    op.execute("""
        INSERT INTO processing_jobs(document_id,kind)
        SELECT id,'understand' FROM documents d WHERE status='ready'
        AND EXISTS (SELECT FROM document_pages WHERE document_id=d.id)
        AND NOT EXISTS (SELECT FROM processing_jobs WHERE document_id=d.id AND kind='understand')
    """)


def downgrade():
    op.execute("DELETE FROM processing_jobs WHERE kind='understand'")
    op.drop_constraint(
        op.f("ck_documents_classification_range"), "documents", type_="check"
    )
    for column in ("classification_confidence", "model_version", "category_override"):
        op.drop_column("documents", column)
