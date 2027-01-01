"""Ler um paciente nunca pode falhar por causa do que já está gravado.

Uma linha ruim derrubava a lista inteira: no aniversário de quem tinha idade e data de nascimento
gravadas, `GET /api/patients` passava a responder 500 para toda a clínica.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_clinic_operations import Clinic, clinic  # noqa: F401  (fixture)

from app.database.models import (
    ClinicalSourceRecordModel,
    PatientFunctionalProfileModel,
    PatientModel,
    UserModel,
)
from app.database.seed import seed_demo_data


def _born(years_ago: int, **shift: int) -> date:
    today = date.today()
    return date(today.year - years_ago, 1, 1) if not shift else today - timedelta(**shift)


def _new(clinic: Clinic, **values) -> int:  # noqa: F811
    answer = clinic.client.post(
        "/api/patients",
        headers=clinic.headers["doctor"],
        json={"name": "Eva Ficticia", "age": 40, "weight_kg": 60} | values,
    )
    assert answer.status_code == 201, answer.text
    return answer.json()["id"]


def _read(clinic: Clinic, patient_id: int) -> dict:  # noqa: F811
    headers = clinic.headers["doctor"]
    one = clinic.client.get(f"/api/patients/{patient_id}", headers=headers)
    assert one.status_code == 200, one.text
    assert clinic.client.get("/api/patients", headers=headers).status_code == 200
    return one.json()


def _doctor(db: Session, clinic: Clinic) -> UserModel:  # noqa: F811
    return db.get(UserModel, clinic.ids["doctor"])


@pytest.mark.parametrize(
    ("stored", "age"),
    [
        # A idade gravada envelheceu: vale a da data de nascimento.
        ({"birth_date": _born(41), "age": 40}, 41),
        ({"birth_date": _born(41), "age": None}, 41),
        ({"birth_date": _born(0, days=-3), "age": 3}, None),
        ({"birth_date": None, "age": None}, None),
    ],
)
def test_what_is_stored_never_breaks_the_list(
    clinic: Clinic,  # noqa: F811
    db_session: Session,
    stored: dict,
    age: int | None,
) -> None:
    patient_id = _new(clinic)
    patient = db_session.get(PatientModel, patient_id)
    for name, value in stored.items():
        setattr(patient, name, value)
    db_session.commit()
    assert _read(clinic, patient_id)["age"] == age


def test_a_birth_date_in_the_future_is_refused_when_editing(clinic: Clinic) -> None:  # noqa: F811
    patient_id = _new(clinic)
    refused = clinic.client.put(
        f"/api/patients/{patient_id}",
        headers=clinic.headers["doctor"],
        json={"birth_date": _born(0, days=-3).isoformat()},
    )
    assert refused.status_code == 422
    assert _read(clinic, patient_id)["age"] == 40


def _batch(clinic: Clinic, patient_id: int, **patient) -> str:  # noqa: F811
    headers = clinic.headers["doctor"]
    batch = clinic.client.post(
        "/api/integrations/json/import",
        headers=headers,
        json={"consent_confirmed": True, "purpose": "teste", "authorized_by": "Eva Ficticia",
              "source_system": "teste", "patient_id": patient_id,
              "payload": {"patient": patient}},
    )  # fmt: skip
    assert batch.status_code == 200, batch.text
    return f"/api/integrations/imports/{batch.json()['id']}/reconciliation"


def _imported(clinic: Clinic, patient_id: int, **patient):  # noqa: F811
    headers = clinic.headers["doctor"]
    base = _batch(clinic, patient_id, **patient)
    (wanted,) = patient
    item = next(
        item for item in clinic.client.get(base, headers=headers).json()["items"]
        if item["field_path"] == f"patient.{wanted}"
    )  # fmt: skip
    return clinic.client.post(
        f"{base}/items/{item['item_id']}/accept", headers=headers, json={"justification": "teste"}
    )


def test_an_imported_birth_date_replaces_the_stored_age(
    clinic: Clinic,  # noqa: F811
    db_session: Session,
) -> None:
    doctor = _doctor(db_session, clinic)
    doctor.capabilities = [*doctor.capabilities, "reconciliation.review"]
    db_session.commit()
    patient_id = _new(clinic)
    born = _born(52)
    assert _imported(clinic, patient_id, birth_date=born.isoformat()).status_code == 200
    shown = _read(clinic, patient_id)
    assert (shown["birth_date"], shown["age"]) == (born.isoformat(), 52)
    assert db_session.get(PatientModel, patient_id).age is None


@pytest.mark.parametrize(
    "sent",
    [
        {"birth_date": _born(0, days=-3).isoformat()},
        {"birth_date": "1980"},
        {"name": "E"},
        {"phone": "9" * 200},
    ],
)
def test_an_imported_value_the_form_would_refuse_is_refused(
    clinic: Clinic,  # noqa: F811
    db_session: Session,
    sent: dict,
) -> None:
    doctor = _doctor(db_session, clinic)
    doctor.capabilities = [*doctor.capabilities, "reconciliation.review"]
    db_session.commit()
    patient_id = _new(clinic)
    before = _read(clinic, patient_id)
    refused = _imported(clinic, patient_id, **sent)
    assert refused.status_code == 409
    # A recusa não repete o que veio, que pode ser dado de paciente.
    assert str(*sent.values()) not in refused.text
    assert _read(clinic, patient_id) == before


def test_accepting_everything_leaves_what_the_form_would_refuse(
    clinic: Clinic,  # noqa: F811
    db_session: Session,
) -> None:
    doctor = _doctor(db_session, clinic)
    doctor.capabilities = [*doctor.capabilities, "reconciliation.review"]
    db_session.commit()
    patient_id = _new(clinic)
    base = _batch(clinic, patient_id, birth_date="1980", mother_name="Ana Ficticia")
    done = clinic.client.post(f"{base}/accept-safe", headers=clinic.headers["doctor"])
    assert done.status_code == 200, done.text
    status = {item["field_path"]: item["decision"] for item in done.json()["items"]}
    # Um valor ruim não impede os bons, e fica esperando uma pessoa.
    assert status["patient.mother_name"] == "accepted"
    assert status["patient.birth_date"] != "accepted"
    shown = _read(clinic, patient_id)
    assert (shown["mother_name"], shown["birth_date"]) == ("Ana Ficticia", None)


def test_an_import_only_reaches_the_answers_of_the_functional_profile(
    clinic: Clinic,  # noqa: F811
    db_session: Session,
) -> None:
    doctor = _doctor(db_session, clinic)
    doctor.capabilities = [*doctor.capabilities, "reconciliation.review"]
    db_session.commit()
    patient_id, other = _new(clinic), _new(clinic, name="Bia Ficticia")
    base = _batch(clinic, patient_id, mother_name="Ana Ficticia")
    record = db_session.scalars(
        select(ClinicalSourceRecordModel).order_by(ClinicalSourceRecordModel.id.desc())
    ).first()
    record.record_type = "functional_profile"
    record.mapped_payload = {"patient_id": other, "night_shift": True, "drives_regularly": "xx"}
    db_session.commit()
    done = clinic.client.post(f"{base}/accept-safe", headers=clinic.headers["doctor"])
    assert done.status_code == 200, done.text
    (profile,) = db_session.scalars(select(PatientFunctionalProfileModel)).all()
    # Uma chave do lote não pode levar o perfil para outro paciente.
    assert profile.patient_id == patient_id
    assert (profile.night_shift, profile.drives_regularly) == (True, None)


def test_the_demo_still_opens_next_year(
    client: TestClient, db_session: Session, auth_headers
) -> None:
    seed_demo_data(db_session)
    both = select(PatientModel).where(
        PatientModel.birth_date.is_not(None), PatientModel.age.is_not(None)
    )
    assert db_session.scalars(both).all() == []
    headers = auth_headers("medico@prescripta.local", "Medico@12345")
    assert client.get("/api/patients", headers=headers).status_code == 200


@pytest.mark.parametrize(
    ("first", "again", "code"),
    [
        ({"age": 40}, {"age": 40}, 409),
        ({"age": None, "birth_date": "1980-05-02"}, {"age": None, "birth_date": "1980-05-02"}, 409),
        ({"age": 40}, {"age": 41}, 201),
        ({"age": None, "birth_date": "1980-05-02"}, {"age": None, "birth_date": "1980-05-03"}, 201),
    ],
    ids=["mesma-idade", "mesmo-nascimento", "outra-idade", "outro-nascimento"],
)
def test_the_same_person_is_not_registered_twice(
    clinic: Clinic, first: dict, again: dict, code: int  # noqa: F811
) -> None:
    _new(clinic, **first)
    answer = clinic.client.post(
        "/api/patients",
        headers=clinic.headers["doctor"],
        json={"name": "  eva FICTÍCIA ", "age": 40, "weight_kg": 60} | again,
    )
    assert answer.status_code == code, answer.text
