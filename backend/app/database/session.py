import json
from collections.abc import Generator, Iterable
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Connection, Engine, create_engine, event, inspect, text
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.core.config import is_local_environment, settings


def build_engine(url: str) -> Engine:
    """No SQLite, transações explícitas: o driver padrão confirma ao liberar um savepoint."""

    if not url.startswith("sqlite"):
        return create_engine(url)
    built = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(built, "connect")
    def manual_transactions(dbapi_connection, _record) -> None:
        dbapi_connection.isolation_level = None

    @event.listens_for(built, "begin")
    def begin(connection: Connection) -> None:
        mode = connection.get_execution_options().get("sqlite_begin", "DEFERRED")
        connection.exec_driver_sql(f"BEGIN {mode}")

    return built


engine = build_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def reserve_sqlite_writer(db: Session, method: str) -> None:
    """Enfileira pedidos que podem gravar: no SQLite, `FOR UPDATE` não trava nada.

    Sem isto, duas reservas simultâneas leem o mesmo horário livre e ambas gravam.
    """

    if db.get_bind().dialect.name == "sqlite" and method not in {"GET", "HEAD", "OPTIONS"}:
        db.connection(execution_options={"sqlite_begin": "IMMEDIATE"})


def get_db(request: Request) -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        reserve_sqlite_writer(db, request.method)
        yield db
        db.commit()
    except Exception:
        finish_denied_request(db)
        raise
    finally:
        db.close()


# `function`: confirma a gravação antes de responder. No padrão do FastAPI a resposta sai primeiro,
# e quem recebeu "deu certo" poderia nunca saber que o banco recusou.
DbSession = Annotated[Session, Depends(get_db, scope="function")]


def finish_denied_request(db: Session) -> bool:
    """Persiste somente auditorias de negação quando a UoW segue imaculada.

    A função nunca confirma objetos clínicos pendentes. Se qualquer objeto
    diferente do evento de negação estiver novo, alterado ou removido, toda a
    unidade de trabalho é revertida.
    """

    pending = list(db.new)
    only_denials = bool(pending) and all(
        getattr(item, "action", None) == "authorization.denied"
        and getattr(item, "resource_type", None)
        for item in pending
    )
    if only_denials and not db.dirty and not db.deleted:
        # Grava em outra transação: no SQLite, dois pedidos que já leram e agora vão gravar travam
        # um ao outro, e um deles responderia erro 500 no lugar da recusa.
        for item in pending:
            db.expunge(item)
        db.rollback()
        reserve_sqlite_writer(db, "POST")
        db.add_all(pending)
        db.commit()
        db.info.pop("authorization_denials", None)
        return True
    db.rollback()
    db.info.pop("authorization_denials", None)
    return False


def init_db() -> None:
    from app.database import tenant_tables  # noqa: F401  (registra todas as tabelas)

    if not is_local_environment(settings.environment):
        _verify_migration_head()
        return
    before = set(inspect(engine).get_table_names())
    Base.metadata.create_all(bind=engine)
    if settings.database_url.startswith("sqlite"):
        _ensure_sqlite_v04_columns()
        if "users" in before and "finance_settings" not in before:
            with engine.begin() as connection:
                _grant_sqlite(connection, _FINANCE_GRANTS)


@lru_cache
def expected_revision() -> str | None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    backend = Path(__file__).parents[2]
    config = Config(str(backend / "alembic.ini"))
    # O caminho em alembic.ini é relativo ao diretório de execução.
    config.set_main_option("script_location", str(backend / "migrations").replace("%", "%%"))
    return ScriptDirectory.from_config(config).get_current_head()


def current_revision(connection: Connection) -> str | None:
    from alembic.runtime.migration import MigrationContext

    return MigrationContext.configure(connection).get_current_revision()


def _verify_migration_head() -> None:
    expected = expected_revision()
    with engine.connect() as connection:
        current = current_revision(connection)
    if current != expected:
        raise RuntimeError(
            f"Schema não migrado: revisão atual={current!r}, revisão esperada={expected!r}."
        )


