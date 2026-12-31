"""O banco recusa outra instituição mesmo quando a consulta esquece o filtro (ADR 023)."""

from __future__ import annotations

import os

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.database.models import Base, PatientMedicationHistoryModel, PatientModel
from app.database.seed import seed_demo_data
from app.database.tenancy import SETTING, act_for_institution, bypasses_row_security
from tests.conftest import engine, row_security, runtime_engine

pytestmark = pytest.mark.skipif(
    not os.getenv("PRESCRIPTA_TEST_DATABASE_URL", "").startswith("postgresql"),
    reason="Políticas de linha só existem no PostgreSQL (PRESCRIPTA_TEST_DATABASE_URL).",
)


@pytest.fixture
def two_clinics(db_session: Session) -> dict[str, int]:
    seed_demo_data(db_session)
    template = db_session.scalar(sa.select(PatientModel).limit(1))
    values = {
        column.key: getattr(template, column.key)
        for column in PatientModel.__table__.columns
        if column.key not in {"id", "institution_id", "name"}
    }
    other = PatientModel(**values, institution_id="outra", name="Pessoa da outra clínica")
    db_session.add(other)
    db_session.flush()
    db_session.add(
        PatientMedicationHistoryModel(patient_id=other.id, medication_name="ficticio")
    )
    db_session.commit()
    return {"demo": template.id, "outra": other.id}


def _institutions(db: Session) -> set[str]:
    """De propósito, a consulta que alguém esqueceu de filtrar."""

    return set(db.scalars(sa.select(PatientModel.institution_id)))


def test_the_application_user_is_not_the_owner_and_cannot_change_the_rules() -> None:
    with runtime_engine.connect() as connection:
        assert bypasses_row_security(connection) is False
        role = connection.execute(
            sa.text(
                "SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole "
                "FROM pg_roles WHERE rolname = current_user"
            )
        ).one()
        assert tuple(role) == (False, False, False, False)
    for statement in (
        "ALTER TABLE patients DISABLE ROW LEVEL SECURITY",
        f"DROP POLICY {row_security.POLICY} ON patients",
        "TRUNCATE patients CASCADE",
        "CREATE TABLE intrusa (id integer)",
    ):
        with runtime_engine.connect() as connection, pytest.raises(ProgrammingError):
            connection.exec_driver_sql(statement)
    with engine.connect() as connection:
        assert bypasses_row_security(connection) is True


def test_a_query_without_filter_sees_only_the_declared_institution(two_clinics) -> None:
    with Session(runtime_engine) as db:
        assert _institutions(db) == set()
    for institution in ("demo", "outra"):
        with Session(runtime_engine) as db:
            act_for_institution(db, institution)
            assert _institutions(db) == {institution}
            hidden = "demo" if institution == "outra" else "outra"
            assert db.get(PatientModel, two_clinics[hidden]) is None


def test_the_pool_does_not_carry_the_institution_to_the_next_user(two_clinics) -> None:
    single = sa.create_engine(runtime_engine.url, pool_size=1, max_overflow=0)
    try:
        for ending in ("commit", "rollback", "close"):
            with Session(single) as db:
                act_for_institution(db, "outra")
                assert _institutions(db) == {"outra"}
                backend = db.scalar(sa.text("SELECT pg_backend_pid()"))
                getattr(db, ending)()
            with Session(single) as db:
                assert db.scalar(sa.text("SELECT pg_backend_pid()")) == backend
                assert not db.scalar(sa.text(f"SELECT current_setting('{SETTING}', true)"))
                assert _institutions(db) == set()
    finally:
        single.dispose()


def test_the_institution_survives_commit_rollback_and_savepoint(two_clinics) -> None:
    with Session(runtime_engine) as db:
        act_for_institution(db, "outra")
        db.commit()
        assert _institutions(db) == {"outra"}
        db.rollback()
        assert _institutions(db) == {"outra"}
        with db.begin_nested() as savepoint:
            savepoint.rollback()
        assert _institutions(db) == {"outra"}


def test_writes_to_another_institution_are_refused(two_clinics) -> None:
    with Session(runtime_engine) as db:
        act_for_institution(db, "demo")
        changed = db.execute(
            sa.update(PatientModel)
            .where(PatientModel.id == two_clinics["outra"])
            .values(name="alterado")
        )
        assert changed.rowcount == 0
        removed = db.execute(
            sa.delete(PatientMedicationHistoryModel).where(
                PatientMedicationHistoryModel.patient_id == two_clinics["outra"]
            )
        )
        assert removed.rowcount == 0
    # Mudar um registro próprio de instituição também é sair da cerca.
    for statement in (
        sa.update(PatientModel)
        .where(PatientModel.id == two_clinics["demo"])
        .values(institution_id="outra"),
        sa.insert(PatientMedicationHistoryModel).values(
            patient_id=two_clinics["outra"], medication_name="ficticio"
        ),
    ):
        with Session(runtime_engine) as db:
            act_for_institution(db, "demo")
            with pytest.raises(ProgrammingError, match="row-level security"):
                db.execute(statement)


def test_every_table_about_a_person_is_protected_or_listed_as_pending() -> None:
    # Risco residual do piloto, descrito no ADR 023. Tabela nova sobre paciente precisa de política.
    pending = {
        "break_glass_accesses",
        "care_episode_assignments",
        "care_team_memberships",
        "clinic_booking_invites",
        "consent_records",
        "integration_audit_logs",
        "patient_access_grants",
    }
    about_a_person = {
        table.name for table in Base.metadata.sorted_tables if "patient_id" in table.columns
    }
    with engine.connect() as connection:
        protected = set(
            connection.scalars(
                sa.text(
                    "SELECT c.relname FROM pg_class c JOIN pg_policy p ON p.polrelid = c.oid "
                    "WHERE c.relrowsecurity"
                )
            )
        )
    assert about_a_person - protected == pending


def test_the_api_stays_isolated_even_if_the_application_filter_disappears(
    client: TestClient, two_clinics, auth_headers, monkeypatch
) -> None:
    from app.services.object_authorization import ObjectAuthorizationService

    headers = auth_headers("medico@prescripta.local", "Medico@12345")
    monkeypatch.setattr(ObjectAuthorizationService, "patient_scope", lambda *_a, **_k: sa.true())
    monkeypatch.setattr(ObjectAuthorizationService, "can_access_patient", lambda *_a, **_k: True)
    listed = client.get("/api/patients", headers=headers).json()
    assert listed
    assert "Pessoa da outra clínica" not in {item["name"] for item in listed}
    assert client.get(f"/api/patients/{two_clinics['outra']}", headers=headers).status_code == 404
