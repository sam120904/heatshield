"""Add subscriber consent evidence and contact verification state.

Revision ID: d79a3f5b21c4
Revises: c4a81b2f7d10
"""
from alembic import op
import sqlalchemy as sa


revision = "d79a3f5b21c4"
down_revision = "c4a81b2f7d10"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("subscribers", sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("subscribers", sa.Column("consent_policy_version", sa.String(length=32), nullable=True))
    op.add_column("subscribers", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("subscribers", sa.Column("verification_token_hash", sa.String(length=64), nullable=True))
    op.add_column("subscribers", sa.Column("verification_expires_at", sa.DateTime(timezone=True), nullable=True))
    # Legacy rows have no evidence of contact ownership or recorded consent. Preserve the
    # rows and their unsubscribe digests, but stop sending alerts until the user resubscribes.
    op.execute(sa.text("UPDATE subscribers SET active = 0"))


def downgrade():
    op.drop_column("subscribers", "verification_expires_at")
    op.drop_column("subscribers", "verification_token_hash")
    op.drop_column("subscribers", "verified_at")
    op.drop_column("subscribers", "consent_policy_version")
    op.drop_column("subscribers", "consent_at")