def _ensure_sqlite_v04_columns() -> None:
    column_specs = {
        "patients": {
            "institution_id": "VARCHAR(100) NOT NULL DEFAULT 'demo'",
            "created_by_user_id": "INTEGER",
            "phone": "VARCHAR(80)",
            "email": "VARCHAR(220)",
            "mother_name": "VARCHAR(160)",
            "renal_condition": "VARCHAR(120)",
            "hepatic_condition": "VARCHAR(120)",
            "cardiac_condition": "VARCHAR(120)",
            "gastrointestinal_history": "VARCHAR(160)",
            "hypertension": "BOOLEAN",
            "diabetes": "BOOLEAN",
            "confirmed_absent": "JSON NOT NULL DEFAULT '[]'",
            "pregnancy_or_lactation": "BOOLEAN",
            "mental_health_factors": "JSON DEFAULT '[]'",
            "reproductive_gynecologic_factors": "JSON DEFAULT '[]'",
            "adverse_reactions": "JSON DEFAULT '[]'",
            "clinical_notes": "TEXT",
            "clinical_profile_reviewed_at": "DATETIME",
            "clinical_profile_completeness_score": "FLOAT NOT NULL DEFAULT 0",
            "sex_for_dosing_calculation": "VARCHAR(20)",
        },
        "users": {
            "institution_id": "VARCHAR(100) NOT NULL DEFAULT 'demo'",
            "session_version": "INTEGER NOT NULL DEFAULT 1",
            "profession": "VARCHAR(40) NOT NULL DEFAULT 'administration'",
            "capabilities": "JSON NOT NULL DEFAULT '[]'",
            "capability_policy_version": "VARCHAR(40) NOT NULL DEFAULT 'explicit-v1'",
            "specialty_codes": "JSON NOT NULL DEFAULT '[]'",
            "credential_type": "VARCHAR(40)",
            "credential_code_demo": "VARCHAR(80)",
            "credential_region": "VARCHAR(20)",
            "credential_expires_at": "DATETIME",
            "institutional_policy": "JSON NOT NULL DEFAULT '{}'",
            "sensitive_data_segments": "JSON NOT NULL DEFAULT '[]'",
        },
        "patient_document_extractions": {
            "accepted_entities": "JSON",
            "review_justification": "TEXT",
            "candidates": "JSON",
            "coverage": "JSON",
        },
        "patient_access_grants": {
            "institution_id": "VARCHAR(100) NOT NULL DEFAULT 'demo'",
            "capability": "VARCHAR(80) NOT NULL DEFAULT 'patient.read'",
            "purpose": "VARCHAR(40) NOT NULL DEFAULT 'treatment'",
            "granted_by_user_id": "INTEGER",
            "starts_at": "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP",
            "expires_at": "DATETIME",
            "revoked_at": "DATETIME",
            "revoked_by_user_id": "INTEGER",
            "revocation_reason": "VARCHAR(220)",
            "care_episode_id": "VARCHAR(80)",
            "status": "VARCHAR(30) NOT NULL DEFAULT 'active'",
            "updated_at": "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP",
        },
        "medications": {
            "active_ingredient_id": "INTEGER",
            "commercial_aliases": "JSON DEFAULT '[]'",
            "therapeutic_classes": "JSON DEFAULT '[]'",
            "source_jurisdiction": "VARCHAR(20) NOT NULL DEFAULT 'BR'",
            "evidence_source_type": "VARCHAR(80) NOT NULL DEFAULT 'demo_seed'",
            "validation_status": "VARCHAR(40) NOT NULL DEFAULT 'demo'",
            "concentration": "VARCHAR(120)",
            "pharmaceutical_form": "VARCHAR(120)",
            "evidence_source_url": "VARCHAR(500)",
            "max_duration_days": "INTEGER",
            "dose_mg_per_kg": "FLOAT",
            "dose_by_weight_enabled": "BOOLEAN NOT NULL DEFAULT 0",
            "dose_dimension": "VARCHAR(40) NOT NULL DEFAULT 'per_administration'",
            "max_daily_dose_unit": "VARCHAR(40) NOT NULL DEFAULT 'mg'",
            "max_single_dose_unit": "VARCHAR(40) NOT NULL DEFAULT 'mg'",
            "max_per_procedure_unit": "VARCHAR(40)",
            "max_rate": "FLOAT",
            "rate_unit": "VARCHAR(40)",
            "max_cumulative_dose_mg": "FLOAT",
            "max_cumulative_dose_unit": "VARCHAR(40) NOT NULL DEFAULT 'mg'",
            "dose_rule_version": (
                "VARCHAR(80) NOT NULL DEFAULT 'demo_dose_2026-07-r1'"
            ),
            "dose_rounding_policy": (
                "VARCHAR(80) NOT NULL DEFAULT 'prescripta-half-even-v1'"
            ),
            "dose_calculation_precision": "VARCHAR(20) NOT NULL DEFAULT '0.0001'",
            "continuous_use": "BOOLEAN NOT NULL DEFAULT 0",
            "monitoring_required": "BOOLEAN NOT NULL DEFAULT 0",
            "monitoring_notes": "TEXT",
            "condition_specific_limits": "JSON DEFAULT '{}'",
            "renal_caution": "BOOLEAN NOT NULL DEFAULT 0",
            "hepatic_caution": "BOOLEAN NOT NULL DEFAULT 0",
            "cardiac_caution": "BOOLEAN NOT NULL DEFAULT 0",
            "gastrointestinal_caution": "BOOLEAN NOT NULL DEFAULT 0",
            "elderly_caution": "BOOLEAN NOT NULL DEFAULT 0",
            "mechanism_of_action": "TEXT",
            "absorption_notes": "TEXT",
            "distribution_notes": "TEXT",
            "metabolism_organs": "JSON DEFAULT '[]'",
            "elimination_organs": "JSON DEFAULT '[]'",
            "renal_elimination_level": "VARCHAR(40) NOT NULL DEFAULT 'nao_informado'",
            "hepatic_metabolism_level": "VARCHAR(40) NOT NULL DEFAULT 'nao_informado'",
            "cyp_interactions": "JSON DEFAULT '[]'",
            "pharmacodynamic_notes": "TEXT",
            "pharmacokinetic_notes": "TEXT",
            "clinical_interpretation": "TEXT",
            "neuropsychiatric_cautions": "JSON DEFAULT '[]'",
            "reproductive_cautions": "JSON DEFAULT '[]'",
            "organs_involved": "JSON DEFAULT '[]'",
            "relevant_adverse_effects": "JSON DEFAULT '[]'",
            "structured_contraindications": "JSON DEFAULT '[]'",
            "therapeutic_action": "VARCHAR(180)",
            "alternative_group": "VARCHAR(120)",
            "related_medications": "JSON DEFAULT '[]'",
            "knowledge_source": "VARCHAR(220)",
        },
        "medication_counseling_summaries": {
            "source_hash": "VARCHAR(64)",
            "model_name": "VARCHAR(160)",
        },
        "clinic_appointments": {
            "series_id": "INTEGER",
            "series_position": "INTEGER",
            "series_detached": "BOOLEAN NOT NULL DEFAULT 0",
        },
        "institutions": {
            "subscribed_until": "DATE",
            "country": "VARCHAR(2) NOT NULL DEFAULT 'BR'",
        },
        "audit_events": {"institution_id": "VARCHAR(100)"},
        "consent_records": {"institution_id": "VARCHAR(100)"},
        "generated_reports": {"institution_id": "VARCHAR(100)"},
        "prescription_audits": {
            "duration_days": "INTEGER",
            "indication": "VARCHAR(180)",
            "dose_input": "JSON DEFAULT '{}'",
            "clinical_decision": "JSON DEFAULT '{}'",
            "clinical_snapshot": "JSON DEFAULT '{}'",
            "snapshot_hash": "VARCHAR(64)",
            "hash_algorithm": "VARCHAR(80)",
            "snapshot_schema_version": "VARCHAR(80)",
            "correlation_id": "VARCHAR(80)",
        },
    }
    with engine.begin() as connection:
        for table_name, specs in column_specs.items():
            existing = {
                row[1] for row in connection.execute(text(f"PRAGMA table_info({table_name})"))
            }
            for column_name, column_spec in specs.items():
                if column_name not in existing:
                    connection.execute(
                        text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_spec}")
                    )
        connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_clinic_appointment_series "
                "ON clinic_appointments (series_id, series_position)"
            )
        )
        _allow_unanswered_sqlite_flags(connection)
        _separate_sqlite_identities(connection)
        _open_sqlite_records(connection)
        _open_sqlite_portal(connection)
        _open_sqlite_messages(connection)


