"""Subscription to Prescripta: prices, checkouts, subscriptions, invoices and provider notices.

Revision ID: f0718293a4b5
Revises: ef60718293a4

Fica separada do financeiro da clínica, em tabelas e em capacidade. A volta recusa enquanto houver
assinatura em vigor, para não deixar uma cobrança correndo sem ninguém para acompanhar.
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f0718293a4b5"
down_revision: str | None = "ef60718293a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "institution_isolation"
NEW = "subscription.manage"
NEEDS = "organization.manage"


def _declared(name: str) -> str:
    return f"(SELECT NULLIF(current_setting('prescripta.{name}', true), ''))"


CURRENT = f"institution_id = {_declared('institution_id')}"
# O aviso do fornecedor chega sem sessão e prova a linha pela referência que traz.
PROVEN = {
    "billing_checkouts": "provider_ref_sha256",
    "billing_subscriptions": "provider_ref_sha256",
}
TABLES = ("billing_invoices", *PROVEN)


def protect() -> Iterator[str]:
    for table in TABLES:
        rule = CURRENT
        if table in PROVEN:
            rule = f"{CURRENT} OR {PROVEN[table]} = {_declared('token_sha256')}"
        yield f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"
        yield f"CREATE POLICY {POLICY} ON {table} USING ({rule}) WITH CHECK ({CURRENT})"


def _rewrite_capabilities(change) -> None:
    users = sa.table("users", sa.column("id", sa.Integer), sa.column("capabilities", sa.JSON))
    connection = op.get_bind()
    for row in connection.execute(sa.select(users)).all():
        before = list(row.capabilities or [])
        after = change(before)
        if after != before:
            connection.execute(
                users.update().where(users.c.id == row.id).values(capabilities=after)
            )


def upgrade() -> None:
    with op.batch_alter_table("institutions") as batch:
        batch.add_column(sa.Column("subscribed_until", sa.Date(), nullable=True))
    op.create_table(
        "billing_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("event_id", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(255), nullable=False),
        sa.Column("subscription_ref", sa.String(255), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("repeats", sa.Integer(), nullable=False),
        sa.Column("problem", sa.String(40), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "event_id"),
    )
    op.create_table(
        "billing_prices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("plan", sa.String(40), nullable=False),
        sa.Column("interval", sa.String(10), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("trial_days", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount > 0 AND trial_days >= 0", name="ck_billing_price_amount"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "billing_simulated",
        sa.Column("ref", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("ref"),
    )
    op.create_table(
        "billing_subscriptions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("provider_ref", sa.String(255), nullable=False),
        sa.Column("provider_ref_sha256", sa.String(64), nullable=False),
        sa.Column("price_id", sa.Integer(), nullable=False),
        sa.Column("pending_price_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("cancelling", sa.Boolean(), nullable=False),
        sa.Column("late_since", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["pending_price_id"], ["billing_prices.id"]),
        sa.ForeignKeyConstraint(["price_id"], ["billing_prices.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_ref_sha256"),
    )
    op.create_index(
        "ix_billing_subscriptions_institution_id", "billing_subscriptions", ["institution_id"]
    )
    op.create_table(
        "billing_checkouts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("price_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("provider_ref", sa.String(255), nullable=False),
        sa.Column("provider_ref_sha256", sa.String(64), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("idempotency_key", sa.String(160), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["price_id"], ["billing_prices.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "idempotency_key"),
        sa.UniqueConstraint("provider_ref_sha256"),
    )
    op.create_index("ix_billing_checkouts_institution_id", "billing_checkouts", ["institution_id"])
    op.create_table(
        "billing_invoices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("subscription_id", sa.Integer(), nullable=False),
        sa.Column("provider_ref", sa.String(255), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["subscription_id"], ["billing_subscriptions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subscription_id", "provider_ref"),
    )
    op.create_index("ix_billing_invoices_institution_id", "billing_invoices", ["institution_id"])

    _rewrite_capabilities(lambda held: [*held, NEW] if NEEDS in held and NEW not in held else held)
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    running = op.get_bind().scalar(
        sa.text(
            "SELECT COUNT(*) FROM billing_subscriptions "
            "WHERE status NOT IN ('canceled', 'incomplete', 'incomplete_expired')"
        )
    )
    if running:
        raise RuntimeError(
            f"Há {running} assinaturas em vigor, que a versão anterior não acompanha. "
            "Cancele no fornecedor ou restaure o backup feito antes de atualizar."
        )
    _rewrite_capabilities(lambda held: [item for item in held if item != NEW])
    for table in (
        "billing_invoices",
        "billing_checkouts",
        "billing_subscriptions",
        "billing_simulated",
        "billing_prices",
        "billing_events",
    ):
        op.drop_table(table)
    with op.batch_alter_table("institutions") as batch:
        batch.drop_column("subscribed_until")
