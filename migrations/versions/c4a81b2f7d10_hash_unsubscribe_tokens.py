"""Hash stored unsubscribe capabilities and add issued-token storage.

Revision ID: c4a81b2f7d10
Revises: 627eb5bd3323
"""
import hashlib

from alembic import op
import sqlalchemy as sa


revision = "c4a81b2f7d10"
down_revision = "627eb5bd3323"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    rows = connection.execute(sa.text("SELECT id, unsubscribe_token FROM subscribers")).all()
    for subscriber_id, token in rows:
        if token:
            token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
            connection.execute(sa.text(
                "UPDATE subscribers SET unsubscribe_token = :token_hash WHERE id = :subscriber_id"),
                {"token_hash": token_hash, "subscriber_id": subscriber_id})

    inspector = sa.inspect(connection)
    if not inspector.has_table("subscriber_tokens"):
        op.create_table(
            "subscriber_tokens",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("subscriber_id", sa.Integer(),
                      sa.ForeignKey("subscribers.id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        inspector = sa.inspect(connection)
    indexes = {index["name"] for index in inspector.get_indexes("subscriber_tokens")}
    if "ix_subscriber_tokens_subscriber_id" not in indexes:
        op.create_index("ix_subscriber_tokens_subscriber_id", "subscriber_tokens", ["subscriber_id"])
    if "ix_subscriber_tokens_token_hash" not in indexes:
        op.create_index("ix_subscriber_tokens_token_hash", "subscriber_tokens", ["token_hash"], unique=True)


def downgrade():
    raise RuntimeError(
        "Unsubscribe-token hashing is intentionally forward-only: raw legacy tokens cannot be restored. "
        "Roll back application code with a compatible release instead of downgrading this schema."
    )