def _separate_sqlite_identities(connection: Connection) -> None:
    """Mesmo efeito da migração e90f1a2b3c45, para o arquivo local que não passa pelo Alembic."""

    names = {row[1] for row in connection.execute(text("PRAGMA table_info(users)"))}
    if "hashed_password" not in names:
        return
    for column, spec in (
        ("mfa_enabled", "BOOLEAN NOT NULL DEFAULT 0"),
        ("mfa_secret_encrypted", "VARCHAR(512)"),
        ("mfa_last_counter", "BIGINT"),
    ):
        if column not in names:
            connection.execute(text(f"ALTER TABLE users ADD COLUMN {column} {spec}"))
    codes = {row[1] for row in connection.execute(text("PRAGMA table_info(mfa_recovery_codes)"))}
    owned = [
        table
        for (table,) in connection.execute(
            text("SELECT name FROM sqlite_master WHERE type = 'table'")
        ).all()
        if "institution_id"
        in {row[1] for row in connection.execute(text(f"PRAGMA table_info({table})"))}
    ]
    known = " UNION ".join(f"SELECT institution_id FROM {table}" for table in owned)
    statements = [
        "INSERT INTO institutions (id, name, kind, status, timezone, locale, plan, "
        "module_overrides, limit_overrides, created_at) SELECT institution_id, institution_id, "
        "'multiprofessional', 'active', 'America/Sao_Paulo', 'pt-BR', 'complete', '{}', '{}', "
        f"CURRENT_TIMESTAMP FROM ({known}) WHERE institution_id IS NOT NULL "
        "AND institution_id NOT IN (SELECT id FROM institutions)",
        "INSERT INTO identities (id, email, hashed_password, password_set_by_other, mfa_enabled, "
        "mfa_secret_encrypted, mfa_last_counter, session_version, created_at) SELECT id, email, "
        "hashed_password, 1, mfa_enabled, mfa_secret_encrypted, mfa_last_counter, 1, created_at "
        "FROM users",
        "ALTER TABLE users ADD COLUMN identity_id INTEGER",
        "UPDATE users SET identity_id = id",
        "DROP INDEX IF EXISTS ix_users_email",
        "CREATE INDEX ix_users_email ON users (email)",
        "CREATE UNIQUE INDEX uq_users_identity_institution "
        "ON users (identity_id, institution_id)",
        *(
            f"ALTER TABLE users DROP COLUMN {column}"
            for column in (
                "hashed_password",
                "mfa_enabled",
                "mfa_secret_encrypted",
                "mfa_last_counter",
            )
        ),
        "UPDATE audit_events SET institution_id = "
        "(SELECT u.institution_id FROM users u WHERE u.id = audit_events.user_id)",
        "UPDATE generated_reports SET institution_id = (SELECT u.institution_id FROM users u "
        "WHERE u.id = generated_reports.generated_by_user_id)",
        "UPDATE consent_records SET institution_id = (SELECT MAX(b.institution_id) "
        "FROM clinical_import_batches b WHERE b.consent_id = consent_records.id)",
        "UPDATE audit_events SET institution_id = json_extract(details, '$.institution_id') "
        "WHERE institution_id IS NULL "
        "AND json_extract(details, '$.institution_id') IN (SELECT id FROM institutions)",
    ]
    if "user_id" in codes:
        # O número da identidade é o do usuário: os códigos continuam valendo.
        statements.append("ALTER TABLE mfa_recovery_codes RENAME COLUMN user_id TO identity_id")
    for statement in statements:
        connection.execute(text(statement))


