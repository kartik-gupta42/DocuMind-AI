"""Per-owner SHA-256 duplicate prevention for original files."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    # Phase 5 had no server-side upload path. Never invent digests for legacy rows.
    op.add_column("documents", sa.Column("sha256", sa.String(64), nullable=False))
    op.create_check_constraint(
        op.f("ck_documents_valid_sha256"), "documents", "sha256 ~ '^[0-9a-f]{64}$'"
    )
    op.create_unique_constraint(
        "uq_documents_owner_id_sha256", "documents", ["owner_id", "sha256"]
    )


def downgrade():
    op.drop_constraint("uq_documents_owner_id_sha256", "documents", type_="unique")
    op.drop_constraint(op.f("ck_documents_valid_sha256"), "documents", type_="check")
    op.drop_column("documents", "sha256")
