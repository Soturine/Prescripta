"""Messages to patients: preferences, outbox, delivery receipts and password resets.

Revision ID: de5f60718293
Revises: cd4e5f607182

O lembrete deixa de guardar texto e canal: na hora, vira mensagem para quem ligou os avisos. O que
já constava como enviado pelo simulador antigo fica marcado como liberado.
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "de5f60718293"
down_revision: str | None = "cd4e5f607182"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "institution_isolation"


def _declared(name: str) -> str:
    return f"(SELECT NULLIF(current_setting('prescripta.{name}', true), ''))"


CURRENT = f"institution_id = {_declared('institution_id')}"
# Quem chega sem sessão prova a linha pelo hash: o endereço da senha ou a referência do canal.
PROVEN = {
    "portal_password_resets": "token_sha256",
    "outbound_messages": "provider_ref_sha256",
}
TABLES = ("portal_preferences", "message_receipts", *PROVEN)


def protect() -> Iterator[str]:
    for table in TABLES:
        rule = CURRENT
        if table in PROVEN:
            rule = f"{CURRENT} OR {PROVEN[table]} = {_declared('token_sha256')}"
        yield f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"
        yield f"CREATE POLICY {POLICY} ON {table} USING ({rule}) WITH CHECK ({CURRENT})"


def _moment(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _key(name: str, target: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.Integer(), sa.ForeignKey(f"{target}.id"), nullable=nullable)


def _owner() -> sa.Column:
    return sa.Column("institution_id", sa.String(100), nullable=False)


def upgrade() -> None:
    op.create_table(
        "portal_preferences",
        sa.Column(
            "account_id", sa.Integer(), sa.ForeignKey("portal_accounts.id"), primary_key=True
        ),
        _owner(),
        *(
            sa.Column(name, sa.Boolean(), nullable=False)
            for name in ("by_email", "by_sms", "by_whatsapp")
        ),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("quiet_start", sa.Integer(), nullable=False),
        sa.Column("quiet_end", sa.Integer(), nullable=False),
        _moment("email_failed_at", nullable=True),
        _moment("phone_failed_at", nullable=True),
        _moment("updated_at"),
    )
    op.create_index(
        "ix_portal_preferences_institution_id", "portal_preferences", ["institution_id"]
    )
    op.create_table(
        "outbound_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        _owner(),
        _key("account_id", "portal_accounts"),
        _key("patient_id", "patients", nullable=True),
        _key("appointment_id", "clinic_appointments", nullable=True),
        sa.Column("appointment_version", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("idempotency_key", sa.String(160), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        _moment("due_at"),
        _moment("expires_at"),
        sa.Column("problem", sa.String(40), nullable=True),
        sa.Column("provider_ref_sha256", sa.String(64), nullable=True),
        _moment("created_at"),
        _moment("sent_at", nullable=True),
        _moment("delivered_at", nullable=True),
        sa.UniqueConstraint("institution_id", "idempotency_key"),
    )
    op.create_index(
        "ix_outbound_messages_due", "outbound_messages", ["institution_id", "status", "due_at"]
    )
    for column in ("account_id", "provider_ref_sha256"):
        op.create_index(f"ix_outbound_messages_{column}", "outbound_messages", [column])
    op.create_table(
        "message_receipts",
        sa.Column("id", sa.Integer(), primary_key=True),
        _owner(),
        _key("message_id", "outbound_messages"),
        sa.Column("event_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        _moment("received_at"),
        sa.UniqueConstraint("institution_id", "event_sha256"),
    )
    op.create_index("ix_message_receipts_message_id", "message_receipts", ["message_id"])
    op.create_table(
        "portal_password_resets",
        sa.Column("id", sa.Integer(), primary_key=True),
        _owner(),
        _key("account_id", "portal_accounts"),
        sa.Column("token_sha256", sa.String(64), nullable=False, unique=True),
        _key("created_by_user_id", "users", nullable=True),
        _moment("created_at"),
        _moment("expires_at"),
        _moment("used_at", nullable=True),
    )
    for column in ("institution_id", "account_id"):
        op.create_index(
            f"ix_portal_password_resets_{column}", "portal_password_resets", [column]
        )
    with op.batch_alter_table("portal_settings") as batch:
        batch.add_column(sa.Column("sender_name", sa.String(60), nullable=True))
    with op.batch_alter_table("portal_accounts") as batch:
        batch.add_column(_moment("password_changed_at", nullable=True))
        batch.add_column(
            sa.Column(
                "password_changed_by_clinic",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )
    with op.batch_alter_table("clinic_reminders") as batch:
        batch.alter_column("sent_at", new_column_name="released_at")
        batch.drop_column("body")
        batch.drop_column("channel")
    op.execute("UPDATE clinic_reminders SET status = 'released' WHERE status = 'sent'")
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    op.execute("UPDATE clinic_reminders SET status = 'sent' WHERE status = 'released'")
    op.execute("UPDATE clinic_reminders SET status = 'cancelled' WHERE status = 'without_contact'")
    with op.batch_alter_table("clinic_reminders") as batch:
        batch.add_column(
            sa.Column("channel", sa.String(20), server_default="mock", nullable=False)
        )
        batch.add_column(sa.Column("body", sa.String(300), nullable=True))
        batch.alter_column("released_at", new_column_name="sent_at")
    with op.batch_alter_table("portal_accounts") as batch:
        batch.drop_column("password_changed_by_clinic")
        batch.drop_column("password_changed_at")
    with op.batch_alter_table("portal_settings") as batch:
        batch.drop_column("sender_name")
    for table in (
        "portal_password_resets",
        "message_receipts",
        "outbound_messages",
        "portal_preferences",
    ):
        op.drop_table(table)
