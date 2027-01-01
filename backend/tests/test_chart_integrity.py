"""O prontuário não perde o que alguém escreveu, nem grava o que ninguém decidiu."""

from __future__ import annotations

import json
import threading

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_clinic_operations import Clinic, clinic  # noqa: F401  (fixture)

from app.database.models import (
    AuditEventModel,
    ClinicalSourceRecordModel,
    IntegrationAuditLogModel,
    MedicationModel,
    UserModel,
)
from app.integrations.adapters.fhir.fhir_bundle_importer import (
    FhirBundleImporter,
    FhirBundleValidationError,
)

pytestmark = pytest.mark.usefixtures("concurrent_database")


@pytest.fixture
def chart(clinic: Clinic, db_session: Session):  # noqa: F811
    doctor = db_session.get(UserModel, clinic.ids["doctor"])
    doctor.capabilities = sorted(
        {*doctor.capabilities, "reconciliation.review", "psychology.context.write"}
    )
    db_session.commit()
    answer = clinic.client.post(
        "/api/patients",
        headers=clinic.headers["doctor"],
        json={"name": "Eva Ficticia", "age": 40, "weight_kg": 60, "allergies": ["dipirona"]},
    )
    assert answer.status_code == 201, answer.text
    return Chart(clinic, answer.json()["id"])


class Chart:
    def __init__(self, clinic: Clinic, patient_id: int) -> None:  # noqa: F811
        self.client, self.headers, self.id = clinic.client, clinic.headers["doctor"], patient_id

    def call(self, method: str, path: str, **body):
        return self.client.request(method, path, headers=self.headers, json=body or None)

    def read(self) -> dict:
        return self.call("GET", f"/api/patients/{self.id}").json()

    def put(self, **values):
        return self.call("PUT", f"/api/patients/{self.id}", **values)

    def batch(self, payload: dict, patient_id: int | None = None) -> str:
        created = self.call(
            "POST", "/api/integrations/json/import",
            consent_confirmed=True, purpose="teste", authorized_by="Pessoa de teste",
            source_system="teste", patient_id=patient_id, payload=payload,
        )  # fmt: skip
        assert created.status_code == 200, created.text
        return f"/api/integrations/imports/{created.json()['id']}"

    def items(self, batch: str) -> list[dict]:
        return self.call("GET", f"{batch}/reconciliation").json()["items"]

    def decide(self, batch: str, item: dict, decision: str):
        return self.call(
            "POST", f"{batch}/reconciliation/items/{item['item_id']}/{decision}",
            justification="teste",
        )  # fmt: skip


# --- Auditoria ----------------------------------------------------------------------------------


def test_the_audit_never_repeats_who_the_patient_is(chart: Chart, db_session: Session) -> None:
    chart.put(name="Eva Renomeada", phone="11999990000")
    chart.call("PATCH", f"/api/patients/{chart.id}/quick-triage", diabetes=True)
    batch = chart.batch(
        {"patient": {"name": "Nome da Origem", "birth_date": "1985-02-03",
                     "phone": "11888887777"}},
        chart.id,
    )
    first, *others = chart.items(batch)
    assert chart.decide(batch, first, "accept").status_code == 200
    for item in others:
        assert chart.decide(batch, item, "reject").status_code == 200

    written = [
        json.dumps(details, ensure_ascii=False)
        for model in (AuditEventModel, IntegrationAuditLogModel)
        for details in db_session.scalars(select(model.details))
    ]
    for secret in ("Eva", "Nome da Origem", "11999990000", "11888887777", "1985-02-03"):
        assert not [text for text in written if secret in text], secret


def test_the_audit_says_which_fields_changed(chart: Chart, db_session: Session) -> None:
    chart.put(name="Eva Ficticia", weight_kg=61)

    event = db_session.scalar(
        select(AuditEventModel).where(AuditEventModel.action == "patient.update")
    )
    assert event.details == {"changed": ["weight_kg"]}


# --- Edição simultânea --------------------------------------------------------------------------


