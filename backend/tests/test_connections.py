"""Conexão de outro sistema: pedido, aprovação, limites, FHIR R4 e CDS Hooks."""

from __future__ import annotations

import copy
import importlib.util
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_clinic_operations import Clinic, clinic  # noqa: F401  (fixture)

from app.database.connection_models import ApiConnectionModel
from app.database.models import (
    AuditEventModel,
    BreakGlassAccessModel,
    CareTeamMembershipModel,
    ClinicalImportBatchModel,
    ConsentRecordModel,
    InstitutionModel,
    MedicationModel,
    PatientAccessGrantModel,
    PatientModel,
    UserModel,
)
from app.database.tenancy import acting_for
from app.integrations.adapters.fhir.cds_hooks import SERVICE_ID, HookReader
from app.integrations.adapters.fhir.fhir_exporter import patient_resource
from app.integrations.mapping.fhir_mapper import FhirMappingService
from app.integrations.services.integration_service import IntegrationService
from app.main import app
from tests.doses import mg

READ = ["user/Patient.rs", "user/AllergyIntolerance.rs", "user/Condition.rs",
        "user/MedicationStatement.rs"]  # fmt: skip
ALL = [*READ, "cds/order-sign"]
HOOK = f"/api/cds-services/{SERVICE_ID}"


@dataclass
class Outside:
    """O outro sistema: só tem o código, sem cookie nem sessão."""

    clinic: Clinic
    db: Session
    token: str = ""
    id: int = 0
    patient: int = 0
    http: TestClient = field(default_factory=lambda: TestClient(app))

    def get(self, path: str, **extra: Any):
        return self.http.get(f"/api/fhir/r4/{path}", headers=self.auth(), **extra)

    def auth(self, **extra: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} | extra

    def ask(self, who: str = "doctor", **extra: Any):
        body = {"name": "Prontuario Simulado", "purpose": "Teste com dados ficticios",
                "scopes": ALL, "days": 30}  # fmt: skip
        return self.clinic.client.post(
            "/api/connections", headers=self.clinic.headers[who], json=body | extra
        )

    def approve(self, connection_id: int, who: str = "admin"):
        return self.clinic.client.post(
            f"/api/connections/{connection_id}/approve", headers=self.clinic.headers[who]
        )

    def open(self, **extra: Any) -> Outside:
        issued = self.ask(**extra)
        assert issued.status_code == 201, issued.text
        self.token, self.id = issued.json()["token"], issued.json()["connection"]["id"]
        assert self.approve(self.id).status_code == 200
        return self

    def new_patient(self, **values: Any) -> int:
        body = {"name": "Eva Ficticia", "birth_date": "1990-05-04", "weight_kg": 60} | values
        answer = self.clinic.client.post(
            "/api/patients", headers=self.clinic.headers["doctor"], json=body
        )
        assert answer.status_code == 201, answer.text
        return answer.json()["id"]


@pytest.fixture
def outside(clinic: Clinic, db_session: Session) -> Outside:  # noqa: F811
    system = Outside(clinic, db_session)
    system.patient = system.new_patient(
        allergies=["Penicilina"], comorbidities=["Asma"], current_medications=["Losartana"]
    )
    return system


# Pedir, aprovar e encerrar -----------------------------------------------------------------------


def test_the_code_only_works_after_someone_approves(outside: Outside) -> None:
    issued = outside.ask()
    assert issued.headers["cache-control"] == "no-store"
    outside.token = issued.json()["token"]
    assert issued.json()["connection"]["status"] == "waiting"
    assert outside.get("Patient").status_code == 401
    assert outside.approve(issued.json()["connection"]["id"], "doctor").status_code == 403
    assert outside.approve(issued.json()["connection"]["id"]).json()["status"] == "active"
    assert outside.get("Patient").status_code == 200
    again = outside.approve(issued.json()["connection"]["id"])
    assert (again.status_code, again.json()["detail"]["code"]) == (409, "not_waiting")


def test_the_code_is_never_shown_again_nor_kept(outside: Outside) -> None:
    outside.open()
    listed = outside.clinic.client.get("/api/connections", headers=outside.clinic.headers["doctor"])
    assert outside.token not in listed.text
    kept = outside.db.scalars(select(ApiConnectionModel)).one()
    assert outside.token not in {kept.token_sha256, kept.name, kept.purpose}
    trail = outside.db.scalars(select(AuditEventModel)).all()
    assert all(outside.token not in str(event.details) for event in trail)