# Igual à migração fa1b2c3d4e56: capacidade nova, profissões e o que a conta já precisa ter.
_RECORD_GRANTS = (
    ("record.read", {"medicine", "nursing", "pharmacy", "psychology"}, "patient.read"),
    ("record.write", {"medicine", "nursing", "pharmacy", "psychology"}, "patient.read"),
    ("record.restricted", {"psychology"}, "psychology.context.write"),
    ("record_template.manage", {"administration"}, "organization.manage"),
)


def _open_sqlite_records(connection: Connection) -> None:
    """Mesmo efeito da migração fa1b2c3d4e56. O peso obrigatório marca o arquivo ainda antigo."""

    required = {
        row[1] for row in connection.execute(text("PRAGMA table_info(patients)")) if row[3]
    }
    if "weight_kg" not in required:
        return
    for statement in (
        "ALTER TABLE patients ADD COLUMN weight_kg_optional FLOAT",
        "UPDATE patients SET weight_kg_optional = weight_kg",
        "ALTER TABLE patients DROP COLUMN weight_kg",
        "ALTER TABLE patients RENAME COLUMN weight_kg_optional TO weight_kg",
    ):
        connection.execute(text(statement))
    _grant_sqlite(connection, _RECORD_GRANTS)


# Igual à migração bc3d4e5f6071. `None` vale para qualquer profissão.
_PORTAL_GRANTS = (
    ("portal.manage", None, "schedule.manage"),
    ("portal.manage", None, "organization.manage"),
    ("portal.share", None, "record.write"),
)


