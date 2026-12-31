"""Signed notices to the systems connected to an organization.

Revision ID: 3a4b5c6d7e8f
Revises: 293a4b5c6d7e
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3a4b5c6d7e8f"
down_revision: str | None = "293a4b5c6d7e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("webhooks", "webhook_deliveries")
RULE = "institution_id = (SELECT NULLIF(current_setting('prescripta.institution_id', true), ''))"


def protect() -> Iterator[str]:
    for table in TABLES:
        yield f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"
        yield (
            f"CREATE POLICY institution_isolation ON {table} USING ({RULE}) WITH CHECK ({RULE})"
        )


def _moment(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "webhooks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column(
            "connection_id", sa.Integer(), sa.ForeignKey("api_connections.id"), nullable=False
        ),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("events", sa.JSON(), nullable=False),
        sa.Column("secret_encrypted", sa.String(300), nullable=False),
        _moment("created_at"),
        _moment("paused_at", nullable=True),
        sa.UniqueConstraint("connection_id"),
    )
    op.create_index("ix_webhooks_institution_id", "webhooks", ["institution_id"])
    op.create_table(
        "webhook_deliveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("webhook_id", sa.Integer(), sa.ForeignKey("webhooks.id"), nullable=False),
        sa.Column("message_id", sa.String(40), nullable=False),
        sa.Column("event", sa.String(40), nullable=False),
        sa.Column("subject", sa.String(60), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        _moment("next_attempt_at"),
        sa.Column("response_code", sa.Integer()),
        sa.Column("problem", sa.String(40)),
        _moment("created_at"),
        _moment("finished_at", nullable=True),
        sa.UniqueConstraint("message_id"),
    )
    for name, columns in (
        ("ix_webhook_deliveries_institution_id", ["institution_id"]),
        ("ix_webhook_deliveries_webhook_id", ["webhook_id"]),
        ("ix_webhook_deliveries_due", ["status", "next_attempt_at"]),
    ):
        op.create_index(name, "webhook_deliveries", columns)
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    op.drop_table("webhook_deliveries")
    op.drop_table("webhooks")
