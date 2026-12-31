"""Patient portal: accounts, invitations, links to patients and sessions.

Revision ID: bc3d4e5f6071
Revises: ab2c3d4e5f60

Recepção e administração passam a convidar; quem escreve registro passa a poder liberar conteúdo.
A volta recusa enquanto houver alguém com acesso, para não encerrar a conta de ninguém calada.
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "bc3d4e5f6071"
down_revision: str | None = "ab2c3d4e5f60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "institution_isolation"


def _declared(name: str) -> str:
    return f"(SELECT NULLIF(current_setting('prescripta.{name}', true), ''))"


CURRENT = f"institution_id = {_declared('institution_id')}"
# Antes de entrar, a pessoa prova a linha pelo hash do que apresentou: convite, conta ou sessão.
PROVEN = {
    "portal_invitations": "token_sha256",
    "portal_accounts": "login_sha256",
    "portal_sessions": "token_sha256",
}
TABLES = ("portal_settings", "portal_links", *PROVEN)
# Capacidade nova: o que a conta já precisa ter para recebê-la.
GRANTS = {
    "portal.manage": ({"schedule.manage"}, {"organization.manage"}),
    "portal.share": ({"record.write"},),
}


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


def _access() -> list[sa.Column]:
    """O acordo, igual no convite e no vínculo que nasce dele."""

    return [
        sa.Column("relation", sa.String(30), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("basis", sa.String(300), nullable=True),
        _moment("valid_until", nullable=True),
        _key("created_by_user_id", "users"),
        _moment("created_at"),
        _moment("revoked_at", nullable=True),
    ]


def _access_rules(name: str) -> list[sa.CheckConstraint]:
    return [
        sa.CheckConstraint(
            "relation IN ('self', 'legal_representative', 'authorized')",
            name=f"ck_{name}_relationship",
        ),
        sa.CheckConstraint(
            "relation = 'self' OR (valid_until IS NOT NULL AND basis IS NOT NULL)",
            name=f"ck_{name}_limits",
        ),
    ]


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
        "portal_settings",
        sa.Column(
            "institution_id", sa.String(100), sa.ForeignKey("institutions.id"), primary_key=True
        ),
        sa.Column("cancel_notice_hours", sa.Integer(), nullable=False),
        sa.Column("contact", sa.String(300), nullable=True),
    )
    op.create_table(
        "portal_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "institution_id", sa.String(100), sa.ForeignKey("institutions.id"), nullable=False
        ),
        sa.Column("login_sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("email", sa.String(220), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("hashed_password", sa.String(512), nullable=False),
        sa.Column("locale", sa.String(10), nullable=False),
        _moment("created_at"),
        _moment("blocked_at", nullable=True),
        sa.UniqueConstraint("institution_id", "email"),
    )
    op.create_table(
        "portal_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.String(100), nullable=False),
        _key("account_id", "portal_accounts"),
        _key("patient_id", "patients"),
        *_access(),
        _key("revoked_by_user_id", "users", nullable=True),
        *_access_rules("portal_link"),
    )
    op.create_index("ix_portal_links_institution_id", "portal_links", ["institution_id"])
    op.create_index("ix_portal_links_patient_id", "portal_links", ["patient_id"])
    for name, columns, rule in (
        ("uq_portal_link_open", ["account_id", "patient_id"], "revoked_at IS NULL"),
        ("uq_portal_link_self", ["patient_id"], "revoked_at IS NULL AND relation = 'self'"),
    ):
        op.create_index(
            name,
            "portal_links",
            columns,
            unique=True,
            postgresql_where=sa.text(rule),
            sqlite_where=sa.text(rule),
        )
    op.create_table(
        "portal_invitations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("token_sha256", sa.String(64), nullable=False, unique=True),
        _key("patient_id", "patients"),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("email", sa.String(220), nullable=False),
        *_access(),
        sa.Column("failures", sa.Integer(), nullable=False),
        _moment("expires_at"),
        _moment("accepted_at", nullable=True),
        *_access_rules("portal_invitation"),
    )
    op.create_index(
        "ix_portal_invitations_institution_id", "portal_invitations", ["institution_id"]
    )
    op.create_index("ix_portal_invitations_patient_id", "portal_invitations", ["patient_id"])
    op.create_table(
        "portal_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.String(100), nullable=False),
        _key("account_id", "portal_accounts"),
        sa.Column("token_sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("device", sa.String(80), nullable=False),
        _moment("created_at"),
        _moment("expires_at"),
        _moment("revoked_at", nullable=True),
    )
    op.create_index("ix_portal_sessions_institution_id", "portal_sessions", ["institution_id"])
    op.create_index("ix_portal_sessions_account_id", "portal_sessions", ["account_id"])
    with op.batch_alter_table("clinic_services") as batch:
        batch.add_column(
            sa.Column(
                "portal_bookable", sa.Boolean(), server_default=sa.false(), nullable=False
            )
        )
    _rewrite_capabilities(_grant)
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    linked = op.get_bind().scalar(
        sa.text("SELECT COUNT(*) FROM portal_links WHERE revoked_at IS NULL")
    )
    if linked:
        raise RuntimeError(
            f"Há {linked} acessos abertos no portal do paciente, que a versão anterior não tem. "
            "Encerre os acessos ou restaure o backup feito antes de atualizar."
        )
    _rewrite_capabilities(lambda held: [item for item in held if item not in GRANTS])
    with op.batch_alter_table("clinic_services") as batch:
        batch.drop_column("portal_bookable")
    for table in (
        "portal_sessions",
        "portal_invitations",
        "portal_links",
        "portal_accounts",
        "portal_settings",
    ):
        op.drop_table(table)
