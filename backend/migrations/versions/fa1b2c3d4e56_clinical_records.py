"""Professional record templates, signed records, addenda and optional patient weight.

Revision ID: fa1b2c3d4e56
Revises: e90f1a2b3c45

Contas que já atendem recebem as capacidades de prontuário que o modelo da profissão passou a ter.
A volta recusa enquanto houver registro escrito ou paciente sem peso, para não apagar nada calada.
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "fa1b2c3d4e56"
down_revision: str | None = "e90f1a2b3c45"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "institution_isolation"
CURRENT = "(SELECT NULLIF(current_setting('prescripta.institution_id', true), ''))"
BY_INSTITUTION = ("record_templates", "clinical_records")
BY_PARENT = {
    "record_template_versions": ("template_id", "record_templates"),
    "clinical_record_addenda": ("record_id", "clinical_records"),
    "clinical_record_attachments": ("record_id", "clinical_records"),
}
# Capacidade nova: o que a conta já precisa ter para recebê-la.
GRANTS = {
    "record.read": {"patient.read"},
    "record.write": {"patient.read"},
    "record.restricted": {"psychology.context.write"},
    "record_template.manage": {"organization.manage"},
}
PROFESSIONS = {
    "record.read": {"medicine", "nursing", "pharmacy", "psychology"},
    "record.write": {"medicine", "nursing", "pharmacy", "psychology"},
    "record.restricted": {"psychology"},
    "record_template.manage": {"administration"},
}


def _rules() -> Iterator[tuple[str, str]]:
    for table in BY_INSTITUTION:
        yield table, f"institution_id = {CURRENT}"
    for table, (column, parent) in BY_PARENT.items():
        yield table, f"EXISTS (SELECT 1 FROM {parent} o WHERE o.id = {table}.{column})"


def protect() -> Iterator[str]:
    for table, rule in _rules():
        yield f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"
        yield f"CREATE POLICY {POLICY} ON {table} USING ({rule}) WITH CHECK ({rule})"


def _moment(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _users() -> sa.Table:
    return sa.table(
        "users",
        sa.column("id", sa.Integer),
        sa.column("profession", sa.String),
        sa.column("capabilities", sa.JSON),
    )


def _rewrite_capabilities(change) -> None:
    users, connection = _users(), op.get_bind()
    for row in connection.execute(sa.select(users)).all():
        before = list(row.capabilities or [])
        after = change(row.profession, before)
        if after != before:
            connection.execute(
                users.update().where(users.c.id == row.id).values(capabilities=after)
            )


def _grant(profession: str, held: list[str]) -> list[str]:
    new = [
        name
        for name, needs in GRANTS.items()
        if profession in PROFESSIONS[name] and needs <= set(held) and name not in held
    ]
    return [*held, *new]


def upgrade() -> None:
    with op.batch_alter_table("patients") as batch:
        batch.alter_column("weight_kg", existing_type=sa.Float(), nullable=True)
    op.create_table(
        "record_templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("profession", sa.String(40), nullable=True),
        sa.Column("record_class", sa.String(20), nullable=False),
        sa.Column("retention_years", sa.Integer(), nullable=True),
        sa.Column("retention_basis", sa.String(200), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        _moment("created_at"),
        sa.CheckConstraint(
            "record_class IN ('chart', 'restricted')", name="ck_record_template_class"
        ),
    )
    op.create_index(
        "uq_record_template_title",
        "record_templates",
        ["institution_id", sa.text("lower(title)")],
        unique=True,
    )
    op.create_table(
        "record_template_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "template_id", sa.Integer(), sa.ForeignKey("record_templates.id"), nullable=False
        ),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("form", sa.JSON(), nullable=False),
        sa.Column("form_sha256", sa.String(64), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        _moment("created_at"),
        _moment("published_at", nullable=True),
        sa.UniqueConstraint("template_id", "number"),
        sa.CheckConstraint("status IN ('draft', 'published')", name="ck_record_template_version"),
    )
    op.create_index(
        "uq_record_template_draft",
        "record_template_versions",
        ["template_id"],
        unique=True,
        postgresql_where=sa.text("status = 'draft'"),
        sqlite_where=sa.text("status = 'draft'"),
    )
    op.create_table(
        "clinical_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.String(100), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id"), nullable=False),
        sa.Column(
            "encounter_id", sa.Integer(), sa.ForeignKey("clinic_encounters.id"), nullable=True
        ),
        sa.Column(
            "template_id", sa.Integer(), sa.ForeignKey("record_templates.id"), nullable=False
        ),
        sa.Column(
            "template_version_id",
            sa.Integer(),
            sa.ForeignKey("record_template_versions.id"),
            nullable=False,
        ),
        sa.Column("record_class", sa.String(20), nullable=False),
        sa.Column("author_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("custodian_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("author_name", sa.String(160), nullable=False),
        sa.Column("author_profession", sa.String(40), nullable=False),
        sa.Column("author_credential", sa.String(160), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("absences", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        _moment("created_at"),
        _moment("updated_at"),
        _moment("signed_at", nullable=True),
        sa.Column("content_sha256", sa.String(64), nullable=True),
        sa.CheckConstraint(
            "record_class IN ('chart', 'restricted')", name="ck_clinical_record_class"
        ),
        sa.CheckConstraint(
            "(status = 'signed') = (signed_at IS NOT NULL AND content_sha256 IS NOT NULL)",
            name="ck_clinical_record_signature",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'signed', 'discarded')", name="ck_clinical_record_status"
        ),
    )
    op.create_index(
        "ix_clinical_records_patient", "clinical_records", ["institution_id", "patient_id"]
    )
    for column in ("encounter_id", "custodian_user_id"):
        op.create_index(f"ix_clinical_records_{column}", "clinical_records", [column])
    op.create_index(
        "uq_clinical_record_open_draft",
        "clinical_records",
        ["encounter_id", "template_id", "author_user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'draft' AND encounter_id IS NOT NULL"),
        sqlite_where=sa.text("status = 'draft' AND encounter_id IS NOT NULL"),
    )
    op.create_table(
        "clinical_record_addenda",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("record_id", sa.Integer(), sa.ForeignKey("clinical_records.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("field_key", sa.String(60), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("reason", sa.String(300), nullable=True),
        sa.Column("author_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("author_name", sa.String(160), nullable=False),
        _moment("created_at"),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.CheckConstraint(
            "kind IN ('addendum', 'correction')", name="ck_clinical_record_addendum"
        ),
    )
    op.create_index(
        "ix_clinical_record_addenda_record_id", "clinical_record_addenda", ["record_id"]
    )
    op.create_table(
        "clinical_record_attachments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("record_id", sa.Integer(), sa.ForeignKey("clinical_records.id"), nullable=False),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("patient_clinical_documents.id"),
            nullable=False,
        ),
        sa.UniqueConstraint("record_id", "document_id"),
    )
    _rewrite_capabilities(_grant)
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    connection = op.get_bind()
    written = connection.scalar(sa.text("SELECT COUNT(*) FROM clinical_records"))
    weightless = connection.scalar(
        sa.text("SELECT COUNT(*) FROM patients WHERE weight_kg IS NULL")
    )
    if written or weightless:
        raise RuntimeError(
            f"Há {written} registros de prontuário e {weightless} pacientes sem peso. "
            "A versão anterior não os representa. Restaure o backup feito antes de atualizar."
        )
    _rewrite_capabilities(lambda _profession, held: [item for item in held if item not in GRANTS])
    for table in (
        "clinical_record_attachments",
        "clinical_record_addenda",
        "clinical_records",
        "record_template_versions",
        "record_templates",
    ):
        op.drop_table(table)
    with op.batch_alter_table("patients") as batch:
        batch.alter_column("weight_kg", existing_type=sa.Float(), nullable=False)