def test_nobody_gives_a_connection_more_than_they_have(outside: Outside) -> None:
    refused = outside.ask("reception", scopes=["cds/order-sign"])
    assert (refused.status_code, refused.json()["detail"]["code"]) == (403, "scope_above_person")
    assert outside.ask(scopes=["user/Everything.cruds"]).status_code == 422
    assert outside.ask(days=366).status_code == 422


def test_a_missing_scope_is_refused(outside: Outside) -> None:
    outside.open(scopes=["user/Patient.rs"])
    assert outside.get("Patient").status_code == 200
    refused = outside.get(f"Condition?patient=Patient/{outside.patient}")
    assert refused.status_code == 403
    assert refused.json()["issue"][0]["code"] == "forbidden"
    assert outside.http.post(HOOK, headers=outside.auth(), json={}).status_code == 403


@pytest.mark.parametrize(
    "why", ["revoked", "expired", "inactive", "capability", "closed", "module"]
)
def test_a_connection_falls_with_what_sustained_it(outside: Outside, why: str) -> None:
    outside.open()
    connection = outside.db.get(ApiConnectionModel, outside.id)
    doctor = outside.db.get(UserModel, outside.clinic.ids["doctor"])
    clinic_record = outside.db.get(InstitutionModel, "demo")
    if why == "revoked":
        mine = outside.clinic.headers["doctor"]
        assert (
            outside.clinic.client.delete(f"/api/connections/{outside.id}", headers=mine).status_code
            == 204
        )
    elif why == "expired":
        connection.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    elif why == "inactive":
        doctor.is_active = False
    elif why == "capability":
        doctor.capabilities = [item for item in doctor.capabilities if item != "patient.read"]
    elif why == "closed":
        clinic_record.status = "archived"
    else:
        clinic_record.module_overrides = {"records": False}
    outside.db.commit()
    expected = 401 if why in {"revoked", "expired", "inactive"} else 403
    assert outside.get("Patient").status_code == expected


def test_only_the_owner_and_who_manages_see_and_end_a_connection(outside: Outside) -> None:
    outside.open()
    client, headers = outside.clinic.client, outside.clinic.headers

    def seen(who: str) -> list[int]:
        return [item["id"] for item in client.get("/api/connections", headers=headers[who]).json()]

    assert (seen("doctor"), seen("admin")) == ([outside.id], [outside.id])
    assert (seen("other_doctor"), seen("outside_doctor")) == ([], [])
    for who in ("other_doctor", "outside_doctor"):
        ended = client.delete(f"/api/connections/{outside.id}", headers=headers[who])
        assert ended.status_code == 404
    assert outside.get("Patient").status_code == 200
    assert (
        client.delete(f"/api/connections/{outside.id}", headers=headers["admin"]).status_code == 204
    )
    assert outside.get("Patient").status_code == 401


def test_an_administrator_decides_only_inside_the_own_organization(outside: Outside) -> None:
    waiting = outside.ask().json()["connection"]["id"]
    with acting_for(outside.db, "outra"):
        outside.db.get(ApiConnectionModel, waiting).institution_id = "outra"
        outside.db.commit()
    assert outside.approve(waiting).status_code == 404
    ended = outside.clinic.client.delete(
        f"/api/connections/{waiting}", headers=outside.clinic.headers["admin"]
    )
    assert ended.status_code == 404


def test_a_session_does_not_open_this_door_and_the_code_opens_no_other(outside: Outside) -> None:
    outside.open()
    assert outside.http.get("/api/patients", headers=outside.auth()).status_code == 401
    assert outside.http.get("/api/connections", headers=outside.auth()).status_code == 401
    session = outside.clinic.headers["doctor"]
    assert outside.http.get("/api/fhir/r4/Patient", headers=session).status_code == 401


# FHIR: ler ---------------------------------------------------------------------------------------


def test_it_reads_only_the_patients_of_its_owner(outside: Outside) -> None:
    outside.open()
    page = outside.get("Patient").json()
    assert [entry["resource"]["id"] for entry in page["entry"]] == [str(outside.patient)]
    for other in ("patient", "foreign_patient"):
        found = outside.get(f"Patient/{outside.clinic.ids[other]}")
        assert found.status_code == 404
        assert found.json()["resourceType"] == "OperationOutcome"
        assert found.headers["content-type"].startswith("application/fhir+json")
        listed = outside.get("Condition", params={"patient": str(outside.clinic.ids[other])})
        assert listed.status_code == 404


