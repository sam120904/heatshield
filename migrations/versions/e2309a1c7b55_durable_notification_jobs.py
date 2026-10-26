"""Add deduplicated alert keys and durable notification jobs.

Revision ID: e2309a1c7b55
Revises: d79a3f5b21c4
"""
from alembic import op
import sqlalchemy as sa


revision = "e2309a1c7b55"
down_revision = "d79a3f5b21c4"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    alert_columns = {column["name"] for column in inspector.get_columns("alerts")}
    if "dedupe_key" not in alert_columns:
        op.add_column("alerts", sa.Column("dedupe_key", sa.String(length=255), nullable=True))
    for alert_id, in connection.execute(sa.text("SELECT id FROM alerts WHERE dedupe_key IS NULL")).all():
        connection.execute(sa.text("UPDATE alerts SET dedupe_key = :key WHERE id = :id"),
                           {"key": f"legacy-alert-{alert_id}", "id": alert_id})

    inspector = sa.inspect(connection)
    indexes = {index["name"] for index in inspector.get_indexes("alerts")}
    if "ix_alerts_dedupe_key" not in indexes:
        op.create_index("ix_alerts_dedupe_key", "alerts", ["dedupe_key"], unique=True)

    inspector = sa.inspect(connection)
    if not inspector.has_table("notification_jobs"):
        op.create_table(
            "notification_jobs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("subscriber_id", sa.Integer(), sa.ForeignKey("subscribers.id"), nullable=False),
            sa.Column("alert_id", sa.Integer(), sa.ForeignKey("alerts.id"), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("attempt_count", sa.Integer(), nullable=False),
            sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("claimed_by", sa.String(length=80), nullable=True),
            sa.Column("last_error", sa.String(length=120), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("subscriber_id", "alert_id", name="uq_notification_subscriber_alert"),
        )
    inspector = sa.inspect(connection)
    indexes = {index["name"] for index in inspector.get_indexes("notification_jobs")}
    for name, columns in (
        ("ix_notification_jobs_subscriber_id", ["subscriber_id"]),
        ("ix_notification_jobs_alert_id", ["alert_id"]),
        ("ix_notification_jobs_status", ["status"]),
        ("ix_notification_jobs_available_at", ["available_at"]),
    ):
        if name not in indexes:
            op.create_index(name, "notification_jobs", columns)


def downgrade():
    op.drop_table("notification_jobs")
    op.drop_index("ix_alerts_dedupe_key", table_name="alerts")
    op.drop_column("alerts", "dedupe_key")
