"""O que a origem nega, encerrou ou não sabe não entra no cadastro como dado atual."""

import json
from pathlib import Path

import pytest

from app.domain.user import UserRole
from app.integrations.adapters.fhir.fhir_bundle_importer import FhirBundleImporter
from app.services.controlled_vocabulary import VOCABULARY, normalize_clinical_code

PATHS = {
    "fhir": "/api/integrations/fhir/import-bundle",
    "json": "/api/integrations/json/import",
    "csv": "/api/integrations/csv/import",
}


def _status(code: str) -> dict:
    return {"coding": [{"code": code}]}


@pytest.fixture
def importer(client, create_test_user, auth_headers):
    create_test_user(email="imp@example.test", password="Senha@12345", role=UserRole.ADMIN)
    headers = auth_headers("imp@example.test", "Senha@12345")

    def run(kind: str, body: dict, **person):
        patient = client.post(
            "/api/patients",
            headers=headers,
            json={"name": "Importado", "age": 50, "weight_kg": 70} | person,
        ).json()
        created = client.post(
            PATHS[kind],
            headers=headers,
            json={
                "source_system": "origem-sintetica",
                "patient_id": patient["id"],
                "consent_confirmed": True,
                "authorized_by": "Pessoa de teste",
                "purpose": "teste sintético",
                **body,
            },
        )
        assert created.status_code in {200, 201}, created.text
        root = f"/api/integrations/imports/{created.json()['id']}/reconciliation"

        def record() -> dict:
            return client.get(f"/api/patients/{patient['id']}", headers=headers).json()

        def items() -> list[dict]:
            return client.get(root, headers=headers).json()["items"]

        def accept(item: dict | None = None):
            path = f"items/{item['item_id']}/accept" if item else "accept-safe"
            return client.post(f"{root}/{path}", headers=headers, json={"justification": "teste"})

        return record, items, accept

    return run


def _bundle(*resources: dict) -> dict:
    entries = [{"resource": {"id": f"r{n}"} | item} for n, item in enumerate(resources)]
    return {
        "bundle": {"resourceType": "Bundle", "type": "collection", "entry": entries},
        "idempotency_key": "importacao-de-teste",
    }


REFUTED = _bundle(
    {
        "resourceType": "Condition",
        "verificationStatus": _status("refuted"),
        "code": {"text": "insuficiência renal crônica"},
    },
    {
        "resourceType": "AllergyIntolerance",
        "verificationStatus": _status("entered-in-error"),
        "code": {"text": "dipirona"},
    },
    {
        "resourceType": "MedicationStatement",
        "status": "stopped",
        "medicationCodeableConcept": {"text": "varfarina"},
    },
)


def test_refuted_and_stopped_records_never_become_current(importer) -> None:
    record, items, accept = importer("fhir", REFUTED)
    before = record()
    assert {item["field_path"] for item in items()} == {"source.not_current"}
    assert accept().status_code == 200
    for item in items():
        assert item["decision"] is None
        assert accept(item).status_code == 200
    after = record()
    for field in ("renal_condition", "allergies", "current_medications", "comorbidities"):
        assert after[field] == before[field], field


def test_active_records_are_still_imported(importer) -> None:
    record, _, accept = importer(
        "fhir",
        _bundle(
            {
                "resourceType": "Condition",
                "verificationStatus": _status("confirmed"),
                "clinicalStatus": _status("active"),
                "code": {"text": "Doença renal crônica"},
            }
        ),
    )
    assert accept().status_code == 200
    assert record()["renal_condition"] == "doenca_renal_cronica"


def test_none_known_confirms_absence_only_after_a_person_accepts(importer) -> None:
    payload = {
        "payload": {
            "allergies": ["Sem alergias conhecidas"],
            "conditions": ["Sem doença renal conhecida"],
        }
    }
    record, items, accept = importer("json", payload)
    assert accept().status_code == 200
    assert "allergies" not in (record()["confirmed_absent"] or [])
    for item in items():
        assert accept(item).status_code == 200, item
    after = record()
    assert after["allergies"] == [] and "allergies" in after["confirmed_absent"]
    assert after["renal_condition"] == "sem_doenca_renal_conhecida"
    assert after["comorbidities"] == []


def test_none_known_does_not_erase_a_registered_allergy(importer) -> None:
    record, items, accept = importer(
        "json", {"payload": {"allergies": ["no known allergies"]}}, allergies=["dipirona"]
    )
    (item,) = items()
    assert item["conflict"] is True
    refused = accept(item)
    assert refused.status_code == 409
    assert record()["allergies"] == ["dipirona"]
    assert items()[0]["decision"] is None


def test_unknown_stays_unknown(importer) -> None:
    record, items, accept = importer("json", {"payload": {"allergies": ["não informado"]}})
    (item,) = items()
    assert accept(item).status_code == 200
    after = record()
    assert after["allergies"] == [] and "allergies" not in (after["confirmed_absent"] or [])


def test_csv_reads_allergy_like_the_other_formats(importer) -> None:
    _, items, _ = importer("csv", {"csv_text": "record_type,value\nallergy,sem alergias\n"})
    assert items()[0]["field_path"] == "confirmed_absent.allergies"


def test_every_vocabulary_label_is_read_as_itself() -> None:
    assert [
        (entry.label, read)
        for entry in VOCABULARY
        if (read := normalize_clinical_code(entry.category, entry.label)) != entry.code
    ] == []


def test_examples_offered_on_screen_are_accepted_by_the_importer() -> None:
    source = Path(__file__).parents[2] / "frontend/src/demo/fhirScenarios.json"
    if not source.exists():
        pytest.skip("frontend fora desta imagem")
    for name, bundle in json.loads(source.read_text(encoding="utf-8")).items():
        assert len(FhirBundleImporter().import_bundle(bundle)) == len(bundle["entry"]), name