def test_emergency_access_is_not_inherited(outside: Outside) -> None:
    outside.open()
    now = datetime.now(UTC)
    outside.db.add(
        BreakGlassAccessModel(
            institution_id="demo", user_id=outside.clinic.ids["doctor"],
            patient_id=outside.clinic.ids["patient"], capability="patient.read",
            purpose="treatment", reason="Emergencia ficticia", status="active",
            started_at=now - timedelta(minutes=1), expires_at=now + timedelta(minutes=30),
            idempotency_key="emergencia-ficticia",
        )
    )  # fmt: skip
    outside.db.commit()
    assert (
        outside.clinic.client.get(
            f"/api/patients/{outside.clinic.ids['patient']}",
            headers=outside.clinic.headers["doctor"],
        ).status_code
        == 200
    )
    assert outside.get(f"Patient/{outside.clinic.ids['patient']}").status_code == 404


def test_losing_the_patient_ends_the_reading(outside: Outside) -> None:
    outside.open()
    assert outside.get(f"Patient/{outside.patient}").status_code == 200
    now = datetime.now(UTC)
    for model in (CareTeamMembershipModel, PatientAccessGrantModel):
        for record in outside.db.scalars(select(model).where(model.patient_id == outside.patient)):
            record.revoked_at = now
    outside.db.commit()
    assert outside.get(f"Patient/{outside.patient}").status_code == 404


def test_contact_and_documents_do_not_leave(outside: Outside) -> None:
    record = outside.db.get(PatientModel, outside.patient)
    record.phone, record.email = "+34600000000", "eva@test.local"
    record.mother_name = "Mae Ficticia"
    outside.db.commit()
    outside.open()
    answer = outside.get(f"Patient/{outside.patient}")
    assert answer.json() == {
        "resourceType": "Patient", "id": str(outside.patient),
        "name": [{"text": "Eva Ficticia"}], "birthDate": "1990-05-04",
    }  # fmt: skip


def test_pages_follow_each_other_without_repeating(outside: Outside) -> None:
    ids = [outside.patient, *(outside.new_patient(name=f"Pessoa {n}") for n in range(4))]
    outside.open()
    seen, url = [], "/api/fhir/r4/Patient?_count=2"
    for _ in range(3):
        page = outside.http.get(url, headers=outside.auth()).json()
        seen.append([int(entry["resource"]["id"]) for entry in page["entry"]])
        url = next((link["url"] for link in page["link"] if link["relation"] == "next"), "")
    assert seen == [ids[:2], ids[2:4], ids[4:]]
    assert url == ""
    assert outside.get("Patient?_count=0").status_code == 400


def test_unknown_is_not_sent_as_none(outside: Outside) -> None:
    blank = outside.new_patient(name="Sem Dados")
    none = outside.new_patient(name="Sem Alergia")
    outside.db.get(PatientModel, none).confirmed_absent = ["allergies"]
    outside.db.commit()
    outside.open()

    def notice(patient: int) -> tuple[int, str]:
        bundle = outside.get(f"AllergyIntolerance?patient=Patient/{patient}").json()
        (entry,) = bundle["entry"]
        assert entry["search"]["mode"] == "outcome"
        assert entry["fullUrl"].startswith("urn:uuid:")  # Exigido pelo validador oficial (bdl-7).
        return bundle["total"], entry["resource"]["issue"][0]["code"]

    assert notice(blank) == (0, "incomplete")
    assert notice(none) == (0, "informational")


def test_every_reading_leaves_a_trail(outside: Outside) -> None:
    outside.open()
    outside.get(f"Condition?patient={outside.patient}")
    event = outside.db.scalars(
        select(AuditEventModel).where(AuditEventModel.action == "connection.read")
    ).one()
    assert (event.institution_id, event.resource_id) == ("demo", str(outside.id))
    assert event.details == {"kind": "Condition", "patient_ids": [outside.patient]}


