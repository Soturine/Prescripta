"""Toda pessoa e todo medicamento precisam ser alcançáveis, não só os primeiros cinquenta."""

from __future__ import annotations

import threading
import uuid

import pytest
from sqlalchemy.orm import Session
from test_clinic_operations import Clinic, clinic  # noqa: F401  (fixture)

from app.database.models import (
    MedicationModel,
    PatientAccessGrantModel,
    PatientModel,
    PharmacyInterventionModel,
    UserModel,
)
from app.services.clinical_profile import refresh_profile

pytestmark = pytest.mark.usefixtures("concurrent_database")


@pytest.fixture
def people(clinic: Clinic, db_session: Session) -> Clinic:  # noqa: F811
    for name, extra in (
        ("Álvaro Conceição", {"allergies": ["penicilina"]}),
        ("Zélia 100%", {"current_medications": ["losartana"]}),
        ("Zoraide_Teste", {}),
    ):
        answer = clinic.client.post(
            "/api/patients", headers=clinic.headers["doctor"],
            json={"name": name, "age": 40, "weight_kg": 60} | extra,
        )  # fmt: skip
        assert answer.status_code == 201, answer.text
    crowd = [
        PatientModel(name=f"Pessoa {n:03}", age=40, weight_kg=60, institution_id="demo")
        for n in range(60)
    ]
    db_session.add_all(crowd)
    db_session.flush()
    for patient in crowd:
        db_session.add(
            PatientAccessGrantModel(
                patient_id=patient.id, user_id=clinic.ids["doctor"], institution_id="demo",
                permission="patient.read", capability="patient.read", purpose="treatment",
                granted_by_user_id=clinic.ids["doctor"], reason="teste",
            )
        )
    db_session.commit()
    return clinic


def find(clinic: Clinic, path: str = "/api/patients", who: str = "doctor", **params):  # noqa: F811
    answer = clinic.client.get(path, headers=clinic.headers[who], params=params)
    assert answer.status_code == 200, answer.text
    key = "name" if path.endswith("patients") else "brand_name"
    return [item.get(key) for item in answer.json()], int(answer.headers["X-Total-Count"])


def test_the_list_says_how_many_there_are(people: Clinic) -> None:  # noqa: F811
    names, total = find(people)

    assert len(names) == 50
    assert total == 63


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("alvaro conceicao", "Álvaro Conceição"),
        ("CONCEIÇÃO", "Álvaro Conceição"),
        ("  zélia ", "Zélia 100%"),
        ("penicilina", "Álvaro Conceição"),
        ("Losartana", "Zélia 100%"),
        ("100%", "Zélia 100%"),
        ("zoraide_", "Zoraide_Teste"),
    ],
)
def test_a_person_is_found_however_the_name_is_typed(
    people: Clinic, typed: str, expected: str  # noqa: F811
) -> None:
    assert find(people, q=typed) == ([expected], 1)


def test_wildcards_are_plain_text(people: Clinic) -> None:  # noqa: F811
    assert find(people, q="%") == (["Zélia 100%"], 1)
    assert find(people, q="nada disso") == ([], 0)


def test_the_filters_count_the_whole_list(people: Clinic, db_session: Session) -> None:  # noqa: F811
    assert find(people, filter="allergies") == (["Álvaro Conceição"], 1)
    complete = db_session.query(PatientModel).filter_by(name="Zoraide_Teste").one()
    complete.confirmed_absent = [
        "allergies", "current_medications", "adverse_reactions", "mental_health_factors",
        "reproductive_gynecologic_factors",
    ]
    complete.hypertension = complete.diabetes = False
    complete.renal_condition = "sem_doenca_renal_conhecida"
    complete.hepatic_condition = "sem_doenca_hepatica_conhecida"
    refresh_profile(complete)
    db_session.commit()

    names, total = find(people, filter="incomplete", page_size=100)
    assert total == 62
    assert "Zoraide_Teste" not in names