def test_an_old_form_does_not_erase_what_was_added_meanwhile(chart: Chart) -> None:
    opened = chart.read()
    added = chart.put(allergies=["dipirona", "penicilina"], expected_revision=opened["revision"])
    assert added.status_code == 200, added.text
    assert added.json()["revision"] != opened["revision"]

    late = chart.put(
        allergies=["dipirona"], weight_kg=62, expected_revision=opened["revision"]
    )

    assert late.status_code == 409
    assert chart.read()["allergies"] == ["dipirona", "penicilina"]
    assert chart.put(weight_kg=62, expected_revision=chart.read()["revision"]).status_code == 200


def test_two_triages_at_the_same_time_keep_both_allergies(chart: Chart) -> None:
    barrier = threading.Barrier(2)
    answers = []

    def add(allergy: str) -> None:
        barrier.wait()
        answers.append(
            chart.call("PATCH", f"/api/patients/{chart.id}/quick-triage", allergies=[allergy])
        )

    threads = [threading.Thread(target=add, args=(name,)) for name in ("penicilina", "iodo")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert [answer.status_code for answer in answers] == [200, 200]
    assert {"dipirona", "penicilina", "iodo"} <= set(chart.read()["allergies"])


def test_the_psychological_context_adds_to_the_factors_already_recorded(chart: Chart) -> None:
    chart.put(mental_health_factors=["epilepsia_convulsoes"])
    path = f"/api/patients/{chart.id}/psychological-context"
    body = {
        "purpose": "treatment",
        "consent_status": "recorded",
        "medication_safety_factors": ["uso_isrs", "ansiedade"],
    }

    assert chart.call("PUT", path, **body).status_code == 200
    factors = set(chart.read()["mental_health_factors"])
    assert {"epilepsia_convulsoes", "uso_isrs", "ansiedade"} <= factors

    # O que o próprio contexto deixou de citar sai; o que veio de outro lugar fica.
    body["medication_safety_factors"] = ["uso_isrs"]
    assert chart.call("PUT", path, **body).status_code == 200
    factors = set(chart.read()["mental_health_factors"])
    assert "ansiedade" not in factors
    assert {"epilepsia_convulsoes", "uso_isrs"} <= factors


# --- Revisão de importação ----------------------------------------------------------------------

TWO = {"allergies": ["penicilina"], "current_medications": ["losartana"]}


def test_a_batch_only_closes_after_every_item_was_decided(
    chart: Chart, db_session: Session
) -> None:
    batch = chart.batch(TWO, chart.id)
    kept, refused = chart.items(batch)

    early = chart.call("POST", f"{batch}/accept")
    assert early.status_code == 409
    assert chart.decide(batch, kept, "accept").status_code == 200
    assert chart.decide(batch, refused, "reject").status_code == 200
    assert chart.call("POST", f"{batch}/accept").json()["status"] == "accepted"

    records = {item.id: item for item in db_session.scalars(select(ClinicalSourceRecordModel))}
    assert records[kept["source_record_id"]].accepted_by_user is True
    assert records[refused["source_record_id"]].accepted_by_user is False


def test_a_closed_batch_does_not_change_anymore(chart: Chart) -> None:
    batch = chart.batch(TWO, chart.id)
    item = chart.items(batch)[0]
    assert chart.call("POST", f"{batch}/reject", reason="Arquivo errado").status_code == 200

    assert chart.decide(batch, item, "accept").status_code == 409
    assert chart.call("POST", f"{batch}/reconciliation/accept-safe").status_code == 409
    assert chart.call("POST", f"{batch}/accept").status_code == 409
    assert chart.read()["allergies"] == ["dipirona"]


def test_what_already_entered_the_chart_is_not_marked_as_refused(chart: Chart) -> None:
    batch = chart.batch(TWO, chart.id)
    item = next(item for item in chart.items(batch) if item["field_path"] == "allergies")
    assert chart.decide(batch, item, "accept").status_code == 200

    assert chart.decide(batch, item, "reject").status_code == 409
    assert chart.call("POST", f"{batch}/reject", reason="Arquivo errado").status_code == 409
    assert "penicilina" in chart.read()["allergies"]


def test_accepting_twice_does_not_write_again(chart: Chart) -> None:
    batch = chart.batch(TWO, chart.id)
    item = next(item for item in chart.items(batch) if item["field_path"] == "allergies")
    chart.decide(batch, item, "accept")
    chart.put(allergies=["dipirona"])

    assert chart.decide(batch, item, "accept").json()["decision"] == "accepted"
    assert chart.read()["allergies"] == ["dipirona"]


def test_a_batch_without_a_patient_waits_for_one(chart: Chart) -> None:
    batch = chart.batch(TWO)
    item = next(item for item in chart.items(batch) if item["field_path"] == "allergies")
    assert chart.decide(batch, item, "accept").status_code == 409

    linked = chart.call("POST", f"{batch}/patient", patient_id=chart.id)
    assert linked.status_code == 200, linked.text
    assert linked.json()["patient_id"] == chart.id
    assert chart.decide(batch, item, "accept").status_code == 200
    assert "penicilina" in chart.read()["allergies"]
    assert chart.call("POST", f"{batch}/patient", patient_id=chart.id).status_code == 409


def test_a_batch_is_not_linked_to_a_patient_out_of_reach(
    chart: Chart,
    clinic: Clinic,  # noqa: F811
) -> None:
    batch = chart.batch(TWO)

    for target in (clinic.ids["foreign_patient"], 999_999):
        assert chart.call("POST", f"{batch}/patient", patient_id=target).status_code == 404


def _bundle(*resources: dict) -> dict:
    entries = [{"resource": {"id": f"r{n}"} | item} for n, item in enumerate(resources)]
    return {"resourceType": "Bundle", "type": "collection", "entry": entries}


def _allergy(subject: str) -> dict:
    return {
        "resourceType": "AllergyIntolerance",
        "clinicalStatus": {"coding": [{"code": "active"}]},
        "code": {"text": "penicilina"},
        "patient": {"reference": subject},
    }


@pytest.mark.parametrize(
    "resources",
    [
        [{"resourceType": "Patient", "id": "a"}, {"resourceType": "Patient", "id": "b"}],
        [_allergy("Patient/a"), _allergy("Patient/b")],
        [{"resourceType": "Patient", "id": "a"}, _allergy("https://x.test/fhir/Patient/b")],
    ],
)
def test_a_bundle_with_more_than_one_person_is_refused(resources: list[dict]) -> None:
    with pytest.raises(FhirBundleValidationError, match="um paciente"):
        FhirBundleImporter().import_bundle(_bundle(*resources))


def test_a_bundle_of_one_person_is_accepted() -> None:
    records = FhirBundleImporter().import_bundle(
        _bundle(
            {"resourceType": "Patient", "id": "a"},
            _allergy("Patient/a"),
            _allergy("https://x.test/fhir/Patient/a/_history/2"),
        )
    )

    assert len(records) == 3


# --- CDS ----------------------------------------------------------------------------------------


def test_without_a_key_the_cds_evaluates_again(chart: Chart, db_session: Session) -> None:
    record = MedicationModel(
        brand_name="Demo", active_ingredient="paracetamol", therapeutic_class="analgesico",
        max_daily_dose_mg=4000, allowed_routes=["oral"], contraindications=[],
    )
    db_session.add(record)
    db_session.commit()
    body = {
        "patient": {"age": 40, "weight_kg": 70},
        "medication_request": {
            "active_ingredient": "paracetamol",
            "dose": {"amount": 750, "amount_unit": "mg", "frequency_per_day": 4, "route": "oral"},
        },
        "allergies": [], "conditions": [], "current_medications": [], "observations": [],
        "persist": False,
    }  # fmt: skip
    path = "/api/cds/prescription-check"
    before = chart.call("POST", path, **body)
    assert before.status_code == 200, before.text
    assert before.json()["status"] != "bloqueado"

    record.max_daily_dose_mg = 2000
    db_session.commit()
    after = chart.call("POST", path, **body)

    assert after.json()["status"] == "bloqueado"
    assert after.json()["audit_id"] != before.json()["audit_id"]