def test_what_leaves_can_come_back_for_review(outside: Outside) -> None:
    """Ida e volta: o que uma clínica lê, a outra recebe com o mesmo sentido, e nada entra só."""

    doctor = outside.db.get(UserModel, outside.clinic.ids["doctor"])
    doctor.capabilities = [*doctor.capabilities, "reconciliation.review"]
    outside.db.commit()
    outside.open(scopes=[*READ, "import/Bundle.c"])
    resources = [outside.get(f"Patient/{outside.patient}").json()]
    for kind in ("AllergyIntolerance", "Condition", "MedicationStatement"):
        page = outside.get(f"{kind}?patient={outside.patient}").json()
        resources += [entry["resource"] for entry in page["entry"]]
    bundle = {"resourceType": "Bundle", "type": "collection",
              "entry": [{"resource": item} for item in resources]}  # fmt: skip

    def send(body: dict[str, Any], key: str = "envio-0001", **extra: Any):
        return outside.http.post(
            "/api/fhir/r4/Bundle", headers=outside.auth(**{"Idempotency-Key": key}),
            json=body, **extra,
        )  # fmt: skip

    first, again = send(bundle), send(bundle)
    assert (first.status_code, again.status_code) == (202, 202)
    assert first.json() == again.json()
    batch = outside.db.scalars(select(ClinicalImportBatchModel)).one()
    assert batch.status == "pending_review"
    changed = copy.deepcopy(bundle)
    changed["entry"].pop()
    assert send(changed).status_code == 409
    assert send(changed, "envio-0002", params={"patient": outside.clinic.ids["foreign_patient"]}
                ).status_code == 404  # fmt: skip
    assert send({"resourceType": "Bundle", "type": "batch"}, "envio-0003").status_code == 400
    assert (
        outside.http.post("/api/fhir/r4/Bundle", headers=outside.auth(), json=bundle).status_code
        == 400
    )
    reviewed = outside.clinic.client.get(
        f"/api/integrations/imports/{batch.id}", headers=outside.clinic.headers["doctor"]
    )
    assert reviewed.status_code == 200
    records = IntegrationService(outside.db).list_records(batch.id)
    found = {(item.record_type, item.mapped_payload.get("original_value")) for item in records}
    assert {
        ("allergy", "penicilina"), ("condition", "asma"), ("current_medication", "losartana"),
    } <= {(kind, str(text).lower()) for kind, text in found}  # fmt: skip


def test_the_name_survives_between_two_installations() -> None:
    patient = patient_resource(PatientModel(id=1, name="Eva Fictícia"))
    assert FhirMappingService().map_resource(patient)["mapped_payload"]["name"] == "Eva Fictícia"


def test_two_equal_sends_at_the_same_time_become_one_batch(outside, monkeypatch) -> None:
    """O segundo não vê o primeiro ao procurar, mas o banco recusa a repetição."""

    doctor = outside.db.get(UserModel, outside.clinic.ids["doctor"])
    doctor.capabilities = [*doctor.capabilities, "reconciliation.review"]
    outside.db.commit()
    outside.open(scopes=[*READ, "import/Bundle.c"])
    patient = outside.get(f"Patient/{outside.patient}").json()
    bundle = {"resourceType": "Bundle", "type": "collection", "entry": [{"resource": patient}]}
    find, calls = IntegrationService._previous, []

    def late(self, *args):
        calls.append(args)
        return None if len(calls) == 2 else find(self, *args)

    monkeypatch.setattr(IntegrationService, "_previous", late)
    headers = outside.auth(**{"Idempotency-Key": "envio-0001"})
    answers = [
        outside.http.post("/api/fhir/r4/Bundle", headers=headers, json=bundle) for _ in range(2)
    ]
    assert [answer.status_code for answer in answers] == [202, 202], answers[1].text
    assert answers[0].json() == answers[1].json()
    assert len(outside.db.scalars(select(ClinicalImportBatchModel)).all()) == 1


def test_the_purpose_fits_where_it_is_kept(outside: Outside) -> None:
    room = ConsentRecordModel.__table__.c.purpose.type.length
    assert outside.ask(purpose="x" * room).status_code == 201
    assert outside.ask(purpose="x" * (room + 1)).status_code == 422


def test_the_statement_promises_only_what_exists(client: TestClient) -> None:
    statement = client.get("/api/fhir/r4/metadata").json()
    assert (statement["fhirVersion"], statement["experimental"]) == ("4.0.1", True)
    offered = {item["type"] for item in statement["rest"][0]["resource"]}
    ours = [path for path in app.openapi()["paths"] if path.startswith("/api/fhir/r4/")]
    assert offered == {path.split("/")[4] for path in ours} - {"metadata", "Bundle"}


