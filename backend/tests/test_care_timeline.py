# ruff: noqa: F811 (fixtures importadas)
"""A linha do tempo é montada na leitura: cada item aponta a fonte e respeita quem lê."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from test_clinical_records import (  # noqa: F401  (fixture)
    World,
    _encounter,
    _restricted,
    world,
)

from app.database.clinic_models import ClinicAppointmentModel, ClinicEncounterModel
from app.database.models import (
    InstitutionModel,
    PatientAccessGrantModel,
    PatientClinicalDocumentModel,
    PatientClinicalTimelineEventModel,
    PrescriptionAuditModel,
)


def _timeline(world: World, who: str, **query: int) -> dict:
    params = "&".join(f"{key}={value}" for key, value in query.items())
    return world.call(who, "GET", f"/patients/{world.patient_id}/care-timeline?{params}")


def _of(timeline: dict, kind: str) -> list[dict]:
    return [item for item in timeline["items"] if item["kind"] == kind]


def _event(world: World, **values) -> PatientClinicalTimelineEventModel:
    base = {"institution_id": "demo", "event_type": "lab_result", "title": "Creatinina"}
    row = PatientClinicalTimelineEventModel(patient_id=world.patient_id, **base | values)
    world.db.add(row)
    world.db.commit()
    return row


def test_one_visit_brings_its_record_document_and_return_with_their_sources(world: World) -> None:
    encounter = _encounter(world, "physio")
    world.db.get(ClinicEncounterModel, encounter).follow_up_days = 30
    document = PatientClinicalDocumentModel(
        patient_id=world.patient_id, title="Laudo", document_date=datetime(2020, 5, 4, tzinfo=UTC)
    )
    world.db.add(document)
    world.db.commit()
    draft = world.draft(encounter_id=encounter)
    record = world.sign(world.fill(draft, document_ids=[document.id]))

    timeline = _timeline(world, "physio")

    assert [item["kind"] for item in timeline["items"]] == ["record", "visit", "document"]
    note, visit, paper = timeline["items"]
    assert note["source"] == {"kind": "record", "id": record["id"], "system": None}
    assert note["visit_id"] == visit["source"]["id"] == encounter
    assert note["author"] == "Physio"
    assert (visit["title"], visit["author"]) == ("Sessão physio", "Physio")
    assert visit["follow_up_days"] == 30
    assert paper["source"]["id"] == document.id
    assert (paper["precision"], paper["status"]) == ("day", "pending_review")


def test_a_fact_without_a_date_says_so_and_order_follows_the_fact(world: World) -> None:
    now = datetime.now(UTC)
    old = _event(world, title="Antigo", event_date=now - timedelta(days=900), source_ref="a")
    unknown = _event(world, title="Sem data", source_ref="b")
    recent = _event(world, title="Recente", event_date=now - timedelta(days=2), source_ref="c")

    items = _of(_timeline(world, "doctor"), "clinical_event")

    assert [item["source"]["id"] for item in items] == [unknown.id, recent.id, old.id]
    assert [item["precision"] for item in items] == ["recorded", "instant", "instant"]


def test_the_log_of_a_document_does_not_repeat_the_document(world: World) -> None:
    user = world.users["physio"]
    world.db.add(
        PatientAccessGrantModel(
            patient_id=world.patient_id,
            user_id=user.id,
            institution_id="demo",
            permission="patient.write",
            capability="patient.write",
            purpose="treatment",
            reason="teste",
        )
    )
    world.db.commit()
    created = world.call(
        "physio",
        "POST",
        f"/patients/{world.patient_id}/documents",
        {"title": "Laudo digitado", "raw_text": "Paciente sem queixas."},
        expect=201,
    )
    timeline = _timeline(world, "physio")
    assert [item["source"]["id"] for item in _of(timeline, "document")] == [created["id"]]
    assert _of(timeline, "clinical_event") == []


def _check(world: World) -> None:
    world.db.add(
        PrescriptionAuditModel(
            patient_id=world.patient_id,
            patient_name="Pessoa Fictícia",
            medication_name="Fictícia",
            route="oral",
            status="LIBERADO",
            risk_level="BAIXO",
            user_id=world.users["doctor"].id,
        )
    )
    world.db.commit()


def test_each_reader_gets_only_what_their_role_reads(world: World) -> None:
    _event(world)
    restricted = _restricted(world)
    _check(world)

    doctor, psychologist = _timeline(world, "doctor"), _timeline(world, "psychologist")

    assert {item["kind"] for item in doctor["items"]} == {"clinical_event", "prescription_check"}
    assert doctor["not_shown"] == []
    assert [item["source"]["id"] for item in psychologist["items"]] == [restricted["id"]]
    assert psychologist["items"][0]["restricted"] is True
    assert psychologist["not_shown"] == ["clinical_event", "prescription_check", "protocol"]
    # Nem a existência do registro restrito aparece para a colega ou para o médico.
    assert _timeline(world, "colleague")["items"] == []
    assert _timeline(world, "colleague")["not_shown"] == psychologist["not_shown"]


def test_who_has_no_relation_gets_nothing(world: World) -> None:
    _event(world)
    for who, expected in (("stranger", 404), ("admin", 404), ("reception", 403)):
        world.call(who, "GET", f"/patients/{world.patient_id}/care-timeline", expect=expected)


def test_the_medication_module_off_leaves_the_care_history(world: World) -> None:
    _event(world)
    _encounter(world, "physio")
    _check(world)
    institution = world.db.get(InstitutionModel, "demo")
    institution.module_overrides = {"medication_safety": False, "pharmacy": False}
    world.db.commit()
    timeline = _timeline(world, "doctor")
    assert {item["kind"] for item in timeline["items"]} == {"visit", "clinical_event"}
    assert timeline["not_shown"] == []


@pytest.mark.parametrize("status", ["scheduled", "no_show", "cancelled"])
def test_booked_hours_appear_only_for_who_sees_that_schedule(world: World, status: str) -> None:
    encounter = _encounter(world, "physio")
    done = world.db.get(ClinicEncounterModel, encounter).appointment
    start = datetime.now(UTC) + timedelta(days=7)
    world.db.add(
        ClinicAppointmentModel(
            institution_id="demo",
            patient_id=world.patient_id,
            practitioner_id=world.users["physio"].id,
            location_id=done.location_id,
            service_id=done.service_id,
            starts_at=start,
            ends_at=start + timedelta(minutes=50),
            occupied_until=start + timedelta(minutes=50),
            status=status,
        )
    )
    world.db.commit()
    mine = [item["status"] for item in _of(_timeline(world, "physio"), "appointment")]
    assert mine == ([] if status == "cancelled" else [status])
    assert _of(_timeline(world, "doctor"), "appointment") == []


def test_long_histories_come_in_pages_without_losing_items(world: World) -> None:
    same = datetime(2026, 1, 1, tzinfo=UTC)
    ids = {_event(world, event_date=same, source_ref=str(n)).id for n in range(5)}
    pages = [_timeline(world, "doctor", limit=2, offset=n) for n in (0, 2, 4)]
    assert [page["total"] for page in pages] == [5, 5, 5]
    assert {item["source"]["id"] for page in pages for item in page["items"]} == ids
    world.call("doctor", "GET", f"/patients/{world.patient_id}/care-timeline?limit=500", expect=422)
