"""Owner-scoped, versioned report cache and history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "reports",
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
        sa.Column(
            "owner_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("document_ids", ARRAY(sa.Uuid()), nullable=False),
        sa.Column("options", JSONB(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("result", JSONB()),
        sa.Column("attempt", sa.Uuid(), nullable=False),
        sa.UniqueConstraint("owner_id", "fingerprint"),
        sa.CheckConstraint(
            "status IN ('running','ready','failed')", name="report_status"
        ),
    )
    op.create_index("ix_reports_owner_created", "reports", ["owner_id", "created_at"])
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON reports TO documind_user")


def downgrade():
    op.drop_table("reports")