def test_the_search_stays_inside_what_the_person_may_see(people: Clinic) -> None:  # noqa: F811
    assert find(people, who="other_doctor", q="alvaro") == ([], 0)
    assert find(people, who="outside_doctor", q="alvaro") == ([], 0)


def test_reception_finds_a_name_without_its_accents(people: Clinic) -> None:  # noqa: F811
    found = people.client.get(
        "/api/clinic/patients", headers=people.headers["reception"], params={"q": "conceicao"}
    )

    assert [item["name"] for item in found.json()] == ["Álvaro Conceição"]


def test_medications_are_searched_by_any_name(clinic: Clinic, db_session: Session) -> None:  # noqa: F811
    for brand, ingredient, aliases, status in (
        ("Marca Um", "ácido fólico", ["Fólico Demo"], "curated"),
        ("Marca Dois", "losartana", [], "pending_review"),
    ):
        db_session.add(
            MedicationModel(
                brand_name=brand, active_ingredient=ingredient, commercial_aliases=aliases,
                therapeutic_class="demo", max_daily_dose_mg=1, allowed_routes=["oral"],
                contraindications=[], validation_status=status,
            )
        )
    db_session.commit()
    path = "/api/medications"

    assert find(clinic, path, q="acido folico") == (["Marca Um"], 1)
    assert find(clinic, path, q="folico demo") == (["Marca Um"], 1)
    assert find(clinic, path, q="marca") == (["Marca Dois", "Marca Um"], 2)
    assert find(clinic, path, validation_status="pending_review") == (["Marca Dois"], 1)


# --- Farmácia -----------------------------------------------------------------------------------


@pytest.fixture
def pharmacy(people: Clinic, create_test_user, auth_headers, db_session: Session) -> Clinic:  # noqa: F811
    doctor = db_session.get(UserModel, people.ids["doctor"])
    doctor.capabilities = sorted({*doctor.capabilities, "pharmacy.intervention.decide"})
    patient = db_session.query(PatientModel).filter_by(name="Álvaro Conceição").one()
    medication = MedicationModel(
        brand_name="Marca Um", active_ingredient="losartana", therapeutic_class="demo",
        max_daily_dose_mg=1, allowed_routes=["oral"], contraindications=[],
    )
    db_session.add(medication)
    db_session.flush()
    for _ in range(3):
        db_session.add(
            PharmacyInterventionModel(
                institution_id="demo", patient_id=patient.id, medication_id=medication.id,
                pharmacist_user_id=people.ids["admin"], intervention_type="dose",
                severity="high", priority="urgent", problem="Dose a conferir",
                recommendation="Conferir a dose", source_refs=["teste"], dose_snapshot={},
                status="open", idempotency_key=uuid.uuid4().hex, version=1,
                cosignature_required=False,
            )
        )
    db_session.commit()
    return people


def test_interventions_come_in_pages_and_say_whose_they_are(pharmacy: Clinic) -> None:  # noqa: F811
    answer = pharmacy.client.get(
        "/api/pharmacy/interventions", headers=pharmacy.headers["doctor"], params={"limit": 2}
    )

    assert answer.status_code == 200, answer.text
    assert answer.headers["X-Total-Count"] == "3"
    assert [
        (item["patient_name"], item["medication_name"]) for item in answer.json()
    ] == [("Álvaro Conceição", "Marca Um")] * 2


def test_only_one_of_two_opposite_decisions_wins(pharmacy: Clinic) -> None:  # noqa: F811
    headers = pharmacy.headers["doctor"]
    item = pharmacy.client.get("/api/pharmacy/interventions", headers=headers).json()[0]
    barrier, answers = threading.Barrier(2), []

    def decide(decision: str) -> None:
        barrier.wait()
        answers.append(
            pharmacy.client.post(
                f"/api/pharmacy/interventions/{item['id']}/decision", headers=headers,
                json={"decision": decision, "reason": "Motivo do teste", "expected_version": 1},
            )
        )

    threads = [threading.Thread(target=decide, args=(name,)) for name in ("accepted", "rejected")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(answer.status_code for answer in answers) == [200, 409]