# CDS Hooks ----------------------------------------------------------------------------------------


@pytest.fixture
def order(outside: Outside) -> dict[str, Any]:
    outside.db.add(
        MedicationModel(
            brand_name="Ficticina", active_ingredient="ficticina", therapeutic_class="teste",
            max_daily_dose_mg=1000, allowed_routes=["oral"], contraindications=[],
        )
    )  # fmt: skip
    outside.db.commit()
    outside.open()
    about = {"reference": "Patient/ext-1"}

    def many(*resources: dict[str, Any]) -> dict[str, Any]:
        return {"resourceType": "Bundle", "type": "searchset",
                "entry": [{"resource": item} for item in resources]}  # fmt: skip

    active = {"coding": [{"code": "active"}]}
    return {
        "hook": "order-sign",
        "hookInstance": "d1577c69-dfbe-44ad-ba6d-3e05e953b2ea",
        "fhirServer": "http://169.254.169.254/latest",
        "context": {
            "userId": "Practitioner/x",
            "patientId": "ext-1",
            "draftOrders": many({
                "resourceType": "MedicationRequest", "id": "1", "status": "draft",
                "intent": "order", "subject": about,
                "medicationCodeableConcept": {"text": "ficticina"},
                "dosageInstruction": [{
                    "timing": {"repeat": {"frequency": 1, "period": 8, "periodUnit": "h"}},
                    "route": {"text": "oral"},
                    "doseAndRate": [{"doseQuantity": {"value": 100, "code": "mg"}}],
                }],
            }),
        },
        "prefetch": {
            "patient": {"resourceType": "Patient", "id": "ext-1", "birthDate": "1980-01-01"},
            "allergies": many({"resourceType": "AllergyIntolerance", "id": "a", "patient": about,
                               "clinicalStatus": active, "code": {"text": "Penicilina"}}),
            "conditions": many({"resourceType": "Condition", "id": "c", "subject": about,
                                "clinicalStatus": active, "code": {"text": "Asma"}}),
            "medications": many({"resourceType": "MedicationStatement", "id": "m",
                                 "status": "active", "subject": about,
                                 "medicationCodeableConcept": {"text": "Losartana"}}),
            "weight": many({"resourceType": "Observation", "id": "w", "status": "final",
                            "subject": about, "code": {"coding": [{"code": "29463-7"}]},
                            "valueQuantity": {"value": 70, "code": "kg"}}),
        },
    }  # fmt: skip


def _send(outside: Outside, body: dict[str, Any]):
    return outside.http.post(HOOK, headers=outside.auth(), json=body)


def _draft(order: dict[str, Any]) -> dict[str, Any]:
    return order["context"]["draftOrders"]["entry"][0]["resource"]


def test_discovery_offers_the_service_that_answers(outside: Outside, order) -> None:
    (service,) = outside.http.get("/api/cds-services").json()["services"]
    assert (service["hook"], service["id"]) == ("order-sign", SERVICE_ID)
    assert set(service["prefetch"]) == set(order["prefetch"])
    answer = _send(outside, order)
    assert answer.status_code == 200, answer.text
    for card in answer.json()["cards"]:
        assert card["summary"].startswith("ficticina: ") and len(card["summary"]) < 140
        assert card["source"]["label"] and card["indicator"] in {"info", "warning", "critical"}


def test_the_dose_reaches_the_same_check_as_the_screen(outside: Outside, order) -> None:
    _draft(order)["dosageInstruction"][0]["doseAndRate"][0]["doseQuantity"]["value"] = 5000
    cards = _send(outside, order).json()["cards"]
    assert "critical" in {card["indicator"] for card in cards}
    event = outside.db.scalars(
        select(AuditEventModel).where(AuditEventModel.action.like("cds.%"))
    ).first()
    assert event is not None and event.user_id == outside.clinic.ids["doctor"]


def test_repeating_the_call_gives_the_same_answer(outside: Outside, order) -> None:
    def checks() -> int:
        return len(outside.db.scalars(
            select(AuditEventModel).where(AuditEventModel.action.like("cds.%"))
        ).all())  # fmt: skip

    _send(outside, order)
    _send(outside, order)
    assert checks() == 1
    order["hookInstance"] = "outra-chamada-0001"
    _send(outside, order)
    assert checks() == 2


