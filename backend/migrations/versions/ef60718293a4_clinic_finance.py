"""Clinic finance: prices, charges, append-only ledger, packages, payouts, statement and closing.

Revision ID: ef60718293a4
Revises: de5f60718293

Quem cuida da agenda passa a receber; quem administra a organização passa a gerir o financeiro. A
volta recusa enquanto houver lançamento, porque a versão anterior não tem onde guardá-lo.
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ef60718293a4"
down_revision: str | None = "de5f60718293"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "institution_isolation"
CURRENT = "institution_id = (SELECT NULLIF(current_setting('prescripta.institution_id', true), ''))"
OWNED = (
    "finance_bills",
    "finance_charges",
    "finance_closings",
    "finance_entries",
    "finance_packages",
    "finance_payout_rules",
    "finance_prices",
    "finance_settings",
    "finance_statement_lines",
)
BY_PARENT = {
    "finance_charge_lines": ("charge_id", "finance_charges"),
    "finance_package_uses": ("package_id", "finance_packages"),
    "finance_payout_items": ("bill_id", "finance_bills"),
    "finance_postings": ("entry_id", "finance_entries"),
}
# Capacidade nova: o que a conta já precisa ter para recebê-la.
GRANTS = {
    "finance.receive": ({"schedule.manage"}, {"organization.manage"}),
    "finance.manage": ({"organization.manage"},),
}


def protect() -> Iterator[str]:
    rules = dict.fromkeys(OWNED, CURRENT) | {
        table: f"EXISTS (SELECT 1 FROM {parent} WHERE {parent}.id = {table}.{column})"
        for table, (column, parent) in BY_PARENT.items()
    }
    for table, rule in rules.items():
        yield f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"
        yield f"CREATE POLICY {POLICY} ON {table} USING ({rule}) WITH CHECK ({rule})"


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


def _grant(held: list[str]) -> list[str]:
    return [
        *held,
        *(
            name
            for name, options in GRANTS.items()
            if name not in held and any(needs <= set(held) for needs in options)
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "finance_settings",
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("last_number", sa.Integer(), nullable=False),
        sa.Column("closed_through", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.PrimaryKeyConstraint("institution_id"),
    )
    op.create_table(
        "finance_bills",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("payee_name", sa.String(160), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=True),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("description", sa.String(160), nullable=True),
        sa.Column("total", sa.BigInteger(), nullable=False),
        sa.Column("settled", sa.BigInteger(), nullable=False),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("cancelled_at IS NULL OR settled = 0", name="ck_finance_bill_cancelled"),
        sa.CheckConstraint(
            "total > 0 AND settled >= 0 AND settled <= total", name="ck_finance_bill_balance"
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["practitioner_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_finance_bills_institution_id", "finance_bills", ["institution_id"])
    op.create_table(
        "finance_closings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("through", sa.Date(), nullable=False),
        sa.Column("previous_through", sa.Date(), nullable=True),
        sa.Column("entries", sa.Integer(), nullable=False),
        sa.Column("ledger_sha256", sa.String(64), nullable=False),
        sa.Column("closed_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reopened_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reopen_reason", sa.String(200), nullable=True),
        sa.ForeignKeyConstraint(["closed_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["reopened_by_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_finance_closings_institution_id", "finance_closings", ["institution_id"])
    op.create_table(
        "finance_payout_rules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=True),
        sa.Column("percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("percent >= 0 AND percent <= 100", name="ck_finance_payout_percent"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["practitioner_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["service_id"], ["clinic_services.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_finance_payout_rules_institution_id", "finance_payout_rules", ["institution_id"]
    )
    op.create_table(
        "finance_prices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount >= 0", name="ck_finance_price_amount"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["service_id"], ["clinic_services.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("service_id", "valid_from"),
    )
    op.create_index("ix_finance_prices_institution_id", "finance_prices", ["institution_id"])
    op.create_table(
        "finance_charges",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("payer_name", sa.String(160), nullable=False),
        sa.Column("total", sa.BigInteger(), nullable=False),
        sa.Column("settled", sa.BigInteger(), nullable=False),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "cancelled_at IS NULL OR settled = 0", name="ck_finance_charge_cancelled"
        ),
        sa.CheckConstraint(
            "total > 0 AND settled >= 0 AND settled <= total", name="ck_finance_charge_balance"
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "number"),
    )
    op.create_index("ix_finance_charges_institution_id", "finance_charges", ["institution_id"])
    op.create_index("ix_finance_charges_patient_id", "finance_charges", ["patient_id"])
    op.create_table(
        "finance_charge_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("charge_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=True),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("description", sa.String(160), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_amount", sa.BigInteger(), nullable=False),
        sa.Column("discount", sa.BigInteger(), nullable=False),
        sa.Column("total", sa.BigInteger(), nullable=False),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "quantity > 0 AND unit_amount >= 0 AND discount >= 0 "
            "AND total = quantity * unit_amount - discount AND total >= 0",
            name="ck_finance_line_total",
        ),
        sa.ForeignKeyConstraint(["appointment_id"], ["clinic_appointments.id"]),
        sa.ForeignKeyConstraint(["charge_id"], ["finance_charges.id"]),
        sa.ForeignKeyConstraint(["service_id"], ["clinic_services.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_finance_charge_lines_charge_id", "finance_charge_lines", ["charge_id"])
    op.create_index(
        "uq_finance_line_appointment",
        "finance_charge_lines",
        ["appointment_id"],
        unique=True,
        postgresql_where=sa.text("released_at IS NULL"),
        sqlite_where=sa.text("released_at IS NULL"),
    )
    op.create_table(
        "finance_entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("charge_id", sa.Integer(), nullable=True),
        sa.Column("bill_id", sa.Integer(), nullable=True),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("reverses_id", sa.Integer(), nullable=True),
        sa.Column("method", sa.String(20), nullable=True),
        sa.Column("reference", sa.String(120), nullable=True),
        sa.Column("reason", sa.String(200), nullable=True),
        sa.Column("receipt_number", sa.Integer(), nullable=True),
        sa.Column("idempotency_key", sa.String(160), nullable=True),
        sa.Column("request_sha256", sa.String(64), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_finance_entry_amount"),
        sa.ForeignKeyConstraint(["bill_id"], ["finance_bills.id"]),
        sa.ForeignKeyConstraint(["charge_id"], ["finance_charges.id"]),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"]),
        sa.ForeignKeyConstraint(["reverses_id"], ["finance_entries.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "idempotency_key"),
    )
    op.create_index("ix_finance_entries_bill_id", "finance_entries", ["bill_id"])
    op.create_index("ix_finance_entries_charge_id", "finance_entries", ["charge_id"])
    op.create_index("ix_finance_entries_day", "finance_entries", ["institution_id", "occurred_on"])
    op.create_index("ix_finance_entries_patient_id", "finance_entries", ["patient_id"])
    op.create_index("ix_finance_entries_reverses_id", "finance_entries", ["reverses_id"])
    op.create_table(
        "finance_packages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("charge_id", sa.Integer(), nullable=False),
        sa.Column("sessions", sa.Integer(), nullable=False),
        sa.Column("used", sa.Integer(), nullable=False),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "sessions > 0 AND used >= 0 AND used <= sessions", name="ck_finance_package_used"
        ),
        sa.ForeignKeyConstraint(["charge_id"], ["finance_charges.id"]),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"]),
        sa.ForeignKeyConstraint(["service_id"], ["clinic_services.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_finance_packages_institution_id", "finance_packages", ["institution_id"])
    op.create_index("ix_finance_packages_patient_id", "finance_packages", ["patient_id"])
    op.create_table(
        "finance_package_uses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("package_id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["appointment_id"], ["clinic_appointments.id"]),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["package_id"], ["finance_packages.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_finance_package_uses_package_id", "finance_package_uses", ["package_id"])
    op.create_index(
        "uq_finance_package_use",
        "finance_package_uses",
        ["appointment_id"],
        unique=True,
        postgresql_where=sa.text("returned_at IS NULL"),
        sqlite_where=sa.text("returned_at IS NULL"),
    )
    op.create_table(
        "finance_postings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entry_id", sa.Integer(), nullable=False),
        sa.Column("account", sa.String(20), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("amount <> 0", name="ck_finance_posting_amount"),
        sa.ForeignKeyConstraint(["entry_id"], ["finance_entries.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entry_id", "account"),
    )
    op.create_table(
        "finance_statement_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("line_sha256", sa.String(64), nullable=False),
        sa.Column("account", sa.String(60), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("description", sa.String(200), nullable=False),
        sa.Column("entry_id", sa.Integer(), nullable=True),
        sa.Column("ignored_reason", sa.String(200), nullable=True),
        sa.Column("decided_by_user_id", sa.Integer(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount <> 0", name="ck_finance_statement_amount"),
        sa.CheckConstraint(
            "entry_id IS NULL OR ignored_reason IS NULL", name="ck_finance_statement_outcome"
        ),
        sa.ForeignKeyConstraint(["decided_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["entry_id"], ["finance_entries.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entry_id"),
        sa.UniqueConstraint("institution_id", "line_sha256"),
    )
    op.create_index(
        "ix_finance_statement_lines_institution_id", "finance_statement_lines", ["institution_id"]
    )
    op.create_table(
        "finance_payout_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bill_id", sa.Integer(), nullable=False),
        sa.Column("line_id", sa.Integer(), nullable=False),
        sa.Column("use_id", sa.Integer(), nullable=True),
        sa.Column("base_amount", sa.BigInteger(), nullable=False),
        sa.Column("percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["bill_id"], ["finance_bills.id"]),
        sa.ForeignKeyConstraint(["line_id"], ["finance_charge_lines.id"]),
        sa.ForeignKeyConstraint(["use_id"], ["finance_package_uses.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_finance_payout_items_bill", "finance_payout_items", ["bill_id"])
    op.create_index("ix_finance_payout_items_line", "finance_payout_items", ["line_id"])

    _rewrite_capabilities(_grant)
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    entries = op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM finance_entries"))
    if entries:
        raise RuntimeError(
            f"Há {entries} lançamentos financeiros, que a versão anterior não tem onde guardar. "
            "Exporte o financeiro e restaure o backup feito antes de atualizar."
        )
    _rewrite_capabilities(lambda held: [item for item in held if item not in GRANTS])
    for table in (
        "finance_payout_items",
        "finance_statement_lines",
        "finance_postings",
        "finance_package_uses",
        "finance_packages",
        "finance_entries",
        "finance_charge_lines",
        "finance_charges",
        "finance_prices",
        "finance_payout_rules",
        "finance_closings",
        "finance_bills",
        "finance_settings",
    ):
        op.drop_table(table)