# Igual às migrações ef60718293a4, f0718293a4b5 e 0718293a4b5c. A tabela que falta marca o
# arquivo antigo.
_FINANCE_GRANTS = (
    ("finance.receive", None, "schedule.manage"),
    ("finance.receive", None, "organization.manage"),
    ("finance.manage", None, "organization.manage"),
    ("subscription.manage", None, "organization.manage"),
    ("stock.manage", None, "organization.manage"),
    ("stock.manage", {"pharmacy"}, "patient.read"),
    ("stock.use", {"nursing"}, "patient.read"),
)


def _open_sqlite_portal(connection: Connection) -> None:
    """Mesmo efeito da migração bc3d4e5f6071. A coluna que falta marca o arquivo ainda antigo."""

    names = {row[1] for row in connection.execute(text("PRAGMA table_info(clinic_services)"))}
    if "portal_bookable" in names:
        return
    connection.execute(
        text("ALTER TABLE clinic_services ADD COLUMN portal_bookable BOOLEAN NOT NULL DEFAULT 0")
    )
    _grant_sqlite(connection, _PORTAL_GRANTS)


def _open_sqlite_messages(connection: Connection) -> None:
    """Mesmo efeito da migração de5f60718293. O texto do lembrete deixou de ser guardado."""

    columns = {row[1] for row in connection.execute(text("PRAGMA table_info(clinic_reminders)"))}
    if "body" not in columns:
        return
    for statement in (
        "ALTER TABLE clinic_reminders ADD COLUMN released_at DATETIME",
        "UPDATE clinic_reminders SET released_at = sent_at, status = 'released' "
        "WHERE status = 'sent'",
        "ALTER TABLE clinic_reminders DROP COLUMN sent_at",
        "ALTER TABLE clinic_reminders DROP COLUMN channel",
        "ALTER TABLE clinic_reminders DROP COLUMN body",
    ):
        connection.execute(text(statement))


def _grant_sqlite(
    connection: Connection, grants: Iterable[tuple[str, set[str] | None, str]]
) -> None:
    for user_id, profession, stored in connection.execute(
        text("SELECT id, profession, capabilities FROM users")
    ).all():
        held = json.loads(stored or "[]")
        new = [
            name
            for name, professions, needed in grants
            if (professions is None or profession in professions)
            and needed in held
            and name not in held
        ]
        if new:
            connection.execute(
                text("UPDATE users SET capabilities = :held WHERE id = :id"),
                {"held": json.dumps([*held, *new]), "id": user_id},
            )


def _allow_unanswered_sqlite_flags(connection: Connection) -> None:
    """Mesmo efeito da migração a56b7c8d9e01, para o arquivo local que não passa pelo Alembic."""

    required = {
        row[1] for row in connection.execute(text("PRAGMA table_info(patients)")) if row[3]
    }
    for flag in ("hypertension", "diabetes"):
        if flag not in required:
            continue
        # O `false` antigo era o padrão que ninguém respondeu; sai também da completude (11 itens).
        for statement in (
            f"ALTER TABLE patients ADD COLUMN {flag}_answer BOOLEAN",
            f"UPDATE patients SET {flag}_answer = 1 WHERE {flag} = 1",
            "UPDATE patients SET clinical_profile_completeness_score ="
            f" MAX(clinical_profile_completeness_score - 100.0 / 11, 0) WHERE {flag} = 0",
            f"ALTER TABLE patients DROP COLUMN {flag}",
            f"ALTER TABLE patients RENAME COLUMN {flag}_answer TO {flag}",
        ):
            connection.execute(text(statement))