@pytest.mark.parametrize(
    "change",
    [
        {"dosageInstruction": []},
        {"dosageInstruction": [{}, {}]},
        {"medicationCodeableConcept": {"text": "inexistente"}},
        {"doNotPerform": True},
    ],
)
def test_what_is_not_understood_is_said_and_not_guessed(outside, order, change) -> None:
    _draft(order).update(change)
    (card,) = _send(outside, order).json()["cards"]
    assert card["indicator"] == "warning"
    assert "não conferido" in card["summary"]
    assert "não quer dizer que o pedido é seguro" in card["detail"]


@pytest.mark.parametrize(
    ("where", "value"),
    [
        (("asNeededBoolean",), True),
        (("maxDosePerPeriod",), {}),
        (("doseAndRate",), [{"doseRange": {}}]),
        (("doseAndRate",), [{"doseQuantity": {"value": 1, "code": "g"}}]),
        (("doseAndRate",), [{"doseQuantity": {"value": 1, "code": "mg", "comparator": "<"}}]),
        (("doseAndRate",), [{"doseQuantity": {"value": "100", "code": "mg"}}]),
        (("timing", "repeat"), {"frequency": 1, "period": 7, "periodUnit": "h"}),
        (("timing", "repeat"), {"frequency": 1, "period": 1, "periodUnit": "wk"}),
        (("timing", "repeat"), {"frequency": 1, "period": 2, "periodUnit": "d"}),
        (("timing", "repeat"), {"period": 1.5, "periodUnit": "h"}),
        (("timing", "repeat"), {"frequency": 1, "period": 1, "periodUnit": "d", "when": ["CM"]}),
        (("timing",), {"code": {"text": "BID"}}),
        (("route",), {}),
    ],
)
def test_a_dose_that_is_not_plain_is_not_interpreted(outside, order, where, value) -> None:
    target = _draft(order)["dosageInstruction"][0]
    for key in where[:-1]:
        target = target[key]
    target[where[-1]] = value
    (card,) = _send(outside, order).json()["cards"]
    assert "não conferido" in card["summary"]


def test_hours_become_times_a_day() -> None:
    from app.integrations.adapters.fhir.cds_hooks import _simple_dose

    def dose(frequency: int, period: int, unit: str, **repeat: Any) -> dict[str, Any]:
        return _simple_dose({"dosageInstruction": [{
            "timing": {"repeat": {"frequency": frequency, "period": period, "periodUnit": unit}
                       | repeat},
            "route": {"coding": [{"display": "oral"}]},
            "doseAndRate": [{"doseQuantity": {"value": 2.5, "unit": "mg"}}],
        }]})["dose"]  # fmt: skip

    assert dose(1, 8, "h") == mg(2.5, 3) | {"amount": "2.5"}
    assert dose(2, 12, "h")["frequency_per_day"] == 4
    week = dose(3, 1, "d", boundsDuration={"value": 7, "code": "d"})
    assert (week["frequency_per_day"], week["duration_value"]) == (3, 7)


def test_two_orders_in_the_same_call_are_checked_against_each_other(outside, order) -> None:
    for name in ("varfarina", "ibuprofeno"):
        outside.db.add(
            MedicationModel(
                brand_name=name.title(), active_ingredient=name, therapeutic_class="teste",
                max_daily_dose_mg=3000, allowed_routes=["oral"], contraindications=[],
            )
        )  # fmt: skip
    outside.db.commit()
    entries = order["context"]["draftOrders"]["entry"]
    entries.append(copy.deepcopy(entries[0]))
    for entry, name in zip(entries, ("varfarina", "ibuprofeno"), strict=True):
        entry["resource"]["medicationCodeableConcept"]["text"] = name

    def interactions(call: str) -> list[str]:
        order["hookInstance"] = f"chamada-{call}"
        cards = _send(outside, order).json()["cards"]
        return [card["summary"] for card in cards if "Interação" in card["summary"]]

    assert {text.split(":")[0] for text in interactions("juntas")} == {"varfarina", "ibuprofeno"}
    # A lista de uso que não veio continua desconhecida, e o par continua avisado.
    del order["prefetch"]["medications"]
    assert interactions("sem-lista")
    check = HookReader(date(2026, 12, 31)).read(order).orders[0].check
    assert (check.current_medications, check.medications_in_play()) == (None, ["ibuprofeno"])
    # Pedido para não dar não conta como medicamento.
    entries[1]["resource"]["doNotPerform"] = True
    assert interactions("nao-dar") == []


