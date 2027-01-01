"""The whole schema, in one step.

Revision ID: 3a4b5c6d7e8f
Revises:

Keeps the identifier of the last v1.9.0 migration: a v1.9.0 database continues from here unchanged.
"""

from collections.abc import Iterator, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3a4b5c6d7e8f"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VIEW = "research_aggregate_comparisons"
# Só totais: nenhuma coluna que descreva uma pessoa.
CREATE_VIEW = (
    f"CREATE VIEW {VIEW} AS "
    "SELECT id, study_id, institution_id, dataset_snapshot_marker, status, "
    "exposed_n, comparator_n, "
    "exposed_events, comparator_events, content_hash, executed_at "
    "FROM research_comparison_runs"
)

POLICY = "institution_isolation"


def _declared(name: str, cast: str = "") -> str:
    return f"(SELECT NULLIF(current_setting('prescripta.{name}', true), ''){cast})"


OWNER = _declared("institution_id")
CURRENT = f"institution_id = {OWNER}"
IDENTITY = _declared("identity_id", "::integer")
PLATFORM = f"{_declared('platform')} = 'on'"
PROOF = _declared("token_sha256")

# Coluna própria e obrigatória.
BY_INSTITUTION = (
    "agent_runs",
    "ai_interactions",
    "analysis_plans",
    "billing_invoices",
    "break_glass_accesses",
    "care_episode_assignments",
    "care_team_memberships",
    "clinic_appointments",
    "clinic_availabilities",
    "clinic_blocks",
    "clinic_encounters",
    "clinic_locations",
    "clinic_reminders",
    "clinic_resources",
    "clinic_series",
    "clinic_services",
    "clinic_waitlist",
    "clinical_import_batches",
    "clinical_records",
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
    "finance_bills",
    "finance_charges",
    "finance_closings",
    "finance_entries",
    "finance_packages",
    "finance_payout_rules",
    "finance_prices",
    "finance_settings",
    "finance_statement_lines",
    "generated_reports",
    "institutional_clinical_protocol_versions",
    "institutional_clinical_protocols",
    "medication_formulation_reviews",
    "medication_reconciliations",
    "medication_safety_research_drafts",
    "message_receipts",
    "omop_etl_runs",
    "outcome_definitions",
    "patient_access_grants",
    "patient_clinical_timeline_events",
    "patient_document_files",
    "patient_psychological_contexts",
    "patients",
    "pharmacy_interventions",
    "portal_links",
    "portal_preferences",
    "portal_requests",
    "portal_settings",
    "portal_shares",
    "portal_term_decisions",
    "portal_terms",
    "portal_uploads",
    "record_templates",
    "research_analysis_runs",
    "research_comparison_runs",
    "research_packages",
    "research_query_previews",
    "research_studies",
    "stock_items",
    "stock_movements",
    "study_protocol_versions",
    "terminology_concepts",
    "terminology_import_runs",
    "terminology_mappings",
    "terminology_releases",
    "terminology_sources",
    "webhook_deliveries",
    "webhooks",
)
# Sem coluna própria: a linha segue o registro de origem, que tem a sua política.
BY_PARENT = {
    "analysis_plan_outcomes": ("analysis_plan_id", "analysis_plans"),
    "analysis_run_outcomes": ("analysis_run_id", "research_analysis_runs"),
    "clinic_appointment_events": ("appointment_id", "clinic_appointments"),
    "clinical_reconciliation_decisions": ("batch_id", "clinical_import_batches"),
    "clinical_record_addenda": ("record_id", "clinical_records"),
    "clinical_record_attachments": ("record_id", "clinical_records"),
    "clinical_source_records": ("batch_id", "clinical_import_batches"),
    "cohort_criteria": ("cohort_version_id", "cohort_definition_versions"),
    "cohort_run_steps": ("cohort_run_id", "cohort_runs"),
    "concept_set_members": ("concept_set_version_id", "concept_set_versions"),
    "concept_set_terminology_refs": ("concept_set_version_id", "concept_set_versions"),
    "decision_overrides": ("prescription_audit_id", "prescription_audits"),
    "emergency_protocol_run_reports": ("run_id", "emergency_protocol_runs"),
    "emergency_protocol_run_steps": ("run_id", "emergency_protocol_runs"),
    "finance_charge_lines": ("charge_id", "finance_charges"),
    "finance_package_uses": ("package_id", "finance_packages"),
    "finance_payout_items": ("bill_id", "finance_bills"),
    "finance_postings": ("entry_id", "finance_entries"),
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
    "record_template_versions": ("template_id", "record_templates"),
    "research_snapshots": ("cohort_run_id", "cohort_runs"),
    "stock_lots": ("item_id", "stock_items"),
}
# Sem coluna própria: a linha segue a organização do paciente ou de quem a criou.
BY_PATIENT = (
    "patient_clinical_documents",
    "patient_document_extractions",
    "patient_functional_profiles",
    "patient_identifiers",
    "patient_medication_history",
)
BY_AUTHOR = (
    "cds_idempotency",
    "clinic_idempotency",
    "emergency_protocol_runs",
    "prescription_audits",
)
# Quem chega sem sessão prova a linha pelo resumo do que apresentou: convite, conta, sessão, código
# de conexão ou referência do fornecedor. O segundo valor diz se a prova também autoriza gravar.
PROVEN = {
    "api_connections": ("token_sha256", False),
    "billing_checkouts": ("provider_ref_sha256", False),
    "billing_subscriptions": ("provider_ref_sha256", False),
    "clinic_booking_invites": ("token_sha256", True),
    "institution_invitations": ("token_sha256", True),
    "outbound_messages": ("provider_ref_sha256", False),
    "portal_accounts": ("login_sha256", False),
    "portal_invitations": ("token_sha256", False),
    "portal_password_resets": ("token_sha256", False),
    "portal_sessions": ("token_sha256", False),
}
# Catálogo compartilhado: todas as organizações leem, só quem opera a instalação grava.
CATALOG_READ = f"institution_id IS NULL OR {CURRENT}"
CATALOG_WRITE = f"{CURRENT} OR (institution_id IS NULL AND {PLATFORM})"


def _belongs(table: str, column: str, parent: str) -> str:
    return (
        f"EXISTS (SELECT 1 FROM {parent} o WHERE o.id = {table}.{column} "
        f"AND o.institution_id = {OWNER})"
    )


def _rules() -> Iterator[tuple[str, str, str]]:
    """Tabela, o que pode ser lido ou alterado, e como a linha gravada precisa ficar."""

    for table in BY_INSTITUTION:
        yield table, CURRENT, CURRENT
    for table, (column, parent) in BY_PARENT.items():
        # A subconsulta também passa pela política da tabela de origem.
        rule = f"EXISTS (SELECT 1 FROM {parent} o WHERE o.id = {table}.{column})"
        yield table, rule, rule
    for tables, column, parent in (
        (BY_PATIENT, "patient_id", "patients"),
        (BY_AUTHOR, "user_id", "users"),
    ):
        for table in tables:
            rule = _belongs(table, column, parent)
            yield table, rule, rule
    for table, (column, writes) in PROVEN.items():
        rule = f"{CURRENT} OR {column} = {PROOF}"
        yield table, rule, rule if writes else CURRENT
    rule = (
        "EXISTS (SELECT 1 FROM patients o WHERE o.id = integration_audit_logs.patient_id) OR "
        + _belongs("integration_audit_logs", "user_id", "users")
    )
    yield "integration_audit_logs", rule, rule
    # Evento sem organização conhecida guarda só um hash e um motivo.
    rule = f"{CURRENT} OR institution_id IS NULL"
    yield "audit_events", rule, rule
    # Antes da identificação, a sessão só enxerga o próprio vínculo ou os da própria identidade.
    yield (
        "users",
        f"{CURRENT} OR id = {_declared('user_id', '::integer')} OR identity_id = {IDENTITY}",
        CURRENT,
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
        f"id = {OWNER} OR {PLATFORM} OR id IN "
        f"(SELECT o.institution_id FROM users o WHERE o.identity_id = {IDENTITY})",
        f"id = {OWNER} OR {PLATFORM}",
    )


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
    yield f"ALTER VIEW {VIEW} SET (security_invoker = true)"


# Ordem de criação: quem aponta vem depois de quem é apontado.
TABLES = (
    "active_ingredients",
    "ai_provider_model_cache",
    "ai_provider_runtime_states",
    "billing_events",
    "billing_prices",
    "billing_simulated",
    "clinic_locations",
    "clinic_services",
    "clinical_vocabulary",
    "dcb_releases",
    "emergency_protocol_versions",
    "identities",
    "institutions",
    "login_throttles",
    "specialties",
    "stock_items",
    "billing_subscriptions",
    "clinic_resources",
    "dcb_entries",
    "drug_products",
    "finance_settings",
    "medications",
    "mfa_recovery_codes",
    "portal_accounts",
    "portal_settings",
    "stock_lots",
    "users",
    "ai_configuration_audit_logs",
    "ai_provider_credentials",
    "ai_provider_settings",
    "api_connections",
    "audit_events",
    "billing_checkouts",
    "billing_invoices",
    "cds_idempotency",
    "clinic_availabilities",
    "clinic_blocks",
    "clinic_series",
    "concept_sets",
    "evidence_sources",
    "finance_bills",
    "finance_closings",
    "finance_payout_rules",
    "finance_prices",
    "generated_reports",
    "institution_invitations",
    "institutional_clinical_protocols",
    "medication_counseling_summaries",
    "medication_knowledge_curation_queue",
    "medication_knowledge_sources",
    "patients",
    "portal_password_resets",
    "portal_preferences",
    "portal_sessions",
    "portal_terms",
    "record_templates",
    "research_studies",
    "revoked_access_tokens",
    "stock_movements",
    "terminology_sources",
    "agent_runs",
    "ai_interactions",
    "break_glass_accesses",
    "care_episode_assignments",
    "care_team_memberships",
    "clinic_appointments",
    "cohort_definitions",
    "concept_set_versions",
    "consent_records",
    "covariate_definitions",
    "emergency_protocol_runs",
    "evidence_extractions",
    "evidence_links",
    "evidence_search_plans",
    "finance_charges",
    "institutional_clinical_protocol_versions",
    "medication_reconciliations",
    "medication_safety_research_drafts",
    "outcome_definitions",
    "patient_access_grants",
    "patient_clinical_documents",
    "patient_clinical_timeline_events",
    "patient_functional_profiles",
    "patient_identifiers",
    "patient_psychological_contexts",
    "portal_invitations",
    "portal_links",
    "portal_requests",
    "portal_term_decisions",
    "prescription_audits",
    "record_template_versions",
    "research_query_previews",
    "study_protocol_versions",
    "terminology_releases",
    "webhooks",
    "clinic_appointment_events",
    "clinic_booking_invites",
    "clinic_encounters",
    "clinic_idempotency",
    "clinic_reminders",
    "clinic_waitlist",
    "clinical_import_batches",
    "cohort_definition_versions",
    "concept_set_members",
    "concept_set_terminology_refs",
    "decision_overrides",
    "emergency_protocol_run_reports",
    "emergency_protocol_run_steps",
    "evidence_acquisition_runs",
    "finance_charge_lines",
    "finance_entries",
    "finance_packages",
    "medication_reconciliation_items",
    "outbound_messages",
    "patient_document_extractions",
    "patient_document_files",
    "patient_medication_history",
    "pharmacy_interventions",
    "portal_uploads",
    "protocol_condition_scopes",
    "protocol_credential_requirements",
    "protocol_medication_scopes",
    "protocol_prescribing_scopes",
    "terminology_concepts",
    "terminology_import_runs",
    "webhook_deliveries",
    "clinical_records",
    "clinical_source_records",
    "cohort_criteria",
    "cohort_runs",
    "finance_package_uses",
    "finance_postings",
    "finance_statement_lines",
    "integration_audit_logs",
    "medication_formulation_reviews",
    "message_receipts",
    "pharmacy_intervention_events",
    "terminology_mappings",
    "clinical_reconciliation_decisions",
    "clinical_record_addenda",
    "clinical_record_attachments",
    "cohort_run_steps",
    "data_quality_runs",
    "finance_payout_items",
    "omop_etl_runs",
    "portal_shares",
    "research_snapshots",
    "analysis_plans",
    "data_quality_findings",
    "analysis_plan_outcomes",
    "research_analysis_runs",
    "research_comparison_runs",
    "analysis_run_outcomes",
    "research_packages",
)


def _one_appointment_at_a_time() -> Iterator[str]:
    """Ninguém em dois lugares ao mesmo tempo, mesmo com dois pedidos simultâneos."""

    # Tipos escalares em índice GiST exigem esta extensão, confiável desde o PostgreSQL 13.
    yield "CREATE EXTENSION IF NOT EXISTS btree_gist"
    for column in ("practitioner_id", "patient_id", "resource_id"):
        yield (
            f"ALTER TABLE clinic_appointments ADD CONSTRAINT ex_clinic_appointments_{column} "
            f"EXCLUDE USING gist ({column} WITH =, tstzrange(starts_at, occupied_until) WITH &&) "
            "WHERE (status NOT IN ('cancelled', 'no_show'))"
        )


