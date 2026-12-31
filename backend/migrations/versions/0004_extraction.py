"""Queue stored originals and record provenance of page text."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("document_pages", sa.Column("method", sa.String(16)))
    op.add_column("document_pages", sa.Column("confidence", sa.Float()))
    op.create_check_constraint(
        op.f("ck_document_pages_method"),
        "document_pages",
        "method IN ('digital','ocr','docx','blank')",
    )
    op.create_check_constraint(
        op.f("ck_document_pages_ocr_range"),
        "document_pages",
        "confidence IS NULL OR (method = 'ocr' AND confidence BETWEEN 0 AND 1)",
    )
    op.execute("""
    WITH queued AS (
        UPDATE documents d SET status='pending' WHERE status='ready'
        AND NOT EXISTS (SELECT FROM document_pages WHERE document_id=d.id)
        AND NOT EXISTS (SELECT FROM processing_jobs WHERE document_id=d.id AND kind='extract')
        RETURNING id
    )
    INSERT INTO processing_jobs(document_id,kind) SELECT id,'extract' FROM queued
    """)


def downgrade():
    op.drop_constraint(
        op.f("ck_document_pages_ocr_range"), "document_pages", type_="check"
    )
    op.drop_constraint(
        op.f("ck_document_pages_method"), "document_pages", type_="check"
    )
    op.drop_column("document_pages", "confidence")
    op.drop_column("document_pages", "method")
