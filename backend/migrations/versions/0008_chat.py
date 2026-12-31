"""Persist validated citation snapshots and turn options."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("messages", sa.Column("details", JSONB()))


def downgrade():
    op.drop_column("messages", "details")
