"""Row-level security by institution on the tables that describe a person.

Revision ID: c78d9e0f1a23
Revises: b67c8d9e0f12

Só vale no PostgreSQL e para um usuário que não seja dono das tabelas; quem já conecta como dono
continua funcionando como antes. A volta remove as políticas e não altera dados.
"""

from collections.abc import Iterator, Sequence

from alembic import op

revision: str = "c78d9e0f1a23"
down_revision: str | None = "b67c8d9e0f12"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "institution_isolation"
CURRENT = "(SELECT NULLIF(current_setting('prescripta.institution_id', true), ''))"
BY_INSTITUTION = (
    "patients",
    "patient_psychological_contexts",
    "patient_document_files",
    "patient_clinical_timeline_events",
    "clinical_import_batches",
    "pharmacy_interventions",
    "medication_reconciliations",
    "clinic_appointments",
    "clinic_encounters",
    "clinic_waitlist",
    "ai_interactions",
)
# Sem coluna própria: a linha segue o paciente, ou quem a criou.
BY_PATIENT = (
    "patient_identifiers",
    "patient_functional_profiles",
    "patient_clinical_documents",
    "patient_document_extractions",
    "patient_medication_history",
)
BY_AUTHOR = ("prescription_audits", "emergency_protocol_runs")


def _rules() -> Iterator[tuple[str, str]]:
    for table in BY_INSTITUTION:
        yield table, f"institution_id = {CURRENT}"
    for tables, owner, column in (
        (BY_PATIENT, "patients", "patient_id"),
        (BY_AUTHOR, "users", "user_id"),
    ):
        for table in tables:
            yield (
                table,
                f"EXISTS (SELECT 1 FROM {owner} o WHERE o.id = {table}.{column} "
                f"AND o.institution_id = {CURRENT})",
            )


def protect() -> Iterator[str]:
    for table, rule in _rules():
        yield f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"
        yield f"CREATE POLICY {POLICY} ON {table} USING ({rule}) WITH CHECK ({rule})"


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table, _rule in _rules():
            op.execute(f"DROP POLICY {POLICY} ON {table}")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
