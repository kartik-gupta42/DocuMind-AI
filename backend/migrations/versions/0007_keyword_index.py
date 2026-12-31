"""Backfill multilingual BM25 postings without touching stored vectors."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from app.ml.lexical_v1 import fields

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    for name, kind in [
        ("term_counts", JSONB()),
        ("token_count", sa.Integer()),
        ("lexemes", sa.Text()),
    ]:
        op.add_column("document_chunks", sa.Column(name, kind))
    db = op.get_bind()
    table = sa.table(
        "document_chunks",
        sa.column("id", sa.Uuid()),
        sa.column("term_counts", JSONB()),
        sa.column("lexemes"),
        sa.column("token_count"),
    )
    while True:
        rows = db.execute(
            sa.text(
                "SELECT id,content FROM document_chunks WHERE token_count IS NULL LIMIT 256"
            )
        ).all()
        if not rows:
            break
        db.execute(
            table.update()
            .where(table.c.id == sa.bindparam("pk"))
            .values(
                term_counts=sa.bindparam("freq"),
                token_count=sa.bindparam("length"),
                lexemes=sa.bindparam("terms"),
            ),
            [
                {
                    "pk": uid,
                    "freq": parts["term_counts"],
                    "length": parts["token_count"],
                    "terms": parts["lexemes"],
                }
                for uid, body in rows
                for parts in [fields(body)]
            ],
        )
    for name in ("term_counts", "token_count", "lexemes"):
        op.alter_column("document_chunks", name, nullable=False)
    op.create_index(
        "ix_chunks_terms", "document_chunks", ["term_counts"], postgresql_using="gin"
    )


def downgrade():
    op.drop_index("ix_chunks_terms", table_name="document_chunks")
    for name in ("term_counts", "token_count", "lexemes"):
        op.drop_column("document_chunks", name)