def upgrade() -> None:
    op.create_table(
        "active_ingredients",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dcb_name", sa.String(length=160), nullable=False),
        sa.Column("normalized_name", sa.String(length=160), nullable=False),
        sa.Column("synonyms", sa.JSON(), nullable=False),
        sa.Column("therapeutic_classes", sa.JSON(), nullable=False),
        sa.Column("common_brands", sa.JSON(), nullable=False),
        sa.Column("jurisdiction", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("normalized_name"),
    )
    op.create_index(
        op.f("ix_active_ingredients_dcb_name"), "active_ingredients", ["dcb_name"], unique=False
    )
    op.create_index(op.f("ix_active_ingredients_id"), "active_ingredients", ["id"], unique=False)
    op.create_table(
        "ai_provider_model_cache",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model_id", sa.String(length=180), nullable=False),
        sa.Column("display_name", sa.String(length=220), nullable=False),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("context_window", sa.Integer(), nullable=True),
        sa.Column("supports_json", sa.Boolean(), nullable=False),
        sa.Column("supports_structured_output", sa.Boolean(), nullable=False),
        sa.Column("supports_tools", sa.Boolean(), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("refreshed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ai_provider_model_cache_id"), "ai_provider_model_cache", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_ai_provider_model_cache_model_id"),
        "ai_provider_model_cache",
        ["model_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_provider_model_cache_provider"),
        "ai_provider_model_cache",
        ["provider"],
        unique=False,
    )
    op.create_table(
        "ai_provider_runtime_states",
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("failure_count", sa.Integer(), nullable=False),
        sa.Column("degraded_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_hash", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("provider"),
    )
    op.create_table(
        "billing_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("event_id", sa.String(length=255), nullable=False),
        sa.Column("kind", sa.String(length=255), nullable=False),
        sa.Column("subscription_ref", sa.String(length=255), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("repeats", sa.Integer(), nullable=False),
        sa.Column("problem", sa.String(length=40), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "event_id"),
    )
    op.create_table(
        "billing_prices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("plan", sa.String(length=40), nullable=False),
        sa.Column("interval", sa.String(length=10), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("trial_days", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount > 0 AND trial_days >= 0", name="ck_billing_price_amount"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "billing_simulated",
        sa.Column("ref", sa.String(length=255), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("ref"),
    )
    op.create_table(
        "clinic_locations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "name"),
    )
    op.create_index(
        op.f("ix_clinic_locations_institution_id"),
        "clinic_locations",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "clinic_services",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("buffer_minutes", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("portal_bookable", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint("buffer_minutes BETWEEN 0 AND 120", name="ck_clinic_service_buffer"),
        sa.CheckConstraint("duration_minutes BETWEEN 5 AND 480", name="ck_clinic_service_duration"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "name"),
    )
    op.create_index(
        op.f("ix_clinic_services_institution_id"),
        "clinic_services",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "clinical_vocabulary",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("code", sa.String(length=120), nullable=False),
        sa.Column("label", sa.String(length=180), nullable=False),
        sa.Column("normalized_label", sa.String(length=180), nullable=False),
        sa.Column("severity_weight", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinical_vocabulary_category"), "clinical_vocabulary", ["category"], unique=False
    )
    op.create_index(
        op.f("ix_clinical_vocabulary_code"), "clinical_vocabulary", ["code"], unique=False
    )
    op.create_index(op.f("ix_clinical_vocabulary_id"), "clinical_vocabulary", ["id"], unique=False)
    op.create_table(
        "dcb_releases",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.String(length=120), nullable=False),
        sa.Column("reference", sa.String(length=500), nullable=False),
        sa.Column("artifact_name", sa.String(length=240), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("entry_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("staged_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sha256"),
    )
    op.create_index(
        "uq_dcb_releases_active",
        "dcb_releases",
        ["status"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "emergency_protocol_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("protocol_id", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("severity", sa.String(length=40), nullable=False),
        sa.Column("version", sa.String(length=80), nullable=False),
        sa.Column("jurisdiction", sa.String(length=20), nullable=False),
        sa.Column("source_name", sa.String(length=220), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("source_version", sa.String(length=160), nullable=True),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.Column("reviewed_by", sa.String(length=160), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deprecated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_emergency_protocol_versions_category"),
        "emergency_protocol_versions",
        ["category"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_versions_id"),
        "emergency_protocol_versions",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_versions_is_active"),
        "emergency_protocol_versions",
        ["is_active"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_versions_protocol_id"),
        "emergency_protocol_versions",
        ["protocol_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_versions_severity"),
        "emergency_protocol_versions",
        ["severity"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_versions_slug"),
        "emergency_protocol_versions",
        ["slug"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_versions_validation_status"),
        "emergency_protocol_versions",
        ["validation_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_versions_version"),
        "emergency_protocol_versions",
        ["version"],
        unique=False,
    )
    op.create_table(
        "identities",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=220), nullable=False),
        sa.Column("hashed_password", sa.String(length=512), nullable=False),
        sa.Column(
            "password_set_by_other", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False),
        sa.Column("mfa_secret_encrypted", sa.String(length=512), nullable=True),
        sa.Column("mfa_last_counter", sa.BigInteger(), nullable=True),
        sa.Column("session_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_table(
        "institutions",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("status_reason", sa.String(length=300), nullable=True),
        sa.Column("status_before_deletion", sa.String(length=30), nullable=True),
        sa.Column("status_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("trial_ends_on", sa.Date(), nullable=True),
        sa.Column("subscribed_until", sa.Date(), nullable=True),
        sa.Column("purge_after", sa.DateTime(timezone=True), nullable=True),
        sa.Column("country", sa.String(length=2), server_default="BR", nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("locale", sa.String(length=10), nullable=False),
        sa.Column("plan", sa.String(length=40), nullable=False),
        sa.Column("module_overrides", sa.JSON(), nullable=False),
        sa.Column("limit_overrides", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_institutions_status"), "institutions", ["status"], unique=False)
    op.create_table(
        "login_throttles",
        sa.Column("identifier_hash", sa.String(length=64), nullable=False),
        sa.Column("failure_count", sa.Integer(), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("identifier_hash"),
    )
    op.create_table(
        "specialties",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("demo_only", sa.Boolean(), nullable=False),
        sa.Column("requires_rqe_for_real_use", sa.Boolean(), nullable=False),
        sa.Column("credential_verification_status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_specialties_code"), "specialties", ["code"], unique=True)
    op.create_index(op.f("ix_specialties_id"), "specialties", ["id"], unique=False)
    op.create_table(
        "stock_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("sku", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("minimum", sa.Integer(), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.CheckConstraint("minimum >= 0", name="ck_stock_item_minimum"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "sku"),
    )
    op.create_table(
        "billing_subscriptions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("provider_ref", sa.String(length=255), nullable=False),
        sa.Column("provider_ref_sha256", sa.String(length=64), nullable=False),
        sa.Column("price_id", sa.Integer(), nullable=False),
        sa.Column("pending_price_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("cancelling", sa.Boolean(), nullable=False),
        sa.Column("late_since", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["pending_price_id"],
            ["billing_prices.id"],
        ),
        sa.ForeignKeyConstraint(
            ["price_id"],
            ["billing_prices.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_ref_sha256"),
    )
    op.create_index(
        op.f("ix_billing_subscriptions_institution_id"),
        "billing_subscriptions",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "clinic_resources",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("location_id", "name"),
    )
    op.create_index(
        op.f("ix_clinic_resources_institution_id"),
        "clinic_resources",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "dcb_entries",
        sa.Column("release_id", sa.String(length=36), nullable=False),
        sa.Column("number", sa.String(length=5), nullable=False),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column("normalized_name", sa.String(length=300), nullable=False),
        sa.Column("base_name", sa.String(length=300), nullable=False),
        sa.Column("cas", sa.String(length=20), nullable=True),
        sa.ForeignKeyConstraint(["release_id"], ["dcb_releases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("release_id", "number"),
    )
    op.create_index(op.f("ix_dcb_entries_base_name"), "dcb_entries", ["base_name"], unique=False)
    op.create_index(
        op.f("ix_dcb_entries_normalized_name"), "dcb_entries", ["normalized_name"], unique=False
    )
    op.create_table(
        "drug_products",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("active_ingredient_id", sa.Integer(), nullable=False),
        sa.Column("commercial_name", sa.String(length=160), nullable=False),
        sa.Column("manufacturer", sa.String(length=160), nullable=True),
        sa.Column("concentration", sa.String(length=120), nullable=True),
        sa.Column("pharmaceutical_form", sa.String(length=120), nullable=True),
        sa.Column("allowed_routes", sa.JSON(), nullable=False),
        sa.Column("anvisa_registration_number", sa.String(length=80), nullable=True),
        sa.Column("bula_url", sa.String(length=500), nullable=True),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["active_ingredient_id"],
            ["active_ingredients.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_drug_products_active_ingredient_id"),
        "drug_products",
        ["active_ingredient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_drug_products_commercial_name"), "drug_products", ["commercial_name"], unique=False
    )
    op.create_index(op.f("ix_drug_products_id"), "drug_products", ["id"], unique=False)
    op.create_table(
        "finance_settings",
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("last_number", sa.Integer(), nullable=False),
        sa.Column("closed_through", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
        ),
        sa.PrimaryKeyConstraint("institution_id"),
    )
    op.create_table(
        "medications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("active_ingredient_id", sa.Integer(), nullable=True),
        sa.Column("brand_name", sa.String(length=160), nullable=False),
        sa.Column("active_ingredient", sa.String(length=160), nullable=False),
        sa.Column("commercial_aliases", sa.JSON(), nullable=False),
        sa.Column("therapeutic_class", sa.String(length=160), nullable=False),
        sa.Column("therapeutic_classes", sa.JSON(), nullable=False),
        sa.Column("source_jurisdiction", sa.String(length=20), nullable=False),
        sa.Column("evidence_source_type", sa.String(length=80), nullable=False),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.Column("concentration", sa.String(length=120), nullable=True),
        sa.Column("pharmaceutical_form", sa.String(length=120), nullable=True),
        sa.Column("evidence_source_url", sa.String(length=500), nullable=True),
        sa.Column("max_daily_dose_mg", sa.Numeric(precision=24, scale=12), nullable=False),
        sa.Column("dose_dimension", sa.String(length=40), nullable=False),
        sa.Column("max_daily_dose_unit", sa.String(length=40), nullable=False),
        sa.Column("dose_mg_per_kg", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("dose_by_weight_enabled", sa.Boolean(), nullable=False),
        sa.Column("usual_dose_low", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("usual_dose_high", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("usual_dose_unit", sa.String(length=40), nullable=False),
        sa.Column("usual_range_scope", sa.String(length=40), nullable=False),
        sa.Column("max_single_dose", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("max_single_dose_unit", sa.String(length=40), nullable=False),
        sa.Column("max_per_procedure", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("max_per_procedure_unit", sa.String(length=40), nullable=True),
        sa.Column("max_rate", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("rate_unit", sa.String(length=40), nullable=True),
        sa.Column("dose_calculation_basis", sa.String(length=40), nullable=False),
        sa.Column("dose_unit", sa.String(length=40), nullable=False),
        sa.Column("dose_rule_validation_status", sa.String(length=40), nullable=False),
        sa.Column("dose_rule_version", sa.String(length=80), nullable=False),
        sa.Column("dose_rounding_policy", sa.String(length=80), nullable=False),
        sa.Column("dose_calculation_precision", sa.String(length=20), nullable=False),
        sa.Column("dose_source_refs", sa.JSON(), nullable=False),
        sa.Column("controlled_substance", sa.Boolean(), nullable=False),
        sa.Column("controlled_substance_list", sa.String(length=80), nullable=True),
        sa.Column("prescription_form_type", sa.String(length=100), nullable=True),
        sa.Column("high_alert_category", sa.String(length=100), nullable=True),
        sa.Column("recommended_specialty_codes", sa.JSON(), nullable=False),
        sa.Column("required_specialty_codes", sa.JSON(), nullable=False),
        sa.Column("requires_second_review", sa.Boolean(), nullable=False),
        sa.Column("requires_institutional_protocol", sa.Boolean(), nullable=False),
        sa.Column("policy_type", sa.String(length=60), nullable=False),
        sa.Column("policy_strength", sa.String(length=40), nullable=False),
        sa.Column("policy_validation_status", sa.String(length=40), nullable=False),
        sa.Column("policy_source_refs", sa.JSON(), nullable=False),
        sa.Column("policy_version", sa.String(length=40), nullable=False),
        sa.Column("source_version", sa.String(length=80), nullable=True),
        sa.Column("institution_id", sa.String(length=100), nullable=True),
        sa.Column("policy_effective_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("policy_effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("override_allowed", sa.Boolean(), nullable=False),
        sa.Column("override_reason_required", sa.Boolean(), nullable=False),
        sa.Column("second_reviewer_role", sa.String(length=40), nullable=True),
        sa.Column("psychotropic_class", sa.String(length=100), nullable=True),
        sa.Column("psychotropic_profile", sa.JSON(), nullable=False),
        sa.Column("max_duration_days", sa.Integer(), nullable=True),
        sa.Column("max_cumulative_dose_mg", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("max_cumulative_dose_unit", sa.String(length=40), nullable=False),
        sa.Column("continuous_use", sa.Boolean(), nullable=False),
        sa.Column("monitoring_required", sa.Boolean(), nullable=False),
        sa.Column("monitoring_notes", sa.Text(), nullable=True),
        sa.Column("condition_specific_limits", sa.JSON(), nullable=False),
        sa.Column("allowed_routes", sa.JSON(), nullable=False),
        sa.Column("contraindications", sa.JSON(), nullable=False),
        sa.Column("renal_caution", sa.Boolean(), nullable=False),
        sa.Column("hepatic_caution", sa.Boolean(), nullable=False),
        sa.Column("cardiac_caution", sa.Boolean(), nullable=False),
        sa.Column("gastrointestinal_caution", sa.Boolean(), nullable=False),
        sa.Column("elderly_caution", sa.Boolean(), nullable=False),
        sa.Column("mechanism_of_action", sa.Text(), nullable=True),
        sa.Column("absorption_notes", sa.Text(), nullable=True),
        sa.Column("distribution_notes", sa.Text(), nullable=True),
        sa.Column("metabolism_organs", sa.JSON(), nullable=False),
        sa.Column("elimination_organs", sa.JSON(), nullable=False),
        sa.Column("renal_elimination_level", sa.String(length=40), nullable=False),
        sa.Column("hepatic_metabolism_level", sa.String(length=40), nullable=False),
        sa.Column("cyp_interactions", sa.JSON(), nullable=False),
        sa.Column("pharmacodynamic_notes", sa.Text(), nullable=True),
        sa.Column("pharmacokinetic_notes", sa.Text(), nullable=True),
        sa.Column("clinical_interpretation", sa.Text(), nullable=True),
        sa.Column("neuropsychiatric_cautions", sa.JSON(), nullable=False),
        sa.Column("reproductive_cautions", sa.JSON(), nullable=False),
        sa.Column("organs_involved", sa.JSON(), nullable=False),
        sa.Column("relevant_adverse_effects", sa.JSON(), nullable=False),
        sa.Column("structured_contraindications", sa.JSON(), nullable=False),
        sa.Column("therapeutic_action", sa.String(length=180), nullable=True),
        sa.Column("alternative_group", sa.String(length=120), nullable=True),
        sa.Column("related_medications", sa.JSON(), nullable=False),
        sa.Column("knowledge_source", sa.String(length=220), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["active_ingredient_id"],
            ["active_ingredients.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_medications_active_ingredient"), "medications", ["active_ingredient"], unique=False
    )
    op.create_index(
        op.f("ix_medications_active_ingredient_id"),
        "medications",
        ["active_ingredient_id"],
        unique=False,
    )
    op.create_index(op.f("ix_medications_brand_name"), "medications", ["brand_name"], unique=False)
    op.create_index(op.f("ix_medications_id"), "medications", ["id"], unique=False)
    op.create_table(
        "mfa_recovery_codes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("identity_id", sa.Integer(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["identity_id"], ["identities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("identity_id", "code_hash"),
    )
    op.create_index(
        op.f("ix_mfa_recovery_codes_identity_id"),
        "mfa_recovery_codes",
        ["identity_id"],
        unique=False,
    )
    op.create_table(
        "portal_accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("login_sha256", sa.String(length=64), nullable=False),
        sa.Column("email", sa.String(length=220), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("hashed_password", sa.String(length=512), nullable=False),
        sa.Column("locale", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("blocked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("password_reset_by_clinic_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "email"),
        sa.UniqueConstraint("login_sha256"),
    )
    op.create_table(
        "portal_settings",
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("cancel_notice_hours", sa.Integer(), nullable=False),
        sa.Column("contact", sa.String(length=300), nullable=True),
        sa.Column("sender_name", sa.String(length=60), nullable=True),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
        ),
        sa.PrimaryKeyConstraint("institution_id"),
    )
    op.create_table(
        "stock_lots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=60), nullable=False),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity >= 0", name="ck_stock_lot_quantity"),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["stock_items.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("item_id", "code"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("identity_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=220), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False),
        sa.Column("profession", sa.String(length=40), nullable=False),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("capability_policy_version", sa.String(length=40), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("session_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("specialty_code", sa.String(length=80), nullable=True),
        sa.Column("specialty_codes", sa.JSON(), nullable=False),
        sa.Column("credential_type", sa.String(length=40), nullable=True),
        sa.Column("credential_code_demo", sa.String(length=80), nullable=True),
        sa.Column("credential_region", sa.String(length=20), nullable=True),
        sa.Column("credential_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("institutional_policy", sa.JSON(), nullable=False),
        sa.Column("sensitive_data_segments", sa.JSON(), nullable=False),
        sa.Column("crm_demo", sa.String(length=40), nullable=True),
        sa.Column("crm_uf", sa.String(length=2), nullable=True),
        sa.Column("rqe_demo", sa.String(length=40), nullable=True),
        sa.Column("credential_verification_status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["identity_id"],
            ["identities.id"],
        ),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("identity_id", "institution_id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=False)
    op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)
    op.create_index(op.f("ix_users_institution_id"), "users", ["institution_id"], unique=False)
    op.create_index(op.f("ix_users_profession"), "users", ["profession"], unique=False)
    op.create_index(op.f("ix_users_role"), "users", ["role"], unique=False)
    op.create_index(op.f("ix_users_specialty_code"), "users", ["specialty_code"], unique=False)
    op.create_table(
        "ai_configuration_audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=160), nullable=True),
        sa.Column("external_calls_enabled", sa.Boolean(), nullable=False),
        sa.Column("result", sa.String(length=40), nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ai_configuration_audit_logs_action"),
        "ai_configuration_audit_logs",
        ["action"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_configuration_audit_logs_id"),
        "ai_configuration_audit_logs",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_configuration_audit_logs_provider"),
        "ai_configuration_audit_logs",
        ["provider"],
        unique=False,
    )
    op.create_table(
        "ai_provider_credentials",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("encrypted_api_key", sa.Text(), nullable=True),
        sa.Column("masked_api_key", sa.String(length=80), nullable=True),
        sa.Column("base_url", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_persistent", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ai_provider_credentials_id"), "ai_provider_credentials", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_ai_provider_credentials_provider"),
        "ai_provider_credentials",
        ["provider"],
        unique=True,
    )
    op.create_table(
        "ai_provider_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("selected_model", sa.String(length=160), nullable=True),
        sa.Column("enable_external_calls", sa.Boolean(), nullable=False),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False),
        sa.Column("temperature", sa.Float(), nullable=False),
        sa.Column("max_output_tokens", sa.Integer(), nullable=False),
        sa.Column("use_json_mode", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ai_provider_settings_id"), "ai_provider_settings", ["id"], unique=False
    )
    op.create_table(
        "api_connections",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("purpose", sa.String(length=300), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by_user_id", sa.Integer(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_sha256"),
    )
    op.create_index(
        op.f("ix_api_connections_institution_id"),
        "api_connections",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_api_connections_user_id"), "api_connections", ["user_id"], unique=False
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("user_name", sa.String(length=160), nullable=True),
        sa.Column("user_email", sa.String(length=220), nullable=True),
        sa.Column("user_role", sa.String(length=40), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=False),
        sa.Column("resource_id", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("risk_level", sa.String(length=40), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audit_events_action"), "audit_events", ["action"], unique=False)
    op.create_index(
        op.f("ix_audit_events_created_at"), "audit_events", ["created_at"], unique=False
    )
    op.create_index(op.f("ix_audit_events_id"), "audit_events", ["id"], unique=False)
    op.create_index(
        op.f("ix_audit_events_institution_id"), "audit_events", ["institution_id"], unique=False
    )
    op.create_index(
        op.f("ix_audit_events_resource_type"), "audit_events", ["resource_type"], unique=False
    )
    op.create_index(
        op.f("ix_audit_events_risk_level"), "audit_events", ["risk_level"], unique=False
    )
    op.create_index(op.f("ix_audit_events_status"), "audit_events", ["status"], unique=False)
    op.create_table(
        "billing_checkouts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("price_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("provider_ref", sa.String(length=255), nullable=False),
        sa.Column("provider_ref_sha256", sa.String(length=64), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["price_id"],
            ["billing_prices.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "idempotency_key"),
        sa.UniqueConstraint("provider_ref_sha256"),
    )
    op.create_index(
        op.f("ix_billing_checkouts_institution_id"),
        "billing_checkouts",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "billing_invoices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("subscription_id", sa.Integer(), nullable=False),
        sa.Column("provider_ref", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["subscription_id"],
            ["billing_subscriptions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subscription_id", "provider_ref"),
    )
    op.create_index(
        op.f("ix_billing_invoices_institution_id"),
        "billing_invoices",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "cds_idempotency",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response_payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "idempotency_key"),
    )
    op.create_index(
        op.f("ix_cds_idempotency_user_id"), "cds_idempotency", ["user_id"], unique=False
    )
    op.create_table(
        "clinic_availabilities",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.CheckConstraint("end_time > start_time", name="ck_clinic_availability_order"),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_clinic_availability_weekday"),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinic_availabilities_institution_id"),
        "clinic_availabilities",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinic_availabilities_practitioner_id"),
        "clinic_availabilities",
        ["practitioner_id"],
        unique=False,
    )
    op.create_table(
        "clinic_blocks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=True),
        sa.Column("practitioner_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ends_at > starts_at", name="ck_clinic_block_order"),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinic_blocks_institution_id"), "clinic_blocks", ["institution_id"], unique=False
    )
    op.create_table(
        "clinic_series",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("every_weeks", sa.Integer(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("first_date", sa.Date(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinic_series_institution_id"), "clinic_series", ["institution_id"], unique=False
    )
    op.create_table(
        "concept_sets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("domain", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("owner_user_id", sa.Integer(), nullable=False),
        sa.Column("reviewer_user_id", sa.Integer(), nullable=True),
        sa.Column("current_version_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "name", "domain"),
    )
    op.create_index(op.f("ix_concept_sets_domain"), "concept_sets", ["domain"], unique=False)
    op.create_index(
        op.f("ix_concept_sets_institution_id"), "concept_sets", ["institution_id"], unique=False
    )
    op.create_index(op.f("ix_concept_sets_name"), "concept_sets", ["name"], unique=False)
    op.create_index(op.f("ix_concept_sets_status"), "concept_sets", ["status"], unique=False)
    op.create_table(
        "evidence_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("source_type", sa.String(length=60), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("identifier", sa.String(length=180), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=True),
        sa.Column("publisher", sa.String(length=220), nullable=True),
        sa.Column("jurisdiction", sa.String(length=40), nullable=True),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("access_date", sa.Date(), nullable=True),
        sa.Column("source_version", sa.String(length=120), nullable=True),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("reviewer_user_id", sa.Integer(), nullable=True),
        sa.Column("license_metadata", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "identifier"),
    )
    op.create_index(
        op.f("ix_evidence_sources_identifier"), "evidence_sources", ["identifier"], unique=False
    )
    op.create_index(
        op.f("ix_evidence_sources_institution_id"),
        "evidence_sources",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_sources_review_status"),
        "evidence_sources",
        ["review_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_sources_source_type"), "evidence_sources", ["source_type"], unique=False
    )
    op.create_table(
        "finance_bills",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("payee_name", sa.String(length=160), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=True),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("description", sa.String(length=160), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_finance_bills_institution_id"), "finance_bills", ["institution_id"], unique=False
    )
    op.create_table(
        "finance_closings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("through", sa.Date(), nullable=False),
        sa.Column("previous_through", sa.Date(), nullable=True),
        sa.Column("entries", sa.Integer(), nullable=False),
        sa.Column("ledger_sha256", sa.String(length=64), nullable=False),
        sa.Column("closed_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reopened_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reopen_reason", sa.String(length=200), nullable=True),
        sa.ForeignKeyConstraint(
            ["closed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reopened_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_finance_closings_institution_id"),
        "finance_closings",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "finance_payout_rules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=True),
        sa.Column("percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("percent >= 0 AND percent <= 100", name="ck_finance_payout_percent"),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["clinic_services.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_finance_payout_rules_institution_id"),
        "finance_payout_rules",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "finance_prices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount >= 0", name="ck_finance_price_amount"),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["clinic_services.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("service_id", "valid_from"),
    )
    op.create_index(
        op.f("ix_finance_prices_institution_id"), "finance_prices", ["institution_id"], unique=False
    )
    op.create_table(
        "generated_reports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=True),
        sa.Column("report_type", sa.String(length=80), nullable=False),
        sa.Column("target_type", sa.String(length=80), nullable=False),
        sa.Column("target_id", sa.String(length=80), nullable=False),
        sa.Column("generated_by_user_id", sa.Integer(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("template_version", sa.String(length=80), nullable=False),
        sa.Column("prescripta_version", sa.String(length=40), nullable=False),
        sa.Column("evidence_bundle_hash", sa.String(length=128), nullable=False),
        sa.Column("ai_provider", sa.String(length=80), nullable=True),
        sa.Column("ai_model", sa.String(length=160), nullable=True),
        sa.Column("ai_prompt_version", sa.String(length=120), nullable=True),
        sa.Column("ai_used", sa.Boolean(), nullable=False),
        sa.Column("fallback_used", sa.Boolean(), nullable=False),
        sa.Column("anonymized", sa.Boolean(), nullable=False),
        sa.Column("file_hash", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["generated_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_generated_reports_evidence_bundle_hash"),
        "generated_reports",
        ["evidence_bundle_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_generated_reports_generated_by_user_id"),
        "generated_reports",
        ["generated_by_user_id"],
        unique=False,
    )
    op.create_index(op.f("ix_generated_reports_id"), "generated_reports", ["id"], unique=False)
    op.create_index(
        op.f("ix_generated_reports_institution_id"),
        "generated_reports",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_generated_reports_report_type"), "generated_reports", ["report_type"], unique=False
    )
    op.create_index(
        op.f("ix_generated_reports_target_id"), "generated_reports", ["target_id"], unique=False
    )
    op.create_index(
        op.f("ix_generated_reports_target_type"), "generated_reports", ["target_type"], unique=False
    )
    op.create_table(
        "institution_invitations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=220), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("specialty_codes", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.Integer(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["accepted_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_sha256"),
    )
    op.create_index(
        op.f("ix_institution_invitations_institution_id"),
        "institution_invitations",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "institutional_clinical_protocols",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("program", sa.String(length=160), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "code"),
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocols_code"),
        "institutional_clinical_protocols",
        ["code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocols_id"),
        "institutional_clinical_protocols",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocols_institution_id"),
        "institutional_clinical_protocols",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocols_program"),
        "institutional_clinical_protocols",
        ["program"],
        unique=False,
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocols_status"),
        "institutional_clinical_protocols",
        ["status"],
        unique=False,
    )
    op.create_table(
        "medication_counseling_summaries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("active_ingredient_id", sa.Integer(), nullable=True),
        sa.Column("medication_id", sa.Integer(), nullable=True),
        sa.Column("source_id", sa.String(length=160), nullable=False),
        sa.Column("jurisdiction", sa.String(length=20), nullable=False),
        sa.Column("source_name", sa.String(length=160), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("source_version", sa.String(length=120), nullable=True),
        sa.Column("source_hash", sa.String(length=64), nullable=True),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.Column("generated_by", sa.String(length=40), nullable=False),
        sa.Column("provider_name", sa.String(length=80), nullable=True),
        sa.Column("model_name", sa.String(length=160), nullable=True),
        sa.Column("confidence", sa.String(length=40), nullable=False),
        sa.Column("requires_review", sa.Boolean(), nullable=False),
        sa.Column("main_adverse_effects", sa.JSON(), nullable=False),
        sa.Column("patient_relevant_effects", sa.JSON(), nullable=False),
        sa.Column("activity_warnings", sa.JSON(), nullable=False),
        sa.Column("driving_warning", sa.Boolean(), nullable=False),
        sa.Column("machine_operation_warning", sa.Boolean(), nullable=False),
        sa.Column("work_at_height_warning", sa.Boolean(), nullable=False),
        sa.Column("fall_risk_warning", sa.Boolean(), nullable=False),
        sa.Column("sedation_attention_warning", sa.Boolean(), nullable=False),
        sa.Column("sleep_effects", sa.JSON(), nullable=False),
        sa.Column("appetite_weight_effects", sa.JSON(), nullable=False),
        sa.Column("mood_behavior_effects", sa.JSON(), nullable=False),
        sa.Column("libido_sexual_effects", sa.JSON(), nullable=False),
        sa.Column("neurologic_effects", sa.JSON(), nullable=False),
        sa.Column("tremor_warning", sa.Boolean(), nullable=False),
        sa.Column("headache_warning", sa.Boolean(), nullable=False),
        sa.Column("temperature_regulation_effects", sa.JSON(), nullable=False),
        sa.Column("blood_pressure_warning", sa.Boolean(), nullable=False),
        sa.Column("gastrointestinal_effects", sa.JSON(), nullable=False),
        sa.Column("renal_effects", sa.JSON(), nullable=False),
        sa.Column("hepatic_effects", sa.JSON(), nullable=False),
        sa.Column("reproductive_contraceptive_effects", sa.JSON(), nullable=False),
        sa.Column("red_flags", sa.JSON(), nullable=False),
        sa.Column("monitoring_required", sa.JSON(), nullable=False),
        sa.Column("patient_friendly_summary", sa.Text(), nullable=False),
        sa.Column("professional_summary", sa.Text(), nullable=False),
        sa.Column("extracted_evidence", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["active_ingredient_id"],
            ["active_ingredients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["medication_id"],
            ["medications.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_medication_counseling_summaries_active_ingredient_id"),
        "medication_counseling_summaries",
        ["active_ingredient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_counseling_summaries_id"),
        "medication_counseling_summaries",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_counseling_summaries_medication_id"),
        "medication_counseling_summaries",
        ["medication_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_counseling_summaries_source_id"),
        "medication_counseling_summaries",
        ["source_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_counseling_summaries_validation_status"),
        "medication_counseling_summaries",
        ["validation_status"],
        unique=False,
    )
    op.create_table(
        "medication_knowledge_curation_queue",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("query", sa.String(length=180), nullable=False),
        sa.Column("source_name", sa.String(length=180), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("source_text_excerpt", sa.Text(), nullable=False),
        sa.Column("extracted_payload", sa.JSON(), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("model", sa.String(length=160), nullable=True),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_medication_knowledge_curation_queue_id"),
        "medication_knowledge_curation_queue",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_knowledge_curation_queue_query"),
        "medication_knowledge_curation_queue",
        ["query"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_knowledge_curation_queue_review_status"),
        "medication_knowledge_curation_queue",
        ["review_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_knowledge_curation_queue_validation_status"),
        "medication_knowledge_curation_queue",
        ["validation_status"],
        unique=False,
    )
    op.create_table(
        "medication_knowledge_sources",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("active_ingredient_id", sa.Integer(), nullable=True),
        sa.Column("drug_product_id", sa.Integer(), nullable=True),
        sa.Column("source_name", sa.String(length=160), nullable=False),
        sa.Column("source_type", sa.String(length=80), nullable=False),
        sa.Column("jurisdiction", sa.String(length=20), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.String(length=120), nullable=True),
        sa.Column("evidence_sections", sa.JSON(), nullable=False),
        sa.Column("confidence_level", sa.String(length=40), nullable=False),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.Column("reviewer", sa.String(length=160), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["active_ingredient_id"],
            ["active_ingredients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["drug_product_id"],
            ["drug_products.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_medication_knowledge_sources_active_ingredient_id"),
        "medication_knowledge_sources",
        ["active_ingredient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_knowledge_sources_drug_product_id"),
        "medication_knowledge_sources",
        ["drug_product_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_knowledge_sources_id"),
        "medication_knowledge_sources",
        ["id"],
        unique=False,
    )
    op.create_table(
        "patients",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("birth_date", sa.Date(), nullable=True),
        sa.Column("age", sa.Integer(), nullable=True),
        sa.Column("weight_kg", sa.Float(), nullable=True),
        sa.Column("height_cm", sa.Float(), nullable=True),
        sa.Column("sex_for_dosing_calculation", sa.String(length=20), nullable=True),
        sa.Column("phone", sa.String(length=80), nullable=True),
        sa.Column("email", sa.String(length=220), nullable=True),
        sa.Column("mother_name", sa.String(length=160), nullable=True),
        sa.Column("allergies", sa.JSON(), nullable=False),
        sa.Column("comorbidities", sa.JSON(), nullable=False),
        sa.Column("current_medications", sa.JSON(), nullable=False),
        sa.Column("renal_condition", sa.String(length=120), nullable=True),
        sa.Column("hepatic_condition", sa.String(length=120), nullable=True),
        sa.Column("cardiac_condition", sa.String(length=120), nullable=True),
        sa.Column("gastrointestinal_history", sa.String(length=160), nullable=True),
        sa.Column("hypertension", sa.Boolean(), nullable=True),
        sa.Column("diabetes", sa.Boolean(), nullable=True),
        sa.Column("pregnancy_or_lactation", sa.Boolean(), nullable=True),
        sa.Column("mental_health_factors", sa.JSON(), nullable=False),
        sa.Column("reproductive_gynecologic_factors", sa.JSON(), nullable=False),
        sa.Column("adverse_reactions", sa.JSON(), nullable=False),
        sa.Column("clinical_notes", sa.Text(), nullable=True),
        sa.Column("confirmed_absent", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("clinical_profile_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("clinical_profile_completeness_score", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_patients_created_by_user_id"), "patients", ["created_by_user_id"], unique=False
    )
    op.create_index(op.f("ix_patients_id"), "patients", ["id"], unique=False)
    op.create_index(
        op.f("ix_patients_institution_id"), "patients", ["institution_id"], unique=False
    )
    op.create_index(op.f("ix_patients_name"), "patients", ["name"], unique=False)
    op.create_table(
        "portal_password_resets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["portal_accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_sha256"),
    )
    op.create_index(
        op.f("ix_portal_password_resets_account_id"),
        "portal_password_resets",
        ["account_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_portal_password_resets_institution_id"),
        "portal_password_resets",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "portal_preferences",
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("by_email", sa.Boolean(), nullable=False),
        sa.Column("by_sms", sa.Boolean(), nullable=False),
        sa.Column("by_whatsapp", sa.Boolean(), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("quiet_start", sa.Integer(), nullable=False),
        sa.Column("quiet_end", sa.Integer(), nullable=False),
        sa.Column("email_failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("phone_failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["portal_accounts.id"],
        ),
        sa.PrimaryKeyConstraint("account_id"),
    )
    op.create_index(
        op.f("ix_portal_preferences_institution_id"),
        "portal_preferences",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "portal_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column("device", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["portal_accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_sha256"),
    )
    op.create_index(
        op.f("ix_portal_sessions_account_id"), "portal_sessions", ["account_id"], unique=False
    )
    op.create_index(
        op.f("ix_portal_sessions_institution_id"),
        "portal_sessions",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "portal_terms",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("purpose", sa.String(length=300), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("published_by_user_id", sa.Integer(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["institution_id"],
            ["institutions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["published_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "key", "version"),
    )
    op.create_table(
        "record_templates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("profession", sa.String(length=40), nullable=True),
        sa.Column("record_class", sa.String(length=20), nullable=False),
        sa.Column("retention_years", sa.Integer(), nullable=True),
        sa.Column("retention_basis", sa.String(length=200), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "record_class IN ('chart', 'restricted')", name="ck_record_template_class"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_record_template_title",
        "record_templates",
        ["institution_id", sa.literal_column("lower(title)")],
        unique=True,
    )
    op.create_table(
        "research_studies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("research_question", sa.Text(), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("design", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("owner_user_id", sa.Integer(), nullable=False),
        sa.Column("current_protocol_version_id", sa.String(length=36), nullable=True),
        sa.Column("demo_only", sa.Boolean(), nullable=False),
        sa.Column("data_source_classification", sa.String(length=40), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "slug"),
    )
    op.create_index(
        op.f("ix_research_studies_design"), "research_studies", ["design"], unique=False
    )
    op.create_index(
        op.f("ix_research_studies_institution_id"),
        "research_studies",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_studies_owner_user_id"),
        "research_studies",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(op.f("ix_research_studies_slug"), "research_studies", ["slug"], unique=False)
    op.create_index(
        op.f("ix_research_studies_status"), "research_studies", ["status"], unique=False
    )
    op.create_table(
        "revoked_access_tokens",
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("jti"),
    )
    op.create_index(
        op.f("ix_revoked_access_tokens_expires_at"),
        "revoked_access_tokens",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_revoked_access_tokens_user_id"), "revoked_access_tokens", ["user_id"], unique=False
    )
    op.create_table(
        "stock_movements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("lot_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("reverses_id", sa.Integer(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=160), nullable=True),
        sa.Column("request_sha256", sa.String(length=64), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity <> 0", name="ck_stock_movement_quantity"),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["stock_items.id"],
        ),
        sa.ForeignKeyConstraint(
            ["lot_id"],
            ["stock_lots.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reverses_id"],
            ["stock_movements.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "idempotency_key", "lot_id"),
        sa.UniqueConstraint("reverses_id"),
    )
    op.create_index(
        op.f("ix_stock_movements_institution_id"),
        "stock_movements",
        ["institution_id"],
        unique=False,
    )
    op.create_index("ix_stock_movements_item", "stock_movements", ["item_id", "id"], unique=False)
    op.create_index(op.f("ix_stock_movements_lot_id"), "stock_movements", ["lot_id"], unique=False)
    op.create_table(
        "terminology_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("canonical_system", sa.String(length=120), nullable=False),
        sa.Column("public_name", sa.String(length=220), nullable=False),
        sa.Column("steward", sa.String(length=220), nullable=False),
        sa.Column("family", sa.String(length=80), nullable=False),
        sa.Column("source_reference", sa.String(length=500), nullable=False),
        sa.Column("jurisdiction", sa.String(length=80), nullable=True),
        sa.Column("locale", sa.String(length=40), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "canonical_system"),
    )
    op.create_index(
        op.f("ix_terminology_sources_canonical_system"),
        "terminology_sources",
        ["canonical_system"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_sources_family"), "terminology_sources", ["family"], unique=False
    )
    op.create_index(
        op.f("ix_terminology_sources_institution_id"),
        "terminology_sources",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("template", sa.String(length=80), nullable=False),
        sa.Column("template_version", sa.String(length=40), nullable=False),
        sa.Column("state", sa.String(length=40), nullable=False),
        sa.Column("goal_hash", sa.String(length=64), nullable=False),
        sa.Column("budgets", sa.JSON(), nullable=False),
        sa.Column("usage", sa.JSON(), nullable=False),
        sa.Column("allowed_tools", sa.JSON(), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("source_ids", sa.JSON(), nullable=False),
        sa.Column("proposal", sa.JSON(), nullable=False),
        sa.Column("human_checkpoint", sa.JSON(), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=True),
        sa.Column("model", sa.String(length=160), nullable=True),
        sa.Column("stop_reason", sa.String(length=120), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_agent_runs_institution_id"), "agent_runs", ["institution_id"], unique=False
    )
    op.create_index(op.f("ix_agent_runs_state"), "agent_runs", ["state"], unique=False)
    op.create_index(op.f("ix_agent_runs_study_id"), "agent_runs", ["study_id"], unique=False)
    op.create_index(op.f("ix_agent_runs_template"), "agent_runs", ["template"], unique=False)
    op.create_table(
        "ai_interactions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=60), nullable=False),
        sa.Column("model", sa.String(length=160), nullable=True),
        sa.Column("provider_model_identifier", sa.String(length=220), nullable=True),
        sa.Column("task_type", sa.String(length=80), nullable=False),
        sa.Column("prompt_template_version", sa.String(length=80), nullable=False),
        sa.Column("structured_schema_version", sa.String(length=80), nullable=False),
        sa.Column("source_ids", sa.JSON(), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=True),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("output_hash", sa.String(length=64), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("fallback_used", sa.Boolean(), nullable=False),
        sa.Column("data_classification", sa.String(length=40), nullable=False),
        sa.Column("human_review_status", sa.String(length=40), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sanitized_error_class", sa.String(length=120), nullable=True),
        sa.Column("usage_metadata", sa.JSON(), nullable=False),
        sa.Column("output_payload", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ai_interactions_data_classification"),
        "ai_interactions",
        ["data_classification"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_interactions_human_review_status"),
        "ai_interactions",
        ["human_review_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_interactions_institution_id"),
        "ai_interactions",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_interactions_patient_id"), "ai_interactions", ["patient_id"], unique=False
    )
    op.create_index(
        op.f("ix_ai_interactions_provider"), "ai_interactions", ["provider"], unique=False
    )
    op.create_index(op.f("ix_ai_interactions_status"), "ai_interactions", ["status"], unique=False)
    op.create_index(
        op.f("ix_ai_interactions_study_id"), "ai_interactions", ["study_id"], unique=False
    )
    op.create_index(
        op.f("ix_ai_interactions_task_type"), "ai_interactions", ["task_type"], unique=False
    )
    op.create_index(
        op.f("ix_ai_interactions_user_id"), "ai_interactions", ["user_id"], unique=False
    )
    op.create_table(
        "break_glass_accesses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("capability", sa.String(length=80), nullable=False),
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_by_user_id", sa.Integer(), nullable=True),
        sa.Column("review_status", sa.String(length=30), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("review_notes", sa.String(length=500), nullable=True),
        sa.Column("objects_accessed", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["ended_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "idempotency_key"),
    )
    op.create_index(
        op.f("ix_break_glass_accesses_institution_id"),
        "break_glass_accesses",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_break_glass_accesses_patient_id"),
        "break_glass_accesses",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_break_glass_accesses_review_status"),
        "break_glass_accesses",
        ["review_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_break_glass_accesses_status"), "break_glass_accesses", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_break_glass_accesses_user_id"), "break_glass_accesses", ["user_id"], unique=False
    )
    op.create_table(
        "care_episode_assignments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("episode_id", sa.String(length=80), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("granted_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("episode_id", "user_id"),
    )
    op.create_index(
        op.f("ix_care_episode_assignments_episode_id"),
        "care_episode_assignments",
        ["episode_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_care_episode_assignments_institution_id"),
        "care_episode_assignments",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_care_episode_assignments_patient_id"),
        "care_episode_assignments",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_care_episode_assignments_user_id"),
        "care_episode_assignments",
        ["user_id"],
        unique=False,
    )
    op.create_table(
        "care_team_memberships",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("team_code", sa.String(length=80), nullable=False),
        sa.Column("care_role", sa.String(length=80), nullable=False),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("granted_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("patient_id", "user_id", "team_code"),
    )
    op.create_index(
        op.f("ix_care_team_memberships_institution_id"),
        "care_team_memberships",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_care_team_memberships_patient_id"),
        "care_team_memberships",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_care_team_memberships_user_id"), "care_team_memberships", ["user_id"], unique=False
    )
    op.create_table(
        "clinic_appointments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("resource_id", sa.Integer(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("occupied_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("reminder_opt_in", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("series_id", sa.Integer(), nullable=True),
        sa.Column("series_position", sa.Integer(), nullable=True),
        sa.Column("series_detached", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "ends_at > starts_at AND occupied_until >= ends_at", name="ck_clinic_appointment_order"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["resource_id"],
            ["clinic_resources.id"],
        ),
        sa.ForeignKeyConstraint(
            ["series_id"],
            ["clinic_series.id"],
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["clinic_services.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_clinic_appointments_agenda",
        "clinic_appointments",
        ["institution_id", "starts_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinic_appointments_patient_id"),
        "clinic_appointments",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinic_appointments_practitioner_id"),
        "clinic_appointments",
        ["practitioner_id"],
        unique=False,
    )
    op.create_index(
        "uq_clinic_appointment_series",
        "clinic_appointments",
        ["series_id", "series_position"],
        unique=True,
    )
    op.create_table(
        "cohort_definitions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("current_version_id", sa.String(length=36), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("study_id", "name"),
    )
    op.create_index(
        op.f("ix_cohort_definitions_institution_id"),
        "cohort_definitions",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cohort_definitions_status"), "cohort_definitions", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_cohort_definitions_study_id"), "cohort_definitions", ["study_id"], unique=False
    )
    op.create_table(
        "concept_set_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("concept_set_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("terminology_versions", sa.JSON(), nullable=False),
        sa.Column("include_descendants", sa.Boolean(), nullable=False),
        sa.Column("source_refs", sa.JSON(), nullable=False),
        sa.Column("license_metadata", sa.JSON(), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("definition_hash", sa.String(length=64), nullable=False),
        sa.Column("authored_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["authored_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["concept_set_id"],
            ["concept_sets.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("concept_set_id", "version"),
    )
    op.create_index(
        op.f("ix_concept_set_versions_concept_set_id"),
        "concept_set_versions",
        ["concept_set_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_concept_set_versions_definition_hash"),
        "concept_set_versions",
        ["definition_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_concept_set_versions_institution_id"),
        "concept_set_versions",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_concept_set_versions_status"), "concept_set_versions", ["status"], unique=False
    )
    op.create_table(
        "consent_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("institution_id", sa.String(length=100), nullable=True),
        sa.Column("authorized_by", sa.String(length=160), nullable=False),
        sa.Column("purpose", sa.String(length=240), nullable=False),
        sa.Column("source_system", sa.String(length=120), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_consent_records_id"), "consent_records", ["id"], unique=False)
    op.create_index(
        op.f("ix_consent_records_institution_id"),
        "consent_records",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "covariate_definitions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("definition_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_covariate_definitions_institution_id"),
        "covariate_definitions",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_covariate_definitions_study_id"),
        "covariate_definitions",
        ["study_id"],
        unique=False,
    )
    op.create_table(
        "emergency_protocol_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("protocol_version_id", sa.Integer(), nullable=False),
        sa.Column("protocol_id", sa.String(length=120), nullable=False),
        sa.Column("protocol_title", sa.String(length=180), nullable=False),
        sa.Column("protocol_category", sa.String(length=120), nullable=False),
        sa.Column("protocol_severity", sa.String(length=40), nullable=False),
        sa.Column("protocol_version", sa.String(length=80), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("audit_event_id", sa.Integer(), nullable=True),
        sa.Column("context", sa.JSON(), nullable=False),
        sa.Column("selected_step_orders", sa.JSON(), nullable=False),
        sa.Column("patient_context_summary", sa.JSON(), nullable=False),
        sa.Column("triage_flags", sa.JSON(), nullable=False),
        sa.Column("calculated_values", sa.JSON(), nullable=False),
        sa.Column("evidence_refs", sa.JSON(), nullable=False),
        sa.Column("timeline", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("ai_provider", sa.String(length=80), nullable=True),
        sa.Column("ai_model", sa.String(length=160), nullable=True),
        sa.Column("fallback_used", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["audit_event_id"],
            ["audit_events.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["protocol_version_id"],
            ["emergency_protocol_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_emergency_protocol_runs_id"), "emergency_protocol_runs", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_emergency_protocol_runs_protocol_category"),
        "emergency_protocol_runs",
        ["protocol_category"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_runs_protocol_id"),
        "emergency_protocol_runs",
        ["protocol_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_runs_protocol_severity"),
        "emergency_protocol_runs",
        ["protocol_severity"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_runs_protocol_version"),
        "emergency_protocol_runs",
        ["protocol_version"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_runs_protocol_version_id"),
        "emergency_protocol_runs",
        ["protocol_version_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_runs_status"),
        "emergency_protocol_runs",
        ["status"],
        unique=False,
    )
    op.create_table(
        "evidence_extractions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("schema_version", sa.String(length=80), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("extracted_fields", sa.JSON(), nullable=False),
        sa.Column("claims", sa.JSON(), nullable=False),
        sa.Column("prompt_injection_detected", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["evidence_sources.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_evidence_extractions_content_hash"),
        "evidence_extractions",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_extractions_institution_id"),
        "evidence_extractions",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_extractions_source_id"),
        "evidence_extractions",
        ["source_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_extractions_status"), "evidence_extractions", ["status"], unique=False
    )
    op.create_table(
        "evidence_links",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("target_type", sa.String(length=60), nullable=False),
        sa.Column("target_id", sa.String(length=100), nullable=False),
        sa.Column("relationship", sa.String(length=80), nullable=False),
        sa.Column("locator", sa.String(length=220), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["evidence_sources.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "target_type", "target_id", "relationship", "locator"),
    )
    op.create_index(
        op.f("ix_evidence_links_institution_id"), "evidence_links", ["institution_id"], unique=False
    )
    op.create_index(
        op.f("ix_evidence_links_source_id"), "evidence_links", ["source_id"], unique=False
    )
    op.create_index(
        op.f("ix_evidence_links_target_id"), "evidence_links", ["target_id"], unique=False
    )
    op.create_index(
        op.f("ix_evidence_links_target_type"), "evidence_links", ["target_type"], unique=False
    )
    op.create_table(
        "evidence_search_plans",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("providers", sa.JSON(), nullable=False),
        sa.Column("canonical_query", sa.Text(), nullable=False),
        sa.Column("provider_queries", sa.JSON(), nullable=False),
        sa.Column("filters", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column("identifiers", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "study_id", "version"),
    )
    op.create_index(
        op.f("ix_evidence_search_plans_content_hash"),
        "evidence_search_plans",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_search_plans_institution_id"),
        "evidence_search_plans",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_search_plans_status"), "evidence_search_plans", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_evidence_search_plans_study_id"),
        "evidence_search_plans",
        ["study_id"],
        unique=False,
    )
    op.create_table(
        "finance_charges",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("payer_name", sa.String(length=160), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "number"),
    )
    op.create_index(
        op.f("ix_finance_charges_institution_id"),
        "finance_charges",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_finance_charges_patient_id"), "finance_charges", ["patient_id"], unique=False
    )
    op.create_table(
        "institutional_clinical_protocol_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("protocol_id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("version", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_refs", sa.JSON(), nullable=False),
        sa.Column("clinical_context", sa.JSON(), nullable=False),
        sa.Column("eligible_professions", sa.JSON(), nullable=False),
        sa.Column("required_capability", sa.String(length=100), nullable=False),
        sa.Column("required_parameters", sa.JSON(), nullable=False),
        sa.Column("contraindications", sa.JSON(), nullable=False),
        sa.Column("requires_second_review", sa.Boolean(), nullable=False),
        sa.Column("second_reviewer_role", sa.String(length=40), nullable=True),
        sa.Column("override_policy", sa.JSON(), nullable=False),
        sa.Column("definition_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["protocol_id"],
            ["institutional_clinical_protocols.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("protocol_id", "version"),
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocol_versions_definition_hash"),
        "institutional_clinical_protocol_versions",
        ["definition_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocol_versions_id"),
        "institutional_clinical_protocol_versions",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocol_versions_institution_id"),
        "institutional_clinical_protocol_versions",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocol_versions_protocol_id"),
        "institutional_clinical_protocol_versions",
        ["protocol_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocol_versions_review_status"),
        "institutional_clinical_protocol_versions",
        ["review_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocol_versions_status"),
        "institutional_clinical_protocol_versions",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_institutional_clinical_protocol_versions_version"),
        "institutional_clinical_protocol_versions",
        ["version"],
        unique=False,
    )
    op.create_table(
        "medication_reconciliations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("pharmacist_user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("source_refs", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["pharmacist_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "idempotency_key"),
    )
    op.create_index(
        op.f("ix_medication_reconciliations_institution_id"),
        "medication_reconciliations",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_reconciliations_patient_id"),
        "medication_reconciliations",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_reconciliations_status"),
        "medication_reconciliations",
        ["status"],
        unique=False,
    )
    op.create_table(
        "medication_safety_research_drafts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("source_finding_id", sa.String(length=100), nullable=False),
        sa.Column("medication_candidate", sa.String(length=220), nullable=False),
        sa.Column("outcome_candidate", sa.String(length=220), nullable=False),
        sa.Column("suggested_question", sa.Text(), nullable=False),
        sa.Column("source_evidence_ids", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("synthetic_only", sa.Boolean(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "study_id", "source_finding_id"),
    )
    op.create_index(
        op.f("ix_medication_safety_research_drafts_institution_id"),
        "medication_safety_research_drafts",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_safety_research_drafts_source_finding_id"),
        "medication_safety_research_drafts",
        ["source_finding_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_safety_research_drafts_study_id"),
        "medication_safety_research_drafts",
        ["study_id"],
        unique=False,
    )
    op.create_table(
        "outcome_definitions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=220), nullable=False),
        sa.Column("domain", sa.String(length=60), nullable=False),
        sa.Column("concept_set_version_ids", sa.JSON(), nullable=False),
        sa.Column("event_qualification", sa.JSON(), nullable=False),
        sa.Column("observation_window", sa.JSON(), nullable=False),
        sa.Column("temporal_relationship", sa.String(length=80), nullable=False),
        sa.Column("source_refs", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("definition_hash", sa.String(length=64), nullable=False),
        sa.Column("authored_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["authored_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("study_id", "name", "version"),
    )
    op.create_index(
        op.f("ix_outcome_definitions_institution_id"),
        "outcome_definitions",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_outcome_definitions_review_status"),
        "outcome_definitions",
        ["review_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_outcome_definitions_study_id"), "outcome_definitions", ["study_id"], unique=False
    )
    op.create_table(
        "patient_access_grants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("permission", sa.String(length=40), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("capability", sa.String(length=80), nullable=False),
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("granted_by_user_id", sa.Integer(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Integer(), nullable=True),
        sa.Column("revocation_reason", sa.String(length=220), nullable=True),
        sa.Column("care_episode_id", sa.String(length=80), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(length=220), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("patient_id", "user_id", "permission"),
    )
    op.create_index(
        op.f("ix_patient_access_grants_capability"),
        "patient_access_grants",
        ["capability"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_access_grants_care_episode_id"),
        "patient_access_grants",
        ["care_episode_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_access_grants_patient_id"),
        "patient_access_grants",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_access_grants_purpose"), "patient_access_grants", ["purpose"], unique=False
    )
    op.create_index(
        op.f("ix_patient_access_grants_status"), "patient_access_grants", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_patient_access_grants_user_id"), "patient_access_grants", ["user_id"], unique=False
    )
    op.create_table(
        "patient_clinical_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("document_type", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("source_type", sa.String(length=80), nullable=False),
        sa.Column("source_system", sa.String(length=120), nullable=True),
        sa.Column("document_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("uploaded_by", sa.Integer(), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("structured_payload", sa.JSON(), nullable=False),
        sa.Column("extracted_entities", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("file_hash", sa.String(length=128), nullable=True),
        sa.Column("storage_path", sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_patient_clinical_documents_file_hash"),
        "patient_clinical_documents",
        ["file_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_clinical_documents_id"), "patient_clinical_documents", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_patient_clinical_documents_patient_id"),
        "patient_clinical_documents",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_clinical_documents_review_status"),
        "patient_clinical_documents",
        ["review_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_clinical_documents_validation_status"),
        "patient_clinical_documents",
        ["validation_status"],
        unique=False,
    )
    op.create_table(
        "patient_clinical_timeline_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("source_type", sa.String(length=80), nullable=False),
        sa.Column("source_system", sa.String(length=120), nullable=True),
        sa.Column("source_ref", sa.String(length=220), nullable=True),
        sa.Column("concept_system", sa.String(length=40), nullable=True),
        sa.Column("concept_code", sa.String(length=120), nullable=True),
        sa.Column("concept_label", sa.String(length=240), nullable=True),
        sa.Column("event_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("visibility_classification", sa.String(length=40), nullable=False),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "source_ref"),
    )
    op.create_index(
        op.f("ix_patient_clinical_timeline_events_concept_code"),
        "patient_clinical_timeline_events",
        ["concept_code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_clinical_timeline_events_event_type"),
        "patient_clinical_timeline_events",
        ["event_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_clinical_timeline_events_id"),
        "patient_clinical_timeline_events",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_clinical_timeline_events_institution_id"),
        "patient_clinical_timeline_events",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_clinical_timeline_events_patient_id"),
        "patient_clinical_timeline_events",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_clinical_timeline_events_validation_status"),
        "patient_clinical_timeline_events",
        ["validation_status"],
        unique=False,
    )
    op.create_table(
        "patient_functional_profiles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("drives_regularly", sa.Boolean(), nullable=True),
        sa.Column("professional_driver", sa.Boolean(), nullable=True),
        sa.Column("operates_machinery", sa.Boolean(), nullable=True),
        sa.Column("works_at_height", sa.Boolean(), nullable=True),
        sa.Column("fall_risk_activity", sa.Boolean(), nullable=True),
        sa.Column("night_shift", sa.Boolean(), nullable=True),
        sa.Column("caregiver_responsibility", sa.Boolean(), nullable=True),
        sa.Column("high_attention_activity", sa.Boolean(), nullable=True),
        sa.Column("frequent_alcohol_use", sa.Boolean(), nullable=True),
        sa.Column("history_of_falls", sa.Boolean(), nullable=True),
        sa.Column("low_tolerance_to_sedation_or_dizziness", sa.Boolean(), nullable=True),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_patient_functional_profiles_id"),
        "patient_functional_profiles",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_functional_profiles_patient_id"),
        "patient_functional_profiles",
        ["patient_id"],
        unique=True,
    )
    op.create_table(
        "patient_identifiers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("identifier_type", sa.String(length=80), nullable=False),
        sa.Column("identifier_value_hash", sa.String(length=128), nullable=False),
        sa.Column("issuing_system", sa.String(length=160), nullable=True),
        sa.Column("display_masked", sa.String(length=80), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_patient_identifiers_id"), "patient_identifiers", ["id"], unique=False)
    op.create_index(
        op.f("ix_patient_identifiers_identifier_type"),
        "patient_identifiers",
        ["identifier_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_identifiers_identifier_value_hash"),
        "patient_identifiers",
        ["identifier_value_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_identifiers_patient_id"),
        "patient_identifiers",
        ["patient_id"],
        unique=False,
    )
    op.create_table(
        "patient_psychological_contexts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("medication_safety_factors", sa.JSON(), nullable=False),
        sa.Column("confidential_notes", sa.Text(), nullable=True),
        sa.Column("consent_status", sa.String(length=40), nullable=False),
        sa.Column("policy_reference", sa.String(length=160), nullable=True),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_patient_psychological_contexts_institution_id"),
        "patient_psychological_contexts",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_psychological_contexts_patient_id"),
        "patient_psychological_contexts",
        ["patient_id"],
        unique=True,
    )
    op.create_table(
        "portal_invitations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=220), nullable=False),
        sa.Column("relation", sa.String(length=30), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("basis", sa.String(length=300), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "relation = 'self' OR (valid_until IS NOT NULL AND basis IS NOT NULL)",
            name="ck_portal_invitation_limits",
        ),
        sa.CheckConstraint(
            "relation IN ('self', 'legal_representative', 'authorized')",
            name="ck_portal_invitation_relationship",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_sha256"),
    )
    op.create_index(
        op.f("ix_portal_invitations_institution_id"),
        "portal_invitations",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_portal_invitations_patient_id"), "portal_invitations", ["patient_id"], unique=False
    )
    op.create_table(
        "portal_links",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("relation", sa.String(length=30), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("basis", sa.String(length=300), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "relation = 'self' OR (valid_until IS NOT NULL AND basis IS NOT NULL)",
            name="ck_portal_link_limits",
        ),
        sa.CheckConstraint(
            "relation IN ('self', 'legal_representative', 'authorized')",
            name="ck_portal_link_relationship",
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["portal_accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_portal_links_institution_id"), "portal_links", ["institution_id"], unique=False
    )
    op.create_index(
        op.f("ix_portal_links_patient_id"), "portal_links", ["patient_id"], unique=False
    )
    op.create_index(
        "uq_portal_link_open",
        "portal_links",
        ["account_id", "patient_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
        sqlite_where=sa.text("revoked_at IS NULL"),
    )
    op.create_index(
        "uq_portal_link_self",
        "portal_links",
        ["patient_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL AND relation = 'self'"),
        sqlite_where=sa.text("revoked_at IS NULL AND relation = 'self'"),
    )
    op.create_table(
        "portal_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("assigned_user_id", sa.Integer(), nullable=True),
        sa.Column("outcome", sa.String(length=20), nullable=True),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("answered_by_user_id", sa.Integer(), nullable=True),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["portal_accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["answered_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["assigned_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_portal_requests_institution_id"),
        "portal_requests",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_portal_requests_patient_id"), "portal_requests", ["patient_id"], unique=False
    )
    op.create_table(
        "portal_term_decisions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("term_id", sa.Integer(), nullable=False),
        sa.Column("accepted", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["portal_accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["term_id"],
            ["portal_terms.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_portal_term_decisions_account_id"),
        "portal_term_decisions",
        ["account_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_portal_term_decisions_institution_id"),
        "portal_term_decisions",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "prescription_audits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("medication_id", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("user_name", sa.String(length=160), nullable=True),
        sa.Column("user_email", sa.String(length=220), nullable=True),
        sa.Column("patient_name", sa.String(length=160), nullable=False),
        sa.Column("medication_name", sa.String(length=160), nullable=False),
        sa.Column("dose_mg", sa.Float(), nullable=True),
        sa.Column("frequency_per_day", sa.Integer(), nullable=True),
        sa.Column("route", sa.String(length=80), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=True),
        sa.Column("indication", sa.String(length=180), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("risk_level", sa.String(length=40), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("alerts", sa.JSON(), nullable=False),
        sa.Column("dose_intelligence", sa.JSON(), nullable=False),
        sa.Column("psychotropic_safety", sa.JSON(), nullable=False),
        sa.Column("prescribing_policy", sa.JSON(), nullable=False),
        sa.Column("dose_input", sa.JSON(), nullable=False),
        sa.Column("clinical_decision", sa.JSON(), nullable=False),
        sa.Column("clinical_snapshot", sa.JSON(), nullable=False),
        sa.Column("snapshot_hash", sa.String(length=64), nullable=True),
        sa.Column("hash_algorithm", sa.String(length=80), nullable=True),
        sa.Column("snapshot_schema_version", sa.String(length=80), nullable=True),
        sa.Column("correlation_id", sa.String(length=80), nullable=True),
        sa.ForeignKeyConstraint(
            ["medication_id"],
            ["medications.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_prescription_audits_correlation_id"),
        "prescription_audits",
        ["correlation_id"],
        unique=False,
    )
    op.create_index(op.f("ix_prescription_audits_id"), "prescription_audits", ["id"], unique=False)
    op.create_index(
        op.f("ix_prescription_audits_snapshot_hash"),
        "prescription_audits",
        ["snapshot_hash"],
        unique=False,
    )
    op.create_table(
        "record_template_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("form", sa.JSON(), nullable=False),
        sa.Column("form_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('draft', 'published')", name="ck_record_template_version"),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["record_templates.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("template_id", "number"),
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
        "research_query_previews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("dataset_snapshot_marker", sa.String(length=160), nullable=False),
        sa.Column("natural_language_question_hash", sa.String(length=64), nullable=False),
        sa.Column("normalized_query", sa.Text(), nullable=False),
        sa.Column("structured_interpretation", sa.JSON(), nullable=False),
        sa.Column("policy", sa.JSON(), nullable=False),
        sa.Column("estimated_cost", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("executed", sa.Boolean(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_research_query_previews_dataset_snapshot_marker"),
        "research_query_previews",
        ["dataset_snapshot_marker"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_query_previews_institution_id"),
        "research_query_previews",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_query_previews_status"),
        "research_query_previews",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_query_previews_study_id"),
        "research_query_previews",
        ["study_id"],
        unique=False,
    )
    op.create_table(
        "study_protocol_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("population", sa.JSON(), nullable=False),
        sa.Column("exposure", sa.JSON(), nullable=False),
        sa.Column("comparator", sa.JSON(), nullable=False),
        sa.Column("outcome", sa.JSON(), nullable=False),
        sa.Column("index_date", sa.JSON(), nullable=False),
        sa.Column("washout", sa.JSON(), nullable=False),
        sa.Column("follow_up", sa.JSON(), nullable=False),
        sa.Column("censoring", sa.JSON(), nullable=False),
        sa.Column("inclusion", sa.JSON(), nullable=False),
        sa.Column("exclusion", sa.JSON(), nullable=False),
        sa.Column("covariates", sa.JSON(), nullable=False),
        sa.Column("missing_data_strategy", sa.JSON(), nullable=False),
        sa.Column("statistical_plan", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("source_refs", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("definition_hash", sa.String(length=64), nullable=False),
        sa.Column("authored_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["authored_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("study_id", "version"),
    )
    op.create_index(
        op.f("ix_study_protocol_versions_definition_hash"),
        "study_protocol_versions",
        ["definition_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_study_protocol_versions_institution_id"),
        "study_protocol_versions",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_study_protocol_versions_status"),
        "study_protocol_versions",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_study_protocol_versions_study_id"),
        "study_protocol_versions",
        ["study_id"],
        unique=False,
    )
    op.create_table(
        "terminology_releases",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("edition", sa.String(length=120), nullable=False),
        sa.Column("version", sa.String(length=120), nullable=False),
        sa.Column("release_date", sa.Date(), nullable=True),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_checksum", sa.String(length=64), nullable=False),
        sa.Column("source_artifact_name", sa.String(length=240), nullable=False),
        sa.Column("license_identifier", sa.String(length=120), nullable=False),
        sa.Column("license_name", sa.String(length=240), nullable=False),
        sa.Column("license_reference", sa.String(length=500), nullable=False),
        sa.Column("redistributable", sa.Boolean(), nullable=False),
        sa.Column("requires_license", sa.Boolean(), nullable=False),
        sa.Column("requires_login", sa.Boolean(), nullable=False),
        sa.Column("requires_attribution", sa.Boolean(), nullable=False),
        sa.Column("commercial_redistribution_allowed", sa.Boolean(), nullable=True),
        sa.Column("license_note", sa.Text(), nullable=False),
        sa.Column("license_status", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("imported_by_user_id", sa.Integer(), nullable=True),
        sa.Column("import_run_id", sa.String(length=36), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["imported_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["terminology_sources.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "edition", "version", "source_checksum"),
    )
    op.create_index(
        op.f("ix_terminology_releases_content_hash"),
        "terminology_releases",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_releases_import_run_id"),
        "terminology_releases",
        ["import_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_releases_institution_id"),
        "terminology_releases",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_releases_license_status"),
        "terminology_releases",
        ["license_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_releases_source_checksum"),
        "terminology_releases",
        ["source_checksum"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_releases_source_id"),
        "terminology_releases",
        ["source_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_releases_version"), "terminology_releases", ["version"], unique=False
    )
    op.create_table(
        "webhooks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("connection_id", sa.Integer(), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("events", sa.JSON(), nullable=False),
        sa.Column("secret_encrypted", sa.String(length=300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["connection_id"],
            ["api_connections.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("connection_id"),
    )
    op.create_index(
        op.f("ix_webhooks_institution_id"), "webhooks", ["institution_id"], unique=False
    )
    op.create_table(
        "clinic_appointment_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=30), nullable=False),
        sa.Column("from_status", sa.String(length=20), nullable=True),
        sa.Column("to_status", sa.String(length=20), nullable=False),
        sa.Column("reason_code", sa.String(length=40), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinic_appointment_events_appointment_id"),
        "clinic_appointment_events",
        ["appointment_id"],
        unique=False,
    )
    op.create_table(
        "clinic_booking_invites",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["clinic_services.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_sha256"),
    )
    op.create_index(
        op.f("ix_clinic_booking_invites_institution_id"),
        "clinic_booking_invites",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "clinic_encounters",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("follow_up_days", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("appointment_id"),
    )
    op.create_index(
        op.f("ix_clinic_encounters_institution_id"),
        "clinic_encounters",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinic_encounters_patient_id"), "clinic_encounters", ["patient_id"], unique=False
    )
    op.create_table(
        "clinic_idempotency",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("request_sha256", sa.String(length=64), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "idempotency_key"),
    )
    op.create_table(
        "clinic_reminders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("appointment_version", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("appointment_id", "appointment_version"),
    )
    op.create_index(
        op.f("ix_clinic_reminders_institution_id"),
        "clinic_reminders",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "clinic_waitlist",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("practitioner_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["location_id"],
            ["clinic_locations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["clinic_services.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinic_waitlist_institution_id"),
        "clinic_waitlist",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "clinical_import_batches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("source_system", sa.String(length=120), nullable=False),
        sa.Column("source_type", sa.String(length=80), nullable=False),
        sa.Column("imported_by", sa.Integer(), nullable=True),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("consent_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=True),
        sa.Column("source_hash", sa.String(length=64), nullable=True),
        sa.ForeignKeyConstraint(
            ["consent_id"],
            ["consent_records.id"],
        ),
        sa.ForeignKeyConstraint(
            ["imported_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "source_type", "idempotency_key"),
    )
    op.create_index(
        op.f("ix_clinical_import_batches_id"), "clinical_import_batches", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_clinical_import_batches_institution_id"),
        "clinical_import_batches",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinical_import_batches_source_system"),
        "clinical_import_batches",
        ["source_system"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinical_import_batches_source_type"),
        "clinical_import_batches",
        ["source_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinical_import_batches_status"),
        "clinical_import_batches",
        ["status"],
        unique=False,
    )
    op.create_table(
        "cohort_definition_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("cohort_definition_id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("definition_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("query_cost", sa.Integer(), nullable=False),
        sa.Column("authored_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["authored_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["cohort_definition_id"],
            ["cohort_definitions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("cohort_definition_id", "version"),
    )
    op.create_index(
        op.f("ix_cohort_definition_versions_cohort_definition_id"),
        "cohort_definition_versions",
        ["cohort_definition_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cohort_definition_versions_definition_hash"),
        "cohort_definition_versions",
        ["definition_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cohort_definition_versions_institution_id"),
        "cohort_definition_versions",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cohort_definition_versions_status"),
        "cohort_definition_versions",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cohort_definition_versions_study_id"),
        "cohort_definition_versions",
        ["study_id"],
        unique=False,
    )
    op.create_table(
        "concept_set_members",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("concept_set_version_id", sa.String(length=36), nullable=False),
        sa.Column("terminology_system", sa.String(length=40), nullable=False),
        sa.Column("terminology_version", sa.String(length=80), nullable=False),
        sa.Column("concept_id", sa.String(length=80), nullable=True),
        sa.Column("concept_code", sa.String(length=120), nullable=False),
        sa.Column("label", sa.String(length=240), nullable=False),
        sa.Column("excluded", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["concept_set_version_id"],
            ["concept_set_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("concept_set_version_id", "terminology_system", "concept_code"),
    )
    op.create_index(
        op.f("ix_concept_set_members_concept_code"),
        "concept_set_members",
        ["concept_code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_concept_set_members_concept_set_version_id"),
        "concept_set_members",
        ["concept_set_version_id"],
        unique=False,
    )
    op.create_table(
        "concept_set_terminology_refs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("concept_set_version_id", sa.String(length=36), nullable=False),
        sa.Column("release_id", sa.String(length=36), nullable=False),
        sa.Column("mapping_hashes", sa.JSON(), nullable=False),
        sa.Column("expansion_policy", sa.String(length=80), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["concept_set_version_id"],
            ["concept_set_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["release_id"],
            ["terminology_releases.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("concept_set_version_id", "release_id"),
    )
    op.create_index(
        op.f("ix_concept_set_terminology_refs_concept_set_version_id"),
        "concept_set_terminology_refs",
        ["concept_set_version_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_concept_set_terminology_refs_release_id"),
        "concept_set_terminology_refs",
        ["release_id"],
        unique=False,
    )
    op.create_table(
        "decision_overrides",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("prescription_audit_id", sa.Integer(), nullable=False),
        sa.Column("requested_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("review_decision", sa.String(length=40), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["prescription_audit_id"],
            ["prescription_audits.id"],
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("prescription_audit_id"),
    )
    op.create_index(op.f("ix_decision_overrides_id"), "decision_overrides", ["id"], unique=False)
    op.create_index(
        op.f("ix_decision_overrides_prescription_audit_id"),
        "decision_overrides",
        ["prescription_audit_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_decision_overrides_requested_by_user_id"),
        "decision_overrides",
        ["requested_by_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_decision_overrides_reviewed_by_user_id"),
        "decision_overrides",
        ["reviewed_by_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_decision_overrides_status"), "decision_overrides", ["status"], unique=False
    )
    op.create_table(
        "emergency_protocol_run_reports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("generated_report_id", sa.Integer(), nullable=False),
        sa.Column("report_type", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["generated_report_id"],
            ["generated_reports.id"],
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["emergency_protocol_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_emergency_protocol_run_reports_generated_report_id"),
        "emergency_protocol_run_reports",
        ["generated_report_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_run_reports_id"),
        "emergency_protocol_run_reports",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_run_reports_run_id"),
        "emergency_protocol_run_reports",
        ["run_id"],
        unique=False,
    )
    op.create_table(
        "emergency_protocol_run_steps",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("evidence_ref", sa.String(length=120), nullable=False),
        sa.Column("checked", sa.Boolean(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["emergency_protocol_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_emergency_protocol_run_steps_id"),
        "emergency_protocol_run_steps",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_emergency_protocol_run_steps_run_id"),
        "emergency_protocol_run_steps",
        ["run_id"],
        unique=False,
    )
    op.create_table(
        "evidence_acquisition_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column("provider_metadata", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["evidence_search_plans.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_evidence_acquisition_runs_content_hash"),
        "evidence_acquisition_runs",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_acquisition_runs_institution_id"),
        "evidence_acquisition_runs",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_acquisition_runs_plan_id"),
        "evidence_acquisition_runs",
        ["plan_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_acquisition_runs_provider"),
        "evidence_acquisition_runs",
        ["provider"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evidence_acquisition_runs_status"),
        "evidence_acquisition_runs",
        ["status"],
        unique=False,
    )
    op.create_table(
        "finance_charge_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("charge_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=True),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("description", sa.String(length=160), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_amount", sa.BigInteger(), nullable=False),
        sa.Column("discount", sa.BigInteger(), nullable=False),
        sa.Column("total", sa.BigInteger(), nullable=False),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "quantity > 0 AND unit_amount >= 0 AND discount >= 0 AND total = quantity * "
            "unit_amount - discount AND total >= 0",
            name="ck_finance_line_total",
        ),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["charge_id"],
            ["finance_charges.id"],
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["clinic_services.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_finance_charge_lines_charge_id"),
        "finance_charge_lines",
        ["charge_id"],
        unique=False,
    )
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
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("charge_id", sa.Integer(), nullable=True),
        sa.Column("bill_id", sa.Integer(), nullable=True),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("reverses_id", sa.Integer(), nullable=True),
        sa.Column("method", sa.String(length=20), nullable=True),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("receipt_number", sa.Integer(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=160), nullable=True),
        sa.Column("request_sha256", sa.String(length=64), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_finance_entry_amount"),
        sa.ForeignKeyConstraint(
            ["bill_id"],
            ["finance_bills.id"],
        ),
        sa.ForeignKeyConstraint(
            ["charge_id"],
            ["finance_charges.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reverses_id"],
            ["finance_entries.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "idempotency_key"),
    )
    op.create_index(
        op.f("ix_finance_entries_bill_id"), "finance_entries", ["bill_id"], unique=False
    )
    op.create_index(
        op.f("ix_finance_entries_charge_id"), "finance_entries", ["charge_id"], unique=False
    )
    op.create_index(
        "ix_finance_entries_day", "finance_entries", ["institution_id", "occurred_on"], unique=False
    )
    op.create_index(
        op.f("ix_finance_entries_patient_id"), "finance_entries", ["patient_id"], unique=False
    )
    op.create_index(
        op.f("ix_finance_entries_reverses_id"), "finance_entries", ["reverses_id"], unique=False
    )
    op.create_table(
        "finance_packages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["charge_id"],
            ["finance_charges.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["clinic_services.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_finance_packages_institution_id"),
        "finance_packages",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_finance_packages_patient_id"), "finance_packages", ["patient_id"], unique=False
    )
    op.create_table(
        "medication_reconciliation_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("reconciliation_id", sa.Integer(), nullable=False),
        sa.Column("medication_id", sa.Integer(), nullable=True),
        sa.Column("medication_name", sa.String(length=180), nullable=False),
        sa.Column("source_ref", sa.String(length=220), nullable=False),
        sa.Column("discrepancy", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("action", sa.String(length=80), nullable=True),
        sa.Column("justification", sa.Text(), nullable=True),
        sa.Column("author_user_id", sa.Integer(), nullable=True),
        sa.Column("formulation", sa.String(length=160), nullable=True),
        sa.Column("concentration", sa.String(length=120), nullable=True),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["medication_id"],
            ["medications.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reconciliation_id"],
            ["medication_reconciliations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_medication_reconciliation_items_medication_id"),
        "medication_reconciliation_items",
        ["medication_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_reconciliation_items_reconciliation_id"),
        "medication_reconciliation_items",
        ["reconciliation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_reconciliation_items_status"),
        "medication_reconciliation_items",
        ["status"],
        unique=False,
    )
    op.create_table(
        "outbound_messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("appointment_version", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("round", sa.Integer(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("problem", sa.String(length=40), nullable=True),
        sa.Column("provider_ref_sha256", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["portal_accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "idempotency_key"),
    )
    op.create_index(
        op.f("ix_outbound_messages_account_id"), "outbound_messages", ["account_id"], unique=False
    )
    op.create_index(
        "ix_outbound_messages_due",
        "outbound_messages",
        ["institution_id", "status", "due_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_outbound_messages_provider_ref_sha256"),
        "outbound_messages",
        ["provider_ref_sha256"],
        unique=False,
    )
    op.create_table(
        "patient_document_extractions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("model", sa.String(length=160), nullable=True),
        sa.Column("extracted_entities", sa.JSON(), nullable=False),
        sa.Column("accepted_entities", sa.JSON(), nullable=True),
        sa.Column("review_justification", sa.Text(), nullable=True),
        sa.Column("candidates", sa.JSON(), nullable=True),
        sa.Column("coverage", sa.JSON(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["patient_clinical_documents.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_patient_document_extractions_document_id"),
        "patient_document_extractions",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_document_extractions_id"),
        "patient_document_extractions",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_document_extractions_patient_id"),
        "patient_document_extractions",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_document_extractions_review_status"),
        "patient_document_extractions",
        ["review_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_document_extractions_validation_status"),
        "patient_document_extractions",
        ["validation_status"],
        unique=False,
    )
    op.create_table(
        "patient_document_files",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("media_type", sa.String(length=80), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("pages_total", sa.Integer(), nullable=False),
        sa.Column("page_manifest", sa.JSON(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["patient_clinical_documents.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id"),
    )
    op.create_index(
        op.f("ix_patient_document_files_institution_id"),
        "patient_document_files",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_document_files_sha256"), "patient_document_files", ["sha256"], unique=False
    )
    op.create_table(
        "patient_medication_history",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("medication_name", sa.String(length=180), nullable=False),
        sa.Column("active_ingredient", sa.String(length=160), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("source_document_id", sa.Integer(), nullable=True),
        sa.Column("validation_status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_document_id"],
            ["patient_clinical_documents.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_patient_medication_history_id"), "patient_medication_history", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_patient_medication_history_medication_name"),
        "patient_medication_history",
        ["medication_name"],
        unique=False,
    )
    op.create_index(
        op.f("ix_patient_medication_history_patient_id"),
        "patient_medication_history",
        ["patient_id"],
        unique=False,
    )
    op.create_table(
        "pharmacy_interventions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("prescription_audit_id", sa.Integer(), nullable=True),
        sa.Column("medication_id", sa.Integer(), nullable=True),
        sa.Column("pharmacist_user_id", sa.Integer(), nullable=False),
        sa.Column("intervention_type", sa.String(length=60), nullable=False),
        sa.Column("severity", sa.String(length=40), nullable=False),
        sa.Column("priority", sa.String(length=40), nullable=False),
        sa.Column("problem", sa.Text(), nullable=False),
        sa.Column("recommendation", sa.Text(), nullable=False),
        sa.Column("source_refs", sa.JSON(), nullable=False),
        sa.Column("dose_snapshot", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("cosignature_required", sa.Boolean(), nullable=False),
        sa.Column("cosigned_by_user_id", sa.Integer(), nullable=True),
        sa.Column("cosigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_actor_user_id", sa.Integer(), nullable=True),
        sa.Column("accepted", sa.Boolean(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["cosigned_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["decision_actor_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["medication_id"],
            ["medications.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["pharmacist_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["prescription_audit_id"],
            ["prescription_audits.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "idempotency_key"),
    )
    op.create_index(
        op.f("ix_pharmacy_interventions_id"), "pharmacy_interventions", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_pharmacy_interventions_institution_id"),
        "pharmacy_interventions",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_pharmacy_interventions_intervention_type"),
        "pharmacy_interventions",
        ["intervention_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_pharmacy_interventions_medication_id"),
        "pharmacy_interventions",
        ["medication_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_pharmacy_interventions_patient_id"),
        "pharmacy_interventions",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_pharmacy_interventions_pharmacist_user_id"),
        "pharmacy_interventions",
        ["pharmacist_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_pharmacy_interventions_prescription_audit_id"),
        "pharmacy_interventions",
        ["prescription_audit_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_pharmacy_interventions_priority"),
        "pharmacy_interventions",
        ["priority"],
        unique=False,
    )
    op.create_index(
        op.f("ix_pharmacy_interventions_severity"),
        "pharmacy_interventions",
        ["severity"],
        unique=False,
    )
    op.create_index(
        op.f("ix_pharmacy_interventions_status"), "pharmacy_interventions", ["status"], unique=False
    )
    op.create_table(
        "portal_uploads",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("pages", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("document_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["portal_accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["patient_clinical_documents.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_portal_uploads_institution_id"), "portal_uploads", ["institution_id"], unique=False
    )
    op.create_index(
        op.f("ix_portal_uploads_patient_id"), "portal_uploads", ["patient_id"], unique=False
    )
    op.create_table(
        "protocol_condition_scopes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("protocol_version_id", sa.Integer(), nullable=False),
        sa.Column("terminology_system", sa.String(length=80), nullable=False),
        sa.Column("terminology_version", sa.String(length=80), nullable=False),
        sa.Column("condition_code", sa.String(length=120), nullable=False),
        sa.Column("label", sa.String(length=220), nullable=False),
        sa.ForeignKeyConstraint(
            ["protocol_version_id"],
            ["institutional_clinical_protocol_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("protocol_version_id", "terminology_system", "condition_code"),
    )
    op.create_index(
        op.f("ix_protocol_condition_scopes_condition_code"),
        "protocol_condition_scopes",
        ["condition_code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_protocol_condition_scopes_protocol_version_id"),
        "protocol_condition_scopes",
        ["protocol_version_id"],
        unique=False,
    )
    op.create_table(
        "protocol_credential_requirements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("protocol_version_id", sa.Integer(), nullable=False),
        sa.Column("credential_type", sa.String(length=80), nullable=False),
        sa.Column("credential_region", sa.String(length=20), nullable=True),
        sa.Column("verification_required", sa.Boolean(), nullable=False),
        sa.Column("unexpired_required", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["protocol_version_id"],
            ["institutional_clinical_protocol_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("protocol_version_id", "credential_type"),
    )
    op.create_index(
        op.f("ix_protocol_credential_requirements_protocol_version_id"),
        "protocol_credential_requirements",
        ["protocol_version_id"],
        unique=False,
    )
    op.create_table(
        "protocol_medication_scopes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("protocol_version_id", sa.Integer(), nullable=False),
        sa.Column("medication_id", sa.Integer(), nullable=False),
        sa.Column("concept_set_ref", sa.String(length=160), nullable=True),
        sa.ForeignKeyConstraint(
            ["medication_id"],
            ["medications.id"],
        ),
        sa.ForeignKeyConstraint(
            ["protocol_version_id"],
            ["institutional_clinical_protocol_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("protocol_version_id", "medication_id"),
    )
    op.create_index(
        op.f("ix_protocol_medication_scopes_medication_id"),
        "protocol_medication_scopes",
        ["medication_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_protocol_medication_scopes_protocol_version_id"),
        "protocol_medication_scopes",
        ["protocol_version_id"],
        unique=False,
    )
    op.create_table(
        "protocol_prescribing_scopes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("protocol_version_id", sa.Integer(), nullable=False),
        sa.Column("allowed_routes", sa.JSON(), nullable=False),
        sa.Column("dose_min", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("dose_max", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("dose_unit", sa.String(length=40), nullable=True),
        sa.Column("frequency_min_per_day", sa.Integer(), nullable=True),
        sa.Column("frequency_max_per_day", sa.Integer(), nullable=True),
        sa.Column("max_duration_days", sa.Integer(), nullable=True),
        sa.Column("min_age_years", sa.Integer(), nullable=True),
        sa.Column("max_age_years", sa.Integer(), nullable=True),
        sa.Column("min_weight_kg", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("max_weight_kg", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("constraints", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["protocol_version_id"],
            ["institutional_clinical_protocol_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_protocol_prescribing_scopes_protocol_version_id"),
        "protocol_prescribing_scopes",
        ["protocol_version_id"],
        unique=True,
    )
    op.create_table(
        "terminology_concepts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("release_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("source_system", sa.String(length=120), nullable=False),
        sa.Column("source_code", sa.String(length=160), nullable=False),
        sa.Column("display", sa.String(length=500), nullable=False),
        sa.Column("normalized_display", sa.String(length=500), nullable=False),
        sa.Column("aliases", sa.JSON(), nullable=False),
        sa.Column("domain", sa.String(length=80), nullable=False),
        sa.Column("concept_class", sa.String(length=120), nullable=True),
        sa.Column("standard_status", sa.String(length=40), nullable=False),
        sa.Column("omop_concept_id", sa.Integer(), nullable=True),
        sa.Column("valid_start_date", sa.Date(), nullable=True),
        sa.Column("valid_end_date", sa.Date(), nullable=True),
        sa.Column("invalid_reason", sa.String(length=80), nullable=True),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["release_id"],
            ["terminology_releases.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("release_id", "source_code"),
    )
    op.create_index(
        op.f("ix_terminology_concepts_domain"), "terminology_concepts", ["domain"], unique=False
    )
    op.create_index(
        op.f("ix_terminology_concepts_institution_id"),
        "terminology_concepts",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_concepts_invalid_reason"),
        "terminology_concepts",
        ["invalid_reason"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_concepts_normalized_display"),
        "terminology_concepts",
        ["normalized_display"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_concepts_omop_concept_id"),
        "terminology_concepts",
        ["omop_concept_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_concepts_release_id"),
        "terminology_concepts",
        ["release_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_concepts_source_code"),
        "terminology_concepts",
        ["source_code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_concepts_source_system"),
        "terminology_concepts",
        ["source_system"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_concepts_standard_status"),
        "terminology_concepts",
        ["standard_status"],
        unique=False,
    )
    op.create_table(
        "terminology_import_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("release_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("artifact_name", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("inserted_count", sa.Integer(), nullable=False),
        sa.Column("updated_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        sa.Column("rejected_count", sa.Integer(), nullable=False),
        sa.Column("error_summary", sa.JSON(), nullable=False),
        sa.Column("imported_by_user_id", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["imported_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["release_id"],
            ["terminology_releases.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_terminology_import_runs_input_hash"),
        "terminology_import_runs",
        ["input_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_import_runs_institution_id"),
        "terminology_import_runs",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_import_runs_release_id"),
        "terminology_import_runs",
        ["release_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_import_runs_status"),
        "terminology_import_runs",
        ["status"],
        unique=False,
    )
    op.create_table(
        "webhook_deliveries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("webhook_id", sa.Integer(), nullable=False),
        sa.Column("message_id", sa.String(length=40), nullable=False),
        sa.Column("event", sa.String(length=40), nullable=False),
        sa.Column("subject", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("response_code", sa.Integer(), nullable=True),
        sa.Column("problem", sa.String(length=40), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["webhook_id"],
            ["webhooks.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_id"),
    )
    op.create_index(
        "ix_webhook_deliveries_due",
        "webhook_deliveries",
        ["status", "next_attempt_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_webhook_deliveries_institution_id"),
        "webhook_deliveries",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_webhook_deliveries_webhook_id"), "webhook_deliveries", ["webhook_id"], unique=False
    )
    op.create_table(
        "clinical_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("encounter_id", sa.Integer(), nullable=True),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("template_version_id", sa.Integer(), nullable=False),
        sa.Column("record_class", sa.String(length=20), nullable=False),
        sa.Column("author_user_id", sa.Integer(), nullable=False),
        sa.Column("custodian_user_id", sa.Integer(), nullable=False),
        sa.Column("author_name", sa.String(length=160), nullable=False),
        sa.Column("author_profession", sa.String(length=40), nullable=False),
        sa.Column("author_credential", sa.String(length=160), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("absences", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=True),
        sa.CheckConstraint(
            "(status = 'signed') = (signed_at IS NOT NULL AND content_sha256 IS NOT NULL)",
            name="ck_clinical_record_signature",
        ),
        sa.CheckConstraint(
            "record_class IN ('chart', 'restricted')", name="ck_clinical_record_class"
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'signed', 'discarded')", name="ck_clinical_record_status"
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["custodian_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["encounter_id"],
            ["clinic_encounters.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["record_templates.id"],
        ),
        sa.ForeignKeyConstraint(
            ["template_version_id"],
            ["record_template_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinical_records_custodian_user_id"),
        "clinical_records",
        ["custodian_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinical_records_encounter_id"), "clinical_records", ["encounter_id"], unique=False
    )
    op.create_index(
        "ix_clinical_records_patient",
        "clinical_records",
        ["institution_id", "patient_id"],
        unique=False,
    )
    op.create_index(
        "uq_clinical_record_open_draft",
        "clinical_records",
        ["encounter_id", "template_id", "author_user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'draft' AND encounter_id IS NOT NULL"),
        sqlite_where=sa.text("status = 'draft' AND encounter_id IS NOT NULL"),
    )
    op.create_table(
        "clinical_source_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("record_type", sa.String(length=80), nullable=False),
        sa.Column("source_payload", sa.JSON(), nullable=False),
        sa.Column("mapped_payload", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("accepted_by_user", sa.Boolean(), nullable=False),
        sa.Column("rejected_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["clinical_import_batches.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinical_source_records_batch_id"),
        "clinical_source_records",
        ["batch_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinical_source_records_id"), "clinical_source_records", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_clinical_source_records_record_type"),
        "clinical_source_records",
        ["record_type"],
        unique=False,
    )
    op.create_table(
        "cohort_criteria",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("cohort_version_id", sa.String(length=36), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("group_type", sa.String(length=20), nullable=False),
        sa.Column("criterion", sa.String(length=60), nullable=False),
        sa.Column("operator", sa.String(length=20), nullable=True),
        sa.Column("field", sa.String(length=80), nullable=True),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("concept_set_version_id", sa.String(length=36), nullable=True),
        sa.Column("window", sa.JSON(), nullable=False),
        sa.Column("criterion_hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["cohort_version_id"],
            ["cohort_definition_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["concept_set_version_id"],
            ["concept_set_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("cohort_version_id", "sequence"),
    )
    op.create_index(
        op.f("ix_cohort_criteria_cohort_version_id"),
        "cohort_criteria",
        ["cohort_version_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cohort_criteria_concept_set_version_id"),
        "cohort_criteria",
        ["concept_set_version_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cohort_criteria_criterion"), "cohort_criteria", ["criterion"], unique=False
    )
    op.create_table(
        "cohort_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("cohort_version_id", sa.String(length=36), nullable=False),
        sa.Column("protocol_version_id", sa.String(length=36), nullable=True),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("data_snapshot_marker", sa.String(length=160), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executed_by_user_id", sa.Integer(), nullable=False),
        sa.Column("definition_hash", sa.String(length=64), nullable=False),
        sa.Column("source_version_refs", sa.JSON(), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column("attrition", sa.JSON(), nullable=False),
        sa.Column("analytics", sa.JSON(), nullable=False),
        sa.Column("engine_version", sa.String(length=80), nullable=False),
        sa.Column("prescripta_version", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("run_hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["cohort_version_id"],
            ["cohort_definition_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["executed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["protocol_version_id"],
            ["study_protocol_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_cohort_runs_cohort_version_id"), "cohort_runs", ["cohort_version_id"], unique=False
    )
    op.create_index(
        op.f("ix_cohort_runs_definition_hash"), "cohort_runs", ["definition_hash"], unique=False
    )
    op.create_index(
        op.f("ix_cohort_runs_institution_id"), "cohort_runs", ["institution_id"], unique=False
    )
    op.create_index(
        op.f("ix_cohort_runs_protocol_version_id"),
        "cohort_runs",
        ["protocol_version_id"],
        unique=False,
    )
    op.create_index(op.f("ix_cohort_runs_run_hash"), "cohort_runs", ["run_hash"], unique=False)
    op.create_index(op.f("ix_cohort_runs_status"), "cohort_runs", ["status"], unique=False)
    op.create_index(op.f("ix_cohort_runs_study_id"), "cohort_runs", ["study_id"], unique=False)
    op.create_table(
        "finance_package_uses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("package_id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["clinic_appointments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["package_id"],
            ["finance_packages.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_finance_package_uses_package_id"),
        "finance_package_uses",
        ["package_id"],
        unique=False,
    )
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
        sa.Column("account", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("amount <> 0", name="ck_finance_posting_amount"),
        sa.ForeignKeyConstraint(
            ["entry_id"],
            ["finance_entries.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entry_id", "account"),
    )
    op.create_table(
        "finance_statement_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("line_sha256", sa.String(length=64), nullable=False),
        sa.Column("account", sa.String(length=60), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column("entry_id", sa.Integer(), nullable=True),
        sa.Column("ignored_reason", sa.String(length=200), nullable=True),
        sa.Column("decided_by_user_id", sa.Integer(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount <> 0", name="ck_finance_statement_amount"),
        sa.CheckConstraint(
            "entry_id IS NULL OR ignored_reason IS NULL", name="ck_finance_statement_outcome"
        ),
        sa.ForeignKeyConstraint(
            ["decided_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["entry_id"],
            ["finance_entries.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entry_id"),
        sa.UniqueConstraint("institution_id", "line_sha256"),
    )
    op.create_index(
        op.f("ix_finance_statement_lines_institution_id"),
        "finance_statement_lines",
        ["institution_id"],
        unique=False,
    )
    op.create_table(
        "integration_audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("batch_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("source_system", sa.String(length=120), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["clinical_import_batches.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_integration_audit_logs_action"), "integration_audit_logs", ["action"], unique=False
    )
    op.create_index(
        op.f("ix_integration_audit_logs_id"), "integration_audit_logs", ["id"], unique=False
    )
    op.create_table(
        "medication_formulation_reviews",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("intervention_id", sa.Integer(), nullable=True),
        sa.Column("reconciliation_item_id", sa.Integer(), nullable=True),
        sa.Column("reviewer_user_id", sa.Integer(), nullable=False),
        sa.Column("dose_input", sa.JSON(), nullable=False),
        sa.Column("formulation", sa.String(length=160), nullable=False),
        sa.Column("concentration", sa.String(length=120), nullable=False),
        sa.Column("rounding_policy", sa.String(length=80), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["intervention_id"],
            ["pharmacy_interventions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reconciliation_item_id"],
            ["medication_reconciliation_items.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_medication_formulation_reviews_institution_id"),
        "medication_formulation_reviews",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_formulation_reviews_intervention_id"),
        "medication_formulation_reviews",
        ["intervention_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_formulation_reviews_reconciliation_item_id"),
        "medication_formulation_reviews",
        ["reconciliation_item_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_formulation_reviews_status"),
        "medication_formulation_reviews",
        ["status"],
        unique=False,
    )
    op.create_table(
        "message_receipts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("event_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["outbound_messages.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "event_sha256"),
    )
    op.create_index(
        op.f("ix_message_receipts_message_id"), "message_receipts", ["message_id"], unique=False
    )
    op.create_table(
        "pharmacy_intervention_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("intervention_id", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=60), nullable=False),
        sa.Column("from_status", sa.String(length=40), nullable=True),
        sa.Column("to_status", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["intervention_id"],
            ["pharmacy_interventions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("intervention_id", "version"),
    )
    op.create_index(
        op.f("ix_pharmacy_intervention_events_event_type"),
        "pharmacy_intervention_events",
        ["event_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_pharmacy_intervention_events_intervention_id"),
        "pharmacy_intervention_events",
        ["intervention_id"],
        unique=False,
    )
    op.create_table(
        "terminology_mappings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("mapping_family_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("source_concept_id", sa.String(length=36), nullable=False),
        sa.Column("target_concept_id", sa.String(length=36), nullable=False),
        sa.Column("relationship_type", sa.String(length=80), nullable=False),
        sa.Column("mapping_method", sa.String(length=80), nullable=False),
        sa.Column("domain_expectation", sa.String(length=80), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("mapping_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("authored_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("supersedes_mapping_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["authored_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_concept_id"],
            ["terminology_concepts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["supersedes_mapping_id"],
            ["terminology_mappings.id"],
        ),
        sa.ForeignKeyConstraint(
            ["target_concept_id"],
            ["terminology_concepts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mapping_family_id", "version"),
    )
    op.create_index(
        op.f("ix_terminology_mappings_institution_id"),
        "terminology_mappings",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_mappings_mapping_family_id"),
        "terminology_mappings",
        ["mapping_family_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_mappings_mapping_hash"),
        "terminology_mappings",
        ["mapping_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_mappings_relationship_type"),
        "terminology_mappings",
        ["relationship_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_mappings_source_concept_id"),
        "terminology_mappings",
        ["source_concept_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_mappings_status"), "terminology_mappings", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_terminology_mappings_supersedes_mapping_id"),
        "terminology_mappings",
        ["supersedes_mapping_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_terminology_mappings_target_concept_id"),
        "terminology_mappings",
        ["target_concept_id"],
        unique=False,
    )
    op.create_table(
        "clinical_reconciliation_decisions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("source_record_id", sa.Integer(), nullable=True),
        sa.Column("item_id", sa.String(length=160), nullable=False),
        sa.Column("record_type", sa.String(length=80), nullable=False),
        sa.Column("field_path", sa.String(length=160), nullable=False),
        sa.Column("current_value", sa.JSON(), nullable=False),
        sa.Column("imported_value", sa.JSON(), nullable=False),
        sa.Column("source_system", sa.String(length=120), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("badge", sa.String(length=40), nullable=False),
        sa.Column("suggestion", sa.String(length=80), nullable=False),
        sa.Column("decision", sa.String(length=40), nullable=True),
        sa.Column("reviewed_by", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("justification", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["clinical_import_batches.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_record_id"],
            ["clinical_source_records.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinical_reconciliation_decisions_batch_id"),
        "clinical_reconciliation_decisions",
        ["batch_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinical_reconciliation_decisions_id"),
        "clinical_reconciliation_decisions",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinical_reconciliation_decisions_item_id"),
        "clinical_reconciliation_decisions",
        ["item_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinical_reconciliation_decisions_record_type"),
        "clinical_reconciliation_decisions",
        ["record_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_clinical_reconciliation_decisions_source_record_id"),
        "clinical_reconciliation_decisions",
        ["source_record_id"],
        unique=False,
    )
    op.create_table(
        "clinical_record_addenda",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("record_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("field_key", sa.String(length=60), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("author_user_id", sa.Integer(), nullable=False),
        sa.Column("author_name", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.CheckConstraint(
            "kind IN ('addendum', 'correction')", name="ck_clinical_record_addendum"
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["record_id"],
            ["clinical_records.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_clinical_record_addenda_record_id"),
        "clinical_record_addenda",
        ["record_id"],
        unique=False,
    )
    op.create_table(
        "clinical_record_attachments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("record_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["patient_clinical_documents.id"],
        ),
        sa.ForeignKeyConstraint(
            ["record_id"],
            ["clinical_records.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("record_id", "document_id"),
    )
    op.create_table(
        "cohort_run_steps",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("cohort_run_id", sa.String(length=36), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("criterion", sa.JSON(), nullable=False),
        sa.Column("label", sa.String(length=240), nullable=False),
        sa.Column("before_count", sa.Integer(), nullable=False),
        sa.Column("excluded_count", sa.Integer(), nullable=False),
        sa.Column("after_count", sa.Integer(), nullable=False),
        sa.Column("criterion_hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["cohort_run_id"],
            ["cohort_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("cohort_run_id", "sequence"),
    )
    op.create_index(
        op.f("ix_cohort_run_steps_cohort_run_id"),
        "cohort_run_steps",
        ["cohort_run_id"],
        unique=False,
    )
    op.create_table(
        "data_quality_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=True),
        sa.Column("cohort_run_id", sa.String(length=36), nullable=True),
        sa.Column("data_snapshot_marker", sa.String(length=160), nullable=True),
        sa.Column("data_snapshot_hash", sa.String(length=64), nullable=True),
        sa.Column("terminology_snapshot", sa.JSON(), nullable=False),
        sa.Column("ruleset_version", sa.String(length=80), nullable=False),
        sa.Column("scope_status", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("executed_by_user_id", sa.Integer(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["cohort_run_id"],
            ["cohort_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["executed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_data_quality_runs_cohort_run_id"),
        "data_quality_runs",
        ["cohort_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_quality_runs_content_hash"),
        "data_quality_runs",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_quality_runs_data_snapshot_hash"),
        "data_quality_runs",
        ["data_snapshot_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_quality_runs_data_snapshot_marker"),
        "data_quality_runs",
        ["data_snapshot_marker"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_quality_runs_institution_id"),
        "data_quality_runs",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_quality_runs_scope_status"),
        "data_quality_runs",
        ["scope_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_quality_runs_status"), "data_quality_runs", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_data_quality_runs_study_id"), "data_quality_runs", ["study_id"], unique=False
    )
    op.create_table(
        "finance_payout_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bill_id", sa.Integer(), nullable=False),
        sa.Column("line_id", sa.Integer(), nullable=False),
        sa.Column("use_id", sa.Integer(), nullable=True),
        sa.Column("base_amount", sa.BigInteger(), nullable=False),
        sa.Column("percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["bill_id"],
            ["finance_bills.id"],
        ),
        sa.ForeignKeyConstraint(
            ["line_id"],
            ["finance_charge_lines.id"],
        ),
        sa.ForeignKeyConstraint(
            ["use_id"],
            ["finance_package_uses.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_finance_payout_items_bill", "finance_payout_items", ["bill_id"], unique=False
    )
    op.create_index(
        "ix_finance_payout_items_line", "finance_payout_items", ["line_id"], unique=False
    )
    op.create_table(
        "omop_etl_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=True),
        sa.Column("cohort_run_id", sa.String(length=36), nullable=True),
        sa.Column("source_classification", sa.String(length=80), nullable=False),
        sa.Column("synthetic_only", sa.Boolean(), nullable=False),
        sa.Column("source_snapshot_marker", sa.String(length=160), nullable=False),
        sa.Column("source_snapshot_hash", sa.String(length=64), nullable=False),
        sa.Column("source_schema_version", sa.String(length=80), nullable=False),
        sa.Column("adapter_version", sa.String(length=80), nullable=False),
        sa.Column("cdm_version", sa.String(length=20), nullable=False),
        sa.Column("terminology_release_ids", sa.JSON(), nullable=False),
        sa.Column("mapping_hashes", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("export_files", sa.JSON(), nullable=False),
        sa.Column("export_hash", sa.String(length=64), nullable=False),
        sa.Column("executed_by_user_id", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["cohort_run_id"],
            ["cohort_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["executed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_omop_etl_runs_cohort_run_id"), "omop_etl_runs", ["cohort_run_id"], unique=False
    )
    op.create_index(
        op.f("ix_omop_etl_runs_export_hash"), "omop_etl_runs", ["export_hash"], unique=False
    )
    op.create_index(
        op.f("ix_omop_etl_runs_institution_id"), "omop_etl_runs", ["institution_id"], unique=False
    )
    op.create_index(op.f("ix_omop_etl_runs_status"), "omop_etl_runs", ["status"], unique=False)
    op.create_index(op.f("ix_omop_etl_runs_study_id"), "omop_etl_runs", ["study_id"], unique=False)
    op.create_table(
        "portal_shares",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=True),
        sa.Column("record_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("with_representatives", sa.Boolean(), nullable=False),
        sa.Column("shared_by_user_id", sa.Integer(), nullable=False),
        sa.Column("shared_by_name", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "(kind = 'document' AND document_id IS NOT NULL AND record_id IS NULL AND text "
            "IS NULL) OR (kind = 'record' AND record_id IS NOT NULL AND document_id IS "
            "NULL AND text IS NULL) OR (kind = 'guidance' AND text IS NOT NULL AND "
            "document_id IS NULL AND record_id IS NULL)",
            name="ck_portal_share_content",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["patient_clinical_documents.id"],
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
        ),
        sa.ForeignKeyConstraint(
            ["record_id"],
            ["clinical_records.id"],
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["shared_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_portal_shares_institution_id"), "portal_shares", ["institution_id"], unique=False
    )
    op.create_index(
        op.f("ix_portal_shares_patient_id"), "portal_shares", ["patient_id"], unique=False
    )
    op.create_index(
        "uq_portal_share_document",
        "portal_shares",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
        sqlite_where=sa.text("revoked_at IS NULL"),
    )
    op.create_index(
        "uq_portal_share_record",
        "portal_shares",
        ["record_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
        sqlite_where=sa.text("revoked_at IS NULL"),
    )
    op.create_table(
        "research_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("cohort_run_id", sa.String(length=36), nullable=False),
        sa.Column("snapshot_type", sa.String(length=60), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("snapshot_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["cohort_run_id"],
            ["cohort_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_research_snapshots_cohort_run_id"),
        "research_snapshots",
        ["cohort_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_snapshots_snapshot_hash"),
        "research_snapshots",
        ["snapshot_hash"],
        unique=False,
    )
    op.create_table(
        "analysis_plans",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("cohort_run_id", sa.String(length=36), nullable=True),
        sa.Column("comparator_cohort_run_id", sa.String(length=36), nullable=True),
        sa.Column("data_quality_run_id", sa.String(length=36), nullable=True),
        sa.Column("objectives", sa.JSON(), nullable=False),
        sa.Column("variables", sa.JSON(), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("descriptive_metrics", sa.JSON(), nullable=False),
        sa.Column("subgroup_definitions", sa.JSON(), nullable=False),
        sa.Column("missing_data_approach", sa.Text(), nullable=False),
        sa.Column("methods", sa.JSON(), nullable=False),
        sa.Column("planned_outputs", sa.JSON(), nullable=False),
        sa.Column("output_specification", sa.JSON(), nullable=False),
        sa.Column("source_refs", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("exact_reference_set", sa.JSON(), nullable=False),
        sa.Column("method_configuration", sa.JSON(), nullable=False),
        sa.Column("causal_assumptions", sa.JSON(), nullable=False),
        sa.Column("definition_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("authored_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["authored_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["cohort_run_id"],
            ["cohort_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["comparator_cohort_run_id"],
            ["cohort_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["data_quality_run_id"],
            ["data_quality_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("study_id", "version"),
    )
    op.create_index(
        op.f("ix_analysis_plans_cohort_run_id"), "analysis_plans", ["cohort_run_id"], unique=False
    )
    op.create_index(
        op.f("ix_analysis_plans_comparator_cohort_run_id"),
        "analysis_plans",
        ["comparator_cohort_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_analysis_plans_data_quality_run_id"),
        "analysis_plans",
        ["data_quality_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_analysis_plans_institution_id"), "analysis_plans", ["institution_id"], unique=False
    )
    op.create_index(
        op.f("ix_analysis_plans_study_id"), "analysis_plans", ["study_id"], unique=False
    )
    op.create_table(
        "data_quality_findings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=True),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("rule", sa.String(length=100), nullable=False),
        sa.Column("severity", sa.String(length=30), nullable=False),
        sa.Column("resource_type", sa.String(length=60), nullable=False),
        sa.Column("resource_id", sa.String(length=100), nullable=False),
        sa.Column("field", sa.String(length=100), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("source", sa.String(length=160), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("resolution", sa.String(length=500), nullable=True),
        sa.Column("resolved_by_user_id", sa.Integer(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["resolved_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["data_quality_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "rule", "resource_type", "resource_id", "field"),
    )
    op.create_index(
        op.f("ix_data_quality_findings_institution_id"),
        "data_quality_findings",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_quality_findings_resource_type"),
        "data_quality_findings",
        ["resource_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_quality_findings_rule"), "data_quality_findings", ["rule"], unique=False
    )
    op.create_index(
        op.f("ix_data_quality_findings_run_id"), "data_quality_findings", ["run_id"], unique=False
    )
    op.create_index(
        op.f("ix_data_quality_findings_severity"),
        "data_quality_findings",
        ["severity"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_quality_findings_status"), "data_quality_findings", ["status"], unique=False
    )
    op.create_table(
        "analysis_plan_outcomes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("analysis_plan_id", sa.String(length=36), nullable=False),
        sa.Column("outcome_version_id", sa.String(length=36), nullable=False),
        sa.Column("outcome_logical_name", sa.String(length=220), nullable=False),
        sa.Column("outcome_version", sa.Integer(), nullable=False),
        sa.Column("outcome_hash", sa.String(length=64), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("terminology_refs", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["analysis_plan_id"],
            ["analysis_plans.id"],
        ),
        sa.ForeignKeyConstraint(
            ["outcome_version_id"],
            ["outcome_definitions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("analysis_plan_id", "outcome_version_id"),
    )
    op.create_index(
        op.f("ix_analysis_plan_outcomes_analysis_plan_id"),
        "analysis_plan_outcomes",
        ["analysis_plan_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_analysis_plan_outcomes_outcome_version_id"),
        "analysis_plan_outcomes",
        ["outcome_version_id"],
        unique=False,
    )
    op.create_table(
        "research_analysis_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("analysis_plan_id", sa.String(length=36), nullable=False),
        sa.Column("cohort_run_id", sa.String(length=36), nullable=False),
        sa.Column("data_quality_run_id", sa.String(length=36), nullable=True),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("data_snapshot_marker", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("executed_by_user_id", sa.Integer(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["analysis_plan_id"],
            ["analysis_plans.id"],
        ),
        sa.ForeignKeyConstraint(
            ["cohort_run_id"],
            ["cohort_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["data_quality_run_id"],
            ["data_quality_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["executed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_research_analysis_runs_analysis_plan_id"),
        "research_analysis_runs",
        ["analysis_plan_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_analysis_runs_cohort_run_id"),
        "research_analysis_runs",
        ["cohort_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_analysis_runs_content_hash"),
        "research_analysis_runs",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_analysis_runs_data_quality_run_id"),
        "research_analysis_runs",
        ["data_quality_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_analysis_runs_institution_id"),
        "research_analysis_runs",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_analysis_runs_status"), "research_analysis_runs", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_research_analysis_runs_study_id"),
        "research_analysis_runs",
        ["study_id"],
        unique=False,
    )
    op.create_table(
        "research_comparison_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("analysis_plan_id", sa.String(length=36), nullable=True),
        sa.Column("exposed_cohort_run_id", sa.String(length=36), nullable=False),
        sa.Column("comparator_cohort_run_id", sa.String(length=36), nullable=False),
        sa.Column("data_quality_run_id", sa.String(length=36), nullable=False),
        sa.Column("dataset_snapshot_marker", sa.String(length=160), nullable=False),
        sa.Column("exact_references", sa.JSON(), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("diagnostics", sa.JSON(), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("exposed_n", sa.Integer(), nullable=False),
        sa.Column("comparator_n", sa.Integer(), nullable=False),
        sa.Column("exposed_events", sa.Integer(), nullable=True),
        sa.Column("comparator_events", sa.Integer(), nullable=True),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("synthetic_only", sa.Boolean(), nullable=False),
        sa.Column("executed_by_user_id", sa.Integer(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["analysis_plan_id"],
            ["analysis_plans.id"],
        ),
        sa.ForeignKeyConstraint(
            ["comparator_cohort_run_id"],
            ["cohort_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["data_quality_run_id"],
            ["data_quality_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["executed_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["exposed_cohort_run_id"],
            ["cohort_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_research_comparison_runs_analysis_plan_id"),
        "research_comparison_runs",
        ["analysis_plan_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_comparison_runs_comparator_cohort_run_id"),
        "research_comparison_runs",
        ["comparator_cohort_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_comparison_runs_content_hash"),
        "research_comparison_runs",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_comparison_runs_data_quality_run_id"),
        "research_comparison_runs",
        ["data_quality_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_comparison_runs_dataset_snapshot_marker"),
        "research_comparison_runs",
        ["dataset_snapshot_marker"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_comparison_runs_exposed_cohort_run_id"),
        "research_comparison_runs",
        ["exposed_cohort_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_comparison_runs_input_hash"),
        "research_comparison_runs",
        ["input_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_comparison_runs_institution_id"),
        "research_comparison_runs",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_comparison_runs_status"),
        "research_comparison_runs",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_comparison_runs_study_id"),
        "research_comparison_runs",
        ["study_id"],
        unique=False,
    )
    op.create_table(
        "analysis_run_outcomes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("analysis_run_id", sa.String(length=36), nullable=False),
        sa.Column("outcome_version_id", sa.String(length=36), nullable=False),
        sa.Column("outcome_logical_name", sa.String(length=220), nullable=False),
        sa.Column("outcome_version", sa.Integer(), nullable=False),
        sa.Column("outcome_hash", sa.String(length=64), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("terminology_refs", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["analysis_run_id"],
            ["research_analysis_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["outcome_version_id"],
            ["outcome_definitions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("analysis_run_id", "outcome_version_id"),
    )
    op.create_index(
        op.f("ix_analysis_run_outcomes_analysis_run_id"),
        "analysis_run_outcomes",
        ["analysis_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_analysis_run_outcomes_outcome_version_id"),
        "analysis_run_outcomes",
        ["outcome_version_id"],
        unique=False,
    )
    op.create_table(
        "research_packages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("study_id", sa.String(length=36), nullable=False),
        sa.Column("analysis_run_id", sa.String(length=36), nullable=True),
        sa.Column("comparison_run_id", sa.String(length=36), nullable=True),
        sa.Column("institution_id", sa.String(length=100), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("files", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("aggregate_only", sa.Boolean(), nullable=False),
        sa.Column("exported_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["analysis_run_id"],
            ["research_analysis_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["comparison_run_id"],
            ["research_comparison_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["exported_by_user_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["study_id"],
            ["research_studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("analysis_run_id", "content_hash"),
        sa.UniqueConstraint("comparison_run_id", "content_hash"),
    )
    op.create_index(
        op.f("ix_research_packages_analysis_run_id"),
        "research_packages",
        ["analysis_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_packages_comparison_run_id"),
        "research_packages",
        ["comparison_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_packages_content_hash"),
        "research_packages",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_packages_institution_id"),
        "research_packages",
        ["institution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_research_packages_study_id"), "research_packages", ["study_id"], unique=False
    )
    op.execute(CREATE_VIEW)
    if op.get_bind().dialect.name == "postgresql":
        for statement in (*_one_appointment_at_a_time(), *protect()):
            op.execute(statement)


def downgrade() -> None:
    op.execute(f"DROP VIEW {VIEW}")
    if op.get_bind().dialect.name == "postgresql":
        # Uma política que consulta outra tabela impede que ela seja apagada.
        for table, _using, _check in _rules():
            op.execute(f"DROP POLICY {POLICY} ON {table}")
    for table in reversed(TABLES):
        op.drop_table(table)
