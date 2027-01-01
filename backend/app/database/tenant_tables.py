"""De quem é cada tabela. Usado para exportar e apagar uma organização e para testar as políticas.

Tabela nova precisa entrar aqui ou ter `institution_id` obrigatório; `test_tenant_tables.py` falha
se alguma ficar sem classificação ou diferente das políticas da migração.
"""

from __future__ import annotations

from sqlalchemy import ColumnElement, Table, or_, select

from app.database import (  # noqa: F401  (registra as tabelas)
    billing_models,
    clinic_models,
    connection_models,
    finance_models,
    message_models,
    portal_models,
    record_models,
    stock_models,
    webhook_models,
)
from app.database.models import Base

TABLES = Base.metadata.tables

# Coluna que aponta para o registro de origem, que é quem tem dono.
BY_PARENT: dict[str, tuple[str, str]] = {
    "analysis_plan_outcomes": ("analysis_plan_id", "analysis_plans"),
    "analysis_run_outcomes": ("analysis_run_id", "research_analysis_runs"),
    "cds_idempotency": ("user_id", "users"),
    "clinic_appointment_events": ("appointment_id", "clinic_appointments"),
    "clinic_idempotency": ("user_id", "users"),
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
    "emergency_protocol_runs": ("user_id", "users"),
    "finance_charge_lines": ("charge_id", "finance_charges"),
    "finance_package_uses": ("package_id", "finance_packages"),
    "finance_payout_items": ("bill_id", "finance_bills"),
    "finance_postings": ("entry_id", "finance_entries"),
    "medication_reconciliation_items": ("reconciliation_id", "medication_reconciliations"),
    "patient_clinical_documents": ("patient_id", "patients"),
    "patient_document_extractions": ("patient_id", "patients"),
    "patient_functional_profiles": ("patient_id", "patients"),
    "patient_identifiers": ("patient_id", "patients"),
    "patient_medication_history": ("patient_id", "patients"),
    "pharmacy_intervention_events": ("intervention_id", "pharmacy_interventions"),
    "prescription_audits": ("user_id", "users"),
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
    "stock_lots": ("item_id", "stock_items"),
    "research_snapshots": ("cohort_run_id", "cohort_runs"),
}
# Coluna própria, nula em registro antigo sem dono conhecido e em medicamento do catálogo comum.
OPTIONAL_OWNER = frozenset({"audit_events", "consent_records", "generated_reports", "medications"})
# Tratadas à parte: o cadastro da organização e o registro de integração com dois donos possíveis.
SPECIAL = frozenset({"institutions", "integration_audit_logs"})
# Pertencem à pessoa que entra, que pode ter vínculo com outras organizações.
IDENTITY = frozenset(
    {"identities", "identity_logins", "identity_tokens", "mfa_recovery_codes"}
)
# Conteúdo de referência, igual para todas as organizações. Só quem opera a instalação grava.
SHARED = frozenset(
    {
        "active_ingredients",
        "billing_prices",
        "clinical_vocabulary",
        "dcb_entries",
        "dcb_releases",
        "drug_products",
        "emergency_protocol_versions",
        "medication_counseling_summaries",
        "medication_knowledge_curation_queue",
        "medication_knowledge_sources",
        "specialties",
    }
)
# O que uma clínica usa do comum. Vai inteiro para outra instalação: só o citado deixaria a nova sem
# reconhecer quase nenhum medicamento.
CATALOG = SHARED - {"billing_prices", "medication_knowledge_curation_queue"} | {"medications"}
# Funcionamento da instalação. `revoked_access_tokens` fica sem política de propósito: uma linha
# escondida faria uma sessão encerrada parecer válida.
PLATFORM = frozenset(
    {
        "ai_configuration_audit_logs",
        "ai_provider_credentials",
        "ai_provider_model_cache",
        "ai_provider_runtime_states",
        "ai_provider_settings",
        "billing_events",
        "billing_simulated",
        "login_throttles",
        "revoked_access_tokens",
    }
)


def owned_by_identity() -> list[Table]:
    """O que é da conta da pessoa, e não do vínculo dela com uma organização."""

    return [table for table in TABLES.values() if table.name in IDENTITY - {"identities"}]


def owned_tables() -> list[Table]:
    """Tabelas de uma organização, das independentes para as dependentes."""

    outside = SHARED | PLATFORM | IDENTITY | {"institutions"}
    return [table for table in Base.metadata.sorted_tables if table.name not in outside]


def belongs_to(table: Table, institution_id: str) -> ColumnElement[bool]:
    """Filtro que não depende do banco: vale no SQLite e para o dono das tabelas."""

    if table.name == "integration_audit_logs":
        return or_(
            *(
                table.c[column].in_(
                    select(TABLES[parent].c.id).where(
                        TABLES[parent].c.institution_id == institution_id
                    )
                )
                for column, parent in (("patient_id", "patients"), ("user_id", "users"))
            )
        )
    if table.name in BY_PARENT:
        column, parent = BY_PARENT[table.name]
        origin = TABLES[parent]
        return table.c[column].in_(select(origin.c.id).where(belongs_to(origin, institution_id)))
    return table.c.institution_id == institution_id
