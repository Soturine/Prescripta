from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.clinic_models import ClinicAppointmentModel
from app.database.models import (
    CohortRunModel,
    ConceptSetModel,
    DataQualityFindingModel,
    DataQualityRunModel,
    InstitutionalClinicalProtocolVersionModel,
    PatientClinicalTimelineEventModel,
    PharmacyInterventionModel,
    ResearchStudyModel,
    UserModel,
)
from app.database.seed import _busy_hour, seed_demo_data


def test_the_seed_is_idempotent_synthetic_and_verifiable(db_session: Session) -> None:
    seed_demo_data(db_session)
    seed_demo_data(db_session)

    study = db_session.scalar(
        select(ResearchStudyModel).where(
            ResearchStudyModel.slug == "seguranca-medicamentosa-sintetica"
        )
    )
    assert study is not None
    assert study.demo_only is True
    assert study.data_source_classification == "synthetic"
    assert study.status == "protocol_reviewed_demo"
    assert db_session.scalar(
        select(func.count(ResearchStudyModel.id)).where(
            ResearchStudyModel.slug == study.slug
        )
    ) == 1

    run = db_session.scalar(
        select(CohortRunModel).where(CohortRunModel.study_id == study.id)
    )
    assert run is not None
    assert run.status == "completed_demo"
    assert len(run.attrition) == 2
    assert run.attrition[0]["before_count"] >= run.attrition[-1]["after_count"]
    assert db_session.scalar(
        select(func.count(CohortRunModel.id)).where(CohortRunModel.study_id == study.id)
    ) == 1

    concept = db_session.scalar(
        select(ConceptSetModel).where(
            ConceptSetModel.name == "Condição metabólica sintética"
        )
    )
    assert concept is not None
    assert concept.status == "approved_for_demo_study"
    assert db_session.scalar(
        select(func.count(PatientClinicalTimelineEventModel.id)).where(
            PatientClinicalTimelineEventModel.source_system == "Prescripta demo"
        )
    ) == 2
    assert db_session.scalar(
        select(func.count(DataQualityFindingModel.id)).where(
            DataQualityFindingModel.rule == "unknown_unit",
            DataQualityFindingModel.run_id.in_(
                select(DataQualityRunModel.id).where(
                    DataQualityRunModel.cohort_run_id == run.id
                )
            ),
        )
    ) == 1
    assert db_session.scalar(
        select(func.count(PharmacyInterventionModel.id)).where(
            PharmacyInterventionModel.idempotency_key == "seed-pharmacy-dose-001"
        )
    ) == 1

    protocol_version = db_session.scalar(
        select(InstitutionalClinicalProtocolVersionModel).where(
            InstitutionalClinicalProtocolVersionModel.version == "2026.08-demo"
        )
    )
    assert protocol_version is not None
    assert protocol_version.review_status == "reviewed_demo"
    nurse = db_session.scalar(
        select(UserModel).where(UserModel.email == "enfermagem@prescripta.local")
    )
    assert nurse is not None
    assert nurse.credential_type == "coren_demo"
    assert nurse.credential_verification_status == "verified"
    assert str(protocol_version.protocol_id) in nurse.institutional_policy["nursing_protocols"]


@pytest.mark.parametrize(
    "clock", ["00:10", "08:59", "12:31", "23:45"], ids=["madrugada", "cedo", "tarde", "noite"]
)
def test_the_demo_schedule_always_has_something_today(clock: str) -> None:
    tz = ZoneInfo("America/Sao_Paulo")
    hour, minute = map(int, clock.split(":"))
    now = datetime(2027, 1, 2, hour, minute, tzinfo=tz)
    start = _busy_hour(now)
    assert (start - timedelta(minutes=30)).date() == now.date()
    assert (start + timedelta(minutes=120)).date() == now.date()
    assert start.minute in {0, 30} and 9 <= start.hour <= 16


def test_nobody_is_in_two_places_at_once_in_the_demo_schedule(db_session: Session) -> None:
    """Só o PostgreSQL recusa a sobreposição: no SQLite, a carga errada passaria calada."""

    seed_demo_data(db_session)
    rows = db_session.scalars(
        select(ClinicAppointmentModel).order_by(ClinicAppointmentModel.starts_at)
    ).all()
    assert rows
    for person in ("patient_id", "practitioner_id"):
        busy: dict[int, ClinicAppointmentModel] = {}
        for row in rows:
            before = busy.get(getattr(row, person))
            assert before is None or before.occupied_until <= row.starts_at, (person, row.starts_at)
            busy[getattr(row, person)] = row
