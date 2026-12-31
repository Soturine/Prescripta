"""Patient portal content: releases, uploads, data requests and published terms.

Revision ID: cd4e5f607182
Revises: bc3d4e5f6071

A volta recusa enquanto houver arquivo ou pedido esperando resposta da clínica.
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "cd4e5f607182"
down_revision: str | None = "bc3d4e5f6071"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "institution_isolation"
TABLES = (
    "portal_shares",
    "portal_uploads",
    "portal_requests",
    "portal_terms",
    "portal_term_decisions",
)
RULE = (
    "institution_id = "
    "(SELECT NULLIF(current_setting('prescripta.institution_id', true), ''))"
)


def protect() -> Iterator[str]:
    for table in TABLES:
        yield f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"
        yield f"CREATE POLICY {POLICY} ON {table} USING ({RULE}) WITH CHECK ({RULE})"


def _moment(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _key(name: str, target: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.Integer(), sa.ForeignKey(f"{target}.id"), nullable=nullable)


def _owner() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.String(100), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "portal_shares",
        *_owner(),
        _key("patient_id", "patients"),
        sa.Column("kind", sa.String(20), nullable=False),
        _key("document_id", "patient_clinical_documents", nullable=True),
        _key("record_id", "clinical_records", nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("with_representatives", sa.Boolean(), nullable=False),
        _key("shared_by_user_id", "users"),
        sa.Column("shared_by_name", sa.String(160), nullable=False),
        _moment("created_at"),
        _moment("valid_until", nullable=True),
        _moment("first_opened_at", nullable=True),
        _moment("revoked_at", nullable=True),
        _key("revoked_by_user_id", "users", nullable=True),
        sa.CheckConstraint(
            "(kind = 'document' AND document_id IS NOT NULL AND record_id IS NULL"
            " AND text IS NULL)"
            " OR (kind = 'record' AND record_id IS NOT NULL AND document_id IS NULL"
            " AND text IS NULL)"
            " OR (kind = 'guidance' AND text IS NOT NULL AND document_id IS NULL"
            " AND record_id IS NULL)",
            name="ck_portal_share_content",
        ),
    )
    for item in ("document", "record"):
        op.create_index(
            f"uq_portal_share_{item}",
            "portal_shares",
            [f"{item}_id"],
            unique=True,
            postgresql_where=sa.text("revoked_at IS NULL"),
            sqlite_where=sa.text("revoked_at IS NULL"),
        )
    op.create_table(
        "portal_uploads",
        *_owner(),
        _key("patient_id", "patients"),
        _key("account_id", "portal_accounts"),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("pages", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        _moment("created_at"),
        _key("reviewed_by_user_id", "users", nullable=True),
        _moment("reviewed_at", nullable=True),
        sa.Column("reason", sa.String(300), nullable=True),
        _key("document_id", "patient_clinical_documents", nullable=True),
    )
    op.create_table(
        "portal_requests",
        *_owner(),
        _key("patient_id", "patients"),
        _key("account_id", "portal_accounts"),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        _moment("created_at"),
        _key("assigned_user_id", "users", nullable=True),
        sa.Column("outcome", sa.String(20), nullable=True),
        sa.Column("answer", sa.Text(), nullable=True),
        _key("answered_by_user_id", "users", nullable=True),
        _moment("answered_at", nullable=True),
    )
    for table in ("portal_shares", "portal_uploads", "portal_requests"):
        for column in ("institution_id", "patient_id"):
            op.create_index(f"ix_{table}_{column}", table, [column])
    op.create_table(
        "portal_terms",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "institution_id", sa.String(100), sa.ForeignKey("institutions.id"), nullable=False
        ),
        sa.Column("key", sa.String(40), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("purpose", sa.String(300), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        _key("published_by_user_id", "users"),
        _moment("published_at"),
        _moment("retired_at", nullable=True),
        sa.UniqueConstraint("institution_id", "key", "version"),
    )
    op.create_table(
        "portal_term_decisions",
        *_owner(),
        _key("account_id", "portal_accounts"),
        _key("term_id", "portal_terms"),
        sa.Column("accepted", sa.Boolean(), nullable=False),
        _moment("created_at"),
    )
    for column in ("institution_id", "account_id"):
        op.create_index(
            f"ix_portal_term_decisions_{column}", "portal_term_decisions", [column]
        )
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    waiting = op.get_bind().scalar(
        sa.text(
            "SELECT (SELECT COUNT(*) FROM portal_uploads WHERE status = 'waiting')"
            " + (SELECT COUNT(*) FROM portal_requests WHERE answered_at IS NULL)"
        )
    )
    if waiting:
        raise RuntimeError(
            f"Há {waiting} envios ou pedidos de pacientes sem resposta, que a versão anterior não "
            "tem. Responda-os ou restaure o backup feito antes de atualizar."
        )
    for table in reversed(TABLES):
        op.drop_table(table)
