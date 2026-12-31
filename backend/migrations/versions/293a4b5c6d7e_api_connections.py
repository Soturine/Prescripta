"""Connections of other systems, acting for the member who asked for them.

Revision ID: 293a4b5c6d7e
Revises: 18293a4b5c6d
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "293a4b5c6d7e"
down_revision: str | None = "18293a4b5c6d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "api_connections"
POLICY = "institution_isolation"


def _declared(name: str) -> str:
    return f"(SELECT NULLIF(current_setting('prescripta.{name}', true), ''))"


CURRENT = f"institution_id = {_declared('institution_id')}"
# Antes de se saber a organização, a linha é provada pelo resumo do código apresentado.
RULE = f"{CURRENT} OR token_sha256 = {_declared('token_sha256')}"


def protect() -> Iterator[str]:
    yield f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY"
    yield f"CREATE POLICY {POLICY} ON {TABLE} USING ({RULE}) WITH CHECK ({CURRENT})"


def _moment(name: str, *, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("purpose", sa.String(300), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("token_sha256", sa.String(64), nullable=False),
        _moment("created_at", nullable=False),
        _moment("expires_at", nullable=False),
        _moment("approved_at"),
        sa.Column("approved_by_user_id", sa.Integer(), sa.ForeignKey("users.id")),
        _moment("revoked_at"),
        _moment("last_used_at"),
        sa.UniqueConstraint("token_sha256"),
    )
    op.create_index("ix_api_connections_institution_id", TABLE, ["institution_id"])
    op.create_index("ix_api_connections_user_id", TABLE, ["user_id"])
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    op.drop_table(TABLE)
