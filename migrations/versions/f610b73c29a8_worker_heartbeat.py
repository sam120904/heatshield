"""Track alert worker liveness.

Revision ID: f610b73c29a8
Revises: e2309a1c7b55
"""
from alembic import op
import sqlalchemy as sa


revision = "f610b73c29a8"
down_revision = "e2309a1c7b55"
branch_labels = None
depends_on = None


def upgrade():
    if not sa.inspect(op.get_bind()).has_table("worker_heartbeats"):
        op.create_table(
            "worker_heartbeats",
            sa.Column("name", sa.String(length=80), primary_key=True),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade():
    op.drop_table("worker_heartbeats")
