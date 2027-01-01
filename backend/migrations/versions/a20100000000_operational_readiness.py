"""Account e-mail, external sign-in and the staff calendar feed.

Revision ID: a20100000000
Revises: a20000000000

Only adds: no column or row of version 2.0 changes.
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a20100000000"
down_revision: str | None = "a20000000000"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "institution_isolation"


def _declared(name: str, cast: str = "") -> str:
    return f"(SELECT NULLIF(current_setting('prescripta.{name}', true), ''){cast})"


CURRENT = f"institution_id = {_declared('institution_id')}"
PERSON = f"identity_id = {_declared('identity_id', '::integer')}"
PROOF = _declared("token_sha256")

# O que pode ser lido ou alterado, e como a linha gravada precisa ficar.
RULES = {
    "account_mails": (CURRENT, CURRENT),
    "calendar_feeds": (f"{CURRENT} OR token_sha256 = {PROOF}", CURRENT),
    "identity_logins": (f"{PERSON} OR login_sha256 = {PROOF}", PERSON),
    "identity_tokens": (f"{PERSON} OR token_sha256 = {PROOF}", PERSON),
}


def protect() -> Iterator[str]:
    for table, (using, check) in RULES.items():
        yield f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"
        yield f"CREATE POLICY {POLICY} ON {table} USING ({using}) WITH CHECK ({check})"


def _moment(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _page_address(was: int, now: int) -> None:
    """O endereço de uma página de pagamento de verdade passa de 500 letras."""

    with op.batch_alter_table("billing_checkouts") as table:
        table.alter_column("url", existing_type=sa.String(was), type_=sa.String(now),
                           existing_nullable=False)  # fmt: skip


def upgrade() -> None:
    _page_address(500, 2000)
    op.add_column("identities", _moment("email_confirmed_at", nullable=True))
    op.add_column("portal_accounts", _moment("email_confirmed_at", nullable=True))
    op.create_table(
        "account_mails",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("address", sa.String(length=220), nullable=False),
        sa.Column("locale", sa.String(length=10), nullable=False),
        sa.Column("reference", sa.String(length=60), nullable=False),
        sa.Column("link_encrypted", sa.String(length=600), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("problem", sa.String(length=40), nullable=True),
        _moment("created_at"),
        _moment("due_at"),
        _moment("expires_at"),
        _moment("sent_at", nullable=True),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_account_mails_due", "account_mails", ["institution_id", "status", "due_at"])
    op.create_index(op.f("ix_account_mails_reference"), "account_mails", ["reference"])
    op.create_table(
        "calendar_feeds",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        _moment("created_at"),
        _moment("last_read_at", nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_sha256"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(op.f("ix_calendar_feeds_institution_id"), "calendar_feeds", ["institution_id"])
    op.create_table(
        "identity_logins",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("identity_id", sa.Integer(), nullable=False),
        sa.Column("issuer", sa.String(length=300), nullable=False),
        sa.Column("login_sha256", sa.String(length=64), nullable=False),
        _moment("created_at"),
        _moment("last_used_at", nullable=True),
        sa.ForeignKeyConstraint(["identity_id"], ["identities.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("login_sha256"),
    )
    op.create_index(op.f("ix_identity_logins_identity_id"), "identity_logins", ["identity_id"])
    op.create_table(
        "identity_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("identity_id", sa.Integer(), nullable=False),
        sa.Column("purpose", sa.String(length=20), nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        _moment("created_at"),
        _moment("expires_at"),
        _moment("used_at", nullable=True),
        sa.ForeignKeyConstraint(["identity_id"], ["identities.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_sha256"),
    )
    op.create_index(op.f("ix_identity_tokens_identity_id"), "identity_tokens", ["identity_id"])
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    for table in reversed(RULES):
        op.drop_table(table)
    op.drop_column("portal_accounts", "email_confirmed_at")
    op.drop_column("identities", "email_confirmed_at")
    # O endereço só serve enquanto a página está aberta, e o da Stripe não cabe na coluna antiga.
    op.execute("UPDATE billing_checkouts SET url = '' WHERE length(url) > 500")
    _page_address(2000, 500)