@pytest.mark.parametrize("key", ["patient", "weight"])
def test_missing_essentials_ask_for_the_data(outside, order, key) -> None:
    del order["prefetch"][key]
    asked = _send(outside, order)
    assert (asked.status_code, f"prefetch.{key}" in asked.text) == (412, True)


def test_data_of_another_patient_is_refused(outside, order) -> None:
    other = copy.deepcopy(order)
    other["prefetch"]["allergies"]["entry"][0]["resource"]["patient"]["reference"] = "Patient/ext-2"
    refused = _send(outside, other)
    assert (refused.status_code, "de outro paciente" in refused.text) == (400, True)
    order["prefetch"]["patient"]["id"] = "ext-2"
    refused = _send(outside, order)
    assert (refused.status_code, "não é o do contexto" in refused.text) == (400, True)


@pytest.mark.parametrize("how", ["missing", "empty", "first_page", "unclear"])
def test_silence_about_allergies_is_not_a_no(outside, order, how) -> None:
    allergies = order["prefetch"]["allergies"]
    if how == "missing":
        del order["prefetch"]["allergies"]
    elif how == "empty":
        allergies["entry"] = []
    elif how == "first_page":
        allergies["link"] = [{"relation": "next", "url": "http://x.test"}]
    else:
        allergies["entry"][0]["resource"]["code"]["text"] = "Nega alergia a algo"
    body = _send(outside, order).json()
    text = " ".join(card["summary"] + card["detail"] for card in body["cards"])
    assert "Dados insuficientes" in text
    assert ("não foi entendida" in text) is (how == "unclear")


@pytest.mark.parametrize(
    "path", [("context", "draftOrders", "entry"), ("prefetch", "weight", "entry")]
)
def test_wrong_types_are_refused_not_crashed(outside, order, path) -> None:
    target = order
    for key in path[:-1]:
        target = target[key]
    kind = "MedicationRequest" if path[0] == "context" else "Observation"
    wrong = {"resourceType": kind, "subject": {"reference": "Patient/ext-1"}, "code": "x",
             "medicationCodeableConcept": ["x"]}  # fmt: skip
    target[path[-1]] = [{"resource": wrong}]
    refused = _send(outside, order)
    assert (refused.status_code, "fora do formato" in refused.text) == (400, True)


def test_feedback_keeps_the_outcome_and_not_the_comment(outside, order) -> None:
    answer = outside.http.post(
        f"{HOOK}/feedback",
        headers=outside.auth(),
        json={"feedback": [{
            "card": "f6b95768-b1c8-40dc-8385-bf3504b82ffb", "outcome": "overridden",
            "overrideReason": {"reason": {"code": "reviewed"}, "userComment": "segredo da Eva"},
        }]},
    )  # fmt: skip
    assert answer.status_code == 200, answer.text
    event = outside.db.scalars(
        select(AuditEventModel).where(AuditEventModel.action == "connection.feedback")
    ).one()
    assert event.details["items"][0]["outcome"] == "overridden"
    assert event.details["items"][0]["reason"] == "reviewed"
    assert "segredo" not in str(event.details)


def test_the_example_system_uses_the_whole_contract(outside: Outside, order) -> None:
    """`scripts/simulate_ehr.py` é documentação que roda: se o contrato mudar, isto quebra."""

    path = Path(__file__).parents[2] / "scripts" / "simulate_ehr.py"
    spec = importlib.util.spec_from_file_location("simulate_ehr", path)
    example = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(example)
    doctor = outside.db.get(UserModel, outside.clinic.ids["doctor"])
    doctor.capabilities = [*doctor.capabilities, "reconciliation.review"]
    outside.db.commit()
    outside.open(scopes=[*ALL, "import/Bundle.c"])

    def call(method, target, body, headers):
        answer = outside.http.request(method, target, headers=outside.auth() | headers, json=body)
        return answer.status_code, answer.json()

    said: list[str] = []
    kept = example.run(call, "ficticina", said.append)
    assert {"metadata", "patients", "refusal", "receipt"} <= set(kept)
    assert f"Condition-{outside.patient}" in kept
    assert outside.db.query(ClinicalImportBatchModel).count() == 1
