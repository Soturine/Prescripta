"""Organizations, login identities, invitations and row security on every tenant table.

Revision ID: e90f1a2b3c45
Revises: d89e0f1a2b34

Cada usuário existente vira um vínculo com a identidade de mesmo número, então os códigos de
recuperação continuam válidos. A volta exige que ninguém tenha mais de um vínculo.
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e90f1a2b3c45"
down_revision: str | None = "d89e0f1a2b34"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "institution_isolation"


def _declared(name: str, cast: str = "") -> str:
    return f"(SELECT NULLIF(current_setting('prescripta.{name}', true), ''){cast})"


CURRENT = _declared("institution_id")
IDENTITY = _declared("identity_id", "::integer")
PLATFORM = f"{_declared('platform')} = 'on'"

# Coluna própria e obrigatória.
BY_INSTITUTION = (
    "agent_runs",
    "analysis_plans",
    "break_glass_accesses",
    "care_episode_assignments",
    "care_team_memberships",
    "clinic_availabilities",
    "clinic_blocks",
    "clinic_locations",
    "clinic_reminders",
    "clinic_resources",
    "clinic_services",
    "cohort_definition_versions",
    "cohort_definitions",
    "cohort_runs",
    "concept_set_versions",
    "concept_sets",
    "consent_records",
    "covariate_definitions",
    "data_quality_findings",
    "data_quality_runs",
    "evidence_acquisition_runs",
    "evidence_extractions",
    "evidence_links",
    "evidence_search_plans",
    "evidence_sources",
    "generated_reports",
    "institutional_clinical_protocol_versions",
    "institutional_clinical_protocols",
    "medication_formulation_reviews",
    "medication_safety_research_drafts",
    "omop_etl_runs",
    "outcome_definitions",
    "patient_access_grants",
    "research_analysis_runs",
    "research_comparison_runs",
    "research_packages",
    "research_query_previews",
    "research_studies",
    "study_protocol_versions",
    "terminology_concepts",
    "terminology_import_runs",
    "terminology_mappings",
    "terminology_releases",
    "terminology_sources",
)
# Sem coluna própria: a linha segue o registro de origem, que tem a sua política.
BY_PARENT = {
    "analysis_plan_outcomes": ("analysis_plan_id", "analysis_plans"),
    "analysis_run_outcomes": ("analysis_run_id", "research_analysis_runs"),
    "clinic_appointment_events": ("appointment_id", "clinic_appointments"),
    "clinical_reconciliation_decisions": ("batch_id", "clinical_import_batches"),
    "clinical_source_records": ("batch_id", "clinical_import_batches"),
    "cohort_criteria": ("cohort_version_id", "cohort_definition_versions"),
    "cohort_run_steps": ("cohort_run_id", "cohort_runs"),
    "concept_set_members": ("concept_set_version_id", "concept_set_versions"),
    "concept_set_terminology_refs": ("concept_set_version_id", "concept_set_versions"),
    "decision_overrides": ("prescription_audit_id", "prescription_audits"),
    "emergency_protocol_run_reports": ("run_id", "emergency_protocol_runs"),
    "emergency_protocol_run_steps": ("run_id", "emergency_protocol_runs"),
    "medication_reconciliation_items": ("reconciliation_id", "medication_reconciliations"),
    "pharmacy_intervention_events": ("intervention_id", "pharmacy_interventions"),
    "protocol_condition_scopes": (
        "protocol_version_id",
        "institutional_clinical_protocol_versions",
    ),
    "protocol_credential_requirements": (
        "protocol_version_id",
        "institutional_clinical_protocol_versions",
    ),
    "protocol_medication_scopes": (
        "protocol_version_id",
        "institutional_clinical_protocol_versions",
    ),
    "protocol_prescribing_scopes": (
        "protocol_version_id",
        "institutional_clinical_protocol_versions",
    ),
    "research_snapshots": ("cohort_run_id", "cohort_runs"),
}
BY_AUTHOR = ("cds_idempotency", "clinic_idempotency")


def _member(table: str, column: str) -> str:
    return (
        f"EXISTS (SELECT 1 FROM users o WHERE o.id = {table}.{column} "
        f"AND o.institution_id = {CURRENT})"
    )


def _rules() -> Iterator[tuple[str, str, str]]:
    """Tabela, o que pode ser lido ou alterado, e como a linha gravada precisa ficar."""

    for table in BY_INSTITUTION:
        yield table, f"institution_id = {CURRENT}", f"institution_id = {CURRENT}"
    for table, (column, parent) in BY_PARENT.items():
        # A subconsulta também passa pela política da tabela de origem.
        rule = f"EXISTS (SELECT 1 FROM {parent} o WHERE o.id = {table}.{column})"
        yield table, rule, rule
    for table in BY_AUTHOR:
        rule = _member(table, "user_id")
        yield table, rule, rule
    rule = (
        "EXISTS (SELECT 1 FROM patients o WHERE o.id = integration_audit_logs.patient_id) OR "
        + _member("integration_audit_logs", "user_id")
    )
    yield "integration_audit_logs", rule, rule
    # O convidado ainda não tem organização: prova o convite pelo hash do código que recebeu.
    for table, column in (
        ("clinic_booking_invites", "token_sha256"),
        ("institution_invitations", "token_sha256"),
    ):
        rule = f"institution_id = {CURRENT} OR {column} = {_declared('token_sha256')}"
        yield table, rule, rule
    # Evento sem organização conhecida guarda só um hash e um motivo.
    rule = f"institution_id = {CURRENT} OR institution_id IS NULL"
    yield "audit_events", rule, rule
    # Antes da identificação, a sessão só enxerga o próprio vínculo ou os da própria identidade.
    yield (
        "users",
        f"institution_id = {CURRENT} OR id = {_declared('user_id', '::integer')} "
        f"OR identity_id = {IDENTITY}",
        f"institution_id = {CURRENT}",
    )
    rule = (
        f"email = {_declared('login_email')} OR id = {IDENTITY} "
        "OR EXISTS (SELECT 1 FROM users o WHERE o.identity_id = identities.id)"
    )
    yield "identities", rule, rule
    rule = "EXISTS (SELECT 1 FROM users o WHERE o.identity_id = mfa_recovery_codes.identity_id)"
    yield "mfa_recovery_codes", rule, rule
    # Quem opera a plataforma vê o cadastro das organizações, não o conteúdo delas.
    yield (
        "institutions",
        f"id = {CURRENT} OR {PLATFORM} OR id IN "
        f"(SELECT o.institution_id FROM users o WHERE o.identity_id = {IDENTITY})",
        f"id = {CURRENT} OR {PLATFORM}",
    )


# Catálogo compartilhado: todas as organizações leem, só quem opera a instalação grava.
CATALOG_READ = f"institution_id IS NULL OR institution_id = {CURRENT}"
CATALOG_WRITE = f"institution_id = {CURRENT} OR (institution_id IS NULL AND {PLATFORM})"


def protect() -> Iterator[str]:
    for table, using, check in _rules():
        yield f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"
        yield f"CREATE POLICY {POLICY} ON {table} USING ({using}) WITH CHECK ({check})"
    yield "ALTER TABLE medications ENABLE ROW LEVEL SECURITY"
    yield f"CREATE POLICY {POLICY} ON medications FOR SELECT USING ({CATALOG_READ})"
    yield f"CREATE POLICY catalog_insert ON medications FOR INSERT WITH CHECK ({CATALOG_WRITE})"
    yield (
        f"CREATE POLICY catalog_update ON medications FOR UPDATE USING ({CATALOG_WRITE}) "
        f"WITH CHECK ({CATALOG_WRITE})"
    )
    yield f"CREATE POLICY catalog_delete ON medications FOR DELETE USING ({CATALOG_WRITE})"
    # Sem isto a visão lê com os direitos do dono e ignora as políticas.
    yield "ALTER VIEW research_aggregate_comparisons SET (security_invoker = true)"


def _unprotect() -> Iterator[str]:
    yield "ALTER VIEW research_aggregate_comparisons RESET (security_invoker)"
    for table, _using, _check in _rules():
        yield f"DROP POLICY {POLICY} ON {table}"
        yield f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"
    for policy in (POLICY, "catalog_insert", "catalog_update", "catalog_delete"):
        yield f"DROP POLICY {policy} ON medications"
    yield "ALTER TABLE medications DISABLE ROW LEVEL SECURITY"


def _moment(name: str, *, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _recovery_codes(owner: str, target: str) -> None:
    """Recria a tabela apontando para o outro dono; o número é o mesmo nos dois lados."""

    other = "user_id" if owner == "identity_id" else "identity_id"
    bind = op.get_bind()
    previous = sa.table(
        "mfa_recovery_codes",
        sa.column(other, sa.Integer()),
        sa.column("code_hash", sa.String()),
        sa.column("used_at", sa.DateTime(timezone=True)),
    )
    rows = [
        {owner: row[0], "code_hash": row[1], "used_at": row[2]}
        for row in bind.execute(sa.select(*previous.c))
    ]
    op.drop_table("mfa_recovery_codes")
    table = op.create_table(
        "mfa_recovery_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            owner, sa.Integer(), sa.ForeignKey(f"{target}.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("code_hash", sa.String(64), nullable=False),
        _moment("used_at"),
        sa.UniqueConstraint(owner, "code_hash"),
    )
    op.create_index(f"ix_mfa_recovery_codes_{owner}", "mfa_recovery_codes", [owner])
    if rows:
        op.bulk_insert(table, rows)


def upgrade() -> None:
    bind = op.get_bind()
    postgres = bind.dialect.name == "postgresql"
    op.create_table(
        "institutions",
        sa.Column("id", sa.String(100), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("status_reason", sa.String(300), nullable=True),
        sa.Column("status_before_deletion", sa.String(30), nullable=True),
        _moment("status_changed_at"),
        sa.Column("trial_ends_on", sa.Date(), nullable=True),
        _moment("purge_after"),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("locale", sa.String(10), nullable=False),
        sa.Column("plan", sa.String(40), nullable=False),
        sa.Column("module_overrides", sa.JSON(), nullable=False),
        sa.Column("limit_overrides", sa.JSON(), nullable=False),
        _moment("created_at", nullable=False),
    )
    op.create_index("ix_institutions_status", "institutions", ["status"])
    tables = sorted(
        table
        for table in sa.inspect(bind).get_table_names()
        if "institution_id" in {column["name"] for column in sa.inspect(bind).get_columns(table)}
    )
    known = " UNION ".join(
        f"SELECT institution_id FROM {table} WHERE institution_id IS NOT NULL" for table in tables
    )
    op.execute(
        "INSERT INTO institutions (id, name, kind, status, timezone, locale, plan, "
        "module_overrides, limit_overrides, created_at) "
        "SELECT institution_id, institution_id, 'multiprofessional', 'active', "
        "'America/Sao_Paulo', 'pt-BR', 'complete', '{}', '{}', CURRENT_TIMESTAMP "
        f"FROM ({known}) known"
    )

    op.create_table(
        "identities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(220), nullable=False, unique=True),
        sa.Column("hashed_password", sa.String(512), nullable=False),
        sa.Column(
            "password_set_by_other", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False),
        sa.Column("mfa_secret_encrypted", sa.String(512), nullable=True),
        sa.Column("mfa_last_counter", sa.BigInteger(), nullable=True),
        sa.Column("session_version", sa.Integer(), server_default="1", nullable=False),
        _moment("created_at", nullable=False),
    )
    op.execute(
        # Antes não havia troca de senha: toda conta usa a que a administração escolheu.
        "INSERT INTO identities (id, email, hashed_password, password_set_by_other, mfa_enabled, "
        "mfa_secret_encrypted, mfa_last_counter, created_at) SELECT id, email, hashed_password, "
        "true, mfa_enabled, mfa_secret_encrypted, mfa_last_counter, created_at FROM users"
    )
    if postgres:
        op.execute(
            "SELECT setval(pg_get_serial_sequence('identities', 'id'), "
            "(SELECT COALESCE(MAX(id), 0) + 1 FROM identities), false)"
        )
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("identity_id", sa.Integer(), nullable=True))
    op.execute("UPDATE users SET identity_id = id")
    op.drop_index("ix_users_email", table_name="users")
    with op.batch_alter_table("users") as batch:
        batch.alter_column("identity_id", existing_type=sa.Integer(), nullable=False)
        batch.create_foreign_key("users_identity_id_fkey", "identities", ["identity_id"], ["id"])
        batch.create_foreign_key(
            "users_institution_id_fkey", "institutions", ["institution_id"], ["id"]
        )
        batch.create_unique_constraint(
            "users_identity_id_institution_id_key", ["identity_id", "institution_id"]
        )
        for column in (
            "hashed_password",
            "mfa_enabled",
            "mfa_secret_encrypted",
            "mfa_last_counter",
        ):
            batch.drop_column(column)
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_institution_id", "users", ["institution_id"])
    _recovery_codes("identity_id", "identities")

    for table, origin in (
        ("audit_events", "SELECT o.institution_id FROM users o WHERE o.id = audit_events.user_id"),
        (
            "generated_reports",
            "SELECT o.institution_id FROM users o "
            "WHERE o.id = generated_reports.generated_by_user_id",
        ),
        # O consentimento é gravado antes de a pessoa existir no cadastro.
        (
            "consent_records",
            "SELECT MAX(o.institution_id) FROM clinical_import_batches o "
            "WHERE o.consent_id = consent_records.id",
        ),
    ):
        op.add_column(table, sa.Column("institution_id", sa.String(100), nullable=True))
        op.create_index(f"ix_{table}_institution_id", table, ["institution_id"])
        op.execute(f"UPDATE {table} SET institution_id = ({origin})")
    op.execute(
        "UPDATE consent_records SET institution_id = (SELECT o.institution_id FROM patients o "
        "WHERE o.id = consent_records.patient_id) WHERE institution_id IS NULL"
    )
    stated = (
        "details->>'institution_id'"
        if postgres
        else "json_extract(details, '$.institution_id')"
    )
    op.execute(
        f"UPDATE audit_events SET institution_id = {stated} "
        f"WHERE institution_id IS NULL AND {stated} IN (SELECT id FROM institutions)"
    )

    op.create_table(
        "institution_invitations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "institution_id", sa.String(100), sa.ForeignKey("institutions.id"), nullable=False
        ),
        sa.Column("token_sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("email", sa.String(220), nullable=False),
        sa.Column("role", sa.String(40), nullable=False),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("specialty_codes", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        _moment("created_at", nullable=False),
        _moment("expires_at", nullable=False),
        _moment("accepted_at"),
        sa.Column("accepted_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        _moment("revoked_at"),
    )
    op.create_index(
        "ix_institution_invitations_institution_id", "institution_invitations", ["institution_id"]
    )
    if postgres:
        for statement in protect():
            op.execute(statement)


def downgrade() -> None:
    bind = op.get_bind()
    shared = bind.scalar(
        sa.text("SELECT COUNT(*) - COUNT(DISTINCT identity_id) FROM users")
    )
    if shared:
        raise RuntimeError(
            "Há pessoas com vínculo em mais de uma organização, o que a versão anterior não tem."
        )
    if bind.dialect.name == "postgresql":
        for statement in _unprotect():
            op.execute(statement)
    op.drop_table("institution_invitations")
    # A versão anterior mostra a todas as instituições o evento sem autoria e sem dona declarada.
    owned = (
        "(details::jsonb || jsonb_build_object('institution_id', institution_id))::json"
        if bind.dialect.name == "postgresql"
        else "json_set(details, '$.institution_id', institution_id)"
    )
    op.execute(
        f"UPDATE audit_events SET details = {owned} "
        "WHERE user_id IS NULL AND institution_id IS NOT NULL"
    )
    for table in ("consent_records", "generated_reports", "audit_events"):
        op.drop_index(f"ix_{table}_institution_id", table_name=table)
        with op.batch_alter_table(table) as batch:
            batch.drop_column("institution_id")
    op.drop_index("ix_users_institution_id", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("hashed_password", sa.String(512), nullable=True))
        batch.add_column(sa.Column("mfa_enabled", sa.Boolean(), nullable=True))
        batch.add_column(sa.Column("mfa_secret_encrypted", sa.String(512), nullable=True))
        batch.add_column(sa.Column("mfa_last_counter", sa.BigInteger(), nullable=True))
    for column in ("hashed_password", "mfa_enabled", "mfa_secret_encrypted", "mfa_last_counter"):
        op.execute(
            f"UPDATE users SET {column} = "
            f"(SELECT i.{column} FROM identities i WHERE i.id = users.identity_id)"
        )
    # O sal dos códigos usa o número da identidade: sem igualdade eles deixariam de valer.
    op.execute(
        "DELETE FROM mfa_recovery_codes WHERE identity_id NOT IN "
        "(SELECT identity_id FROM users WHERE id = identity_id)"
    )
    _recovery_codes("user_id", "users")
    with op.batch_alter_table("users") as batch:
        batch.alter_column("hashed_password", existing_type=sa.String(512), nullable=False)
        batch.alter_column("mfa_enabled", existing_type=sa.Boolean(), nullable=False)
        batch.drop_constraint("users_identity_id_institution_id_key", type_="unique")
        batch.drop_constraint("users_institution_id_fkey", type_="foreignkey")
        batch.drop_constraint("users_identity_id_fkey", type_="foreignkey")
        batch.drop_column("identity_id")
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.drop_table("identities")
    op.drop_index("ix_institutions_status", table_name="institutions")
    op.drop_table("institutions")
