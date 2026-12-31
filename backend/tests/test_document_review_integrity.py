"""RE-A02: só o que um humano aceitou explicitamente vira fato consultável.

Dados estritamente sintéticos. As propriedades verificam o estado persistido (paciente, histórico,
bundle e auditoria), não apenas o status HTTP.
"""

from __future__ import annotations

import os
import threading
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import AuditEventModel, PatientMedicationHistoryModel
from app.domain.user import UserRole

RAW_TEXT = (
    "Paciente usa sertralina e diazepam. Historico de transtorno bipolar. "
    "Relata alergia: dipirona."
)


@pytest.fixture
def headers(client: TestClient, create_test_user, auth_headers) -> dict[str, str]:
    create_test_user(email="admin@review.local", role=UserRole.ADMIN)
    return auth_headers("admin@review.local", "Admin@12345")


def _patient(client: TestClient, headers: dict[str, str]) -> int:
    response = client.post(
        "/api/patients",
        headers=headers,
        json={"name": f"Paciente Ficticio {uuid4().hex[:8]}", "age": 40, "weight_kg": 70},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _extraction(
    client: TestClient, headers: dict[str, str], patient_id: int, raw_text: str = RAW_TEXT
) -> dict[str, Any]:
    document = client.post(
        f"/api/patients/{patient_id}/documents",
        headers=headers,
        json={"title": "Laudo sintetico", "raw_text": raw_text},
    )
    assert document.status_code == 201, document.text
    extraction = client.post(
        f"/api/patients/{patient_id}/documents/{document.json()['id']}/extract", headers=headers
    )
    assert extraction.status_code == 200, extraction.text
    return extraction.json()


def _review(client, headers, patient_id: int, extraction_id: int, **body: Any):
    return client.post(
        f"/api/patients/{patient_id}/document-extractions/{extraction_id}/review",
        headers=headers,
        json=body,
    )


def _state(client, headers, patient_id: int) -> tuple[dict[str, Any], dict[str, Any]]:
    patient = client.get(f"/api/patients/{patient_id}", headers=headers).json()
    bundle = client.get(f"/api/patients/{patient_id}/knowledge-bundle", headers=headers).json()
    return patient, bundle


def test_explicit_empty_selection_accepts_nothing(client, headers) -> None:
    patient_id = _patient(client, headers)
    extraction = _extraction(client, headers, patient_id)

    response = _review(
        client, headers, patient_id, extraction["id"], decision="accept", accepted_entities={}
    )

    patient, bundle = _state(client, headers, patient_id)
    assert response.status_code == 200
    assert response.json()["accepted_entities"] == {}
    assert patient["current_medications"] == []
    assert patient["allergies"] == []
    assert patient["mental_health_factors"] == []
    assert bundle["medication_history"] == []
    assert not any(bundle["reviewed_entities"].values())


def test_accept_without_selection_is_rejected_without_side_effects(client, headers) -> None:
    patient_id = _patient(client, headers)
    extraction = _extraction(client, headers, patient_id)

    response = _review(client, headers, patient_id, extraction["id"], decision="accept")

    patient, bundle = _state(client, headers, patient_id)
    assert response.status_code == 422
    assert patient["current_medications"] == []
    assert bundle["reviewed_documents"] == []


def test_partial_selection_never_leaks_unaccepted_items(client, headers) -> None:
    patient_id = _patient(client, headers)
    extraction = _extraction(client, headers, patient_id)
    assert {"sertralina", "diazepam"} <= set(extraction["extracted_entities"]["medications"])

    response = _review(
        client,
        headers,
        patient_id,
        extraction["id"],
        decision="accept",
        accepted_entities={"medications": ["sertralina"]},
    )

    patient, bundle = _state(client, headers, patient_id)
    assert response.status_code == 200
    assert patient["current_medications"] == ["sertralina"]
    assert bundle["reviewed_entities"]["medications"] == ["sertralina"]
    assert "diazepam" in response.json()["rejected_entities"]["medications"]
    # O bundle alimenta motor, relatórios e IA: nada não aceito pode aparecer em parte alguma dele.
    serialized = str(bundle).lower()
    assert "diazepam" not in serialized
    assert "dipirona" not in serialized
    assert "bipolar" not in serialized


@pytest.mark.parametrize("review", ["none", "reject"])
def test_pending_and_rejected_content_stays_out_of_the_bundle(client, headers, review) -> None:
    patient_id = _patient(client, headers)
    extraction = _extraction(client, headers, patient_id)
    if review == "reject":
        response = _review(client, headers, patient_id, extraction["id"], decision="reject")
        assert response.status_code == 200

    _, bundle = _state(client, headers, patient_id)

    serialized = str(bundle).lower()
    for term in ("sertralina", "diazepam", "bipolar", "dipirona"):
        assert term not in serialized


@pytest.mark.parametrize(
    "selection",
    [
        {"medications": ["varfarina"]},
        {"campo_inexistente": ["x"]},
        {"medications": "sertralina"},
        {"pregnancy_or_lactation": True},
    ],
)
def test_selection_must_be_a_subset_of_the_proposal(client, headers, selection) -> None:
    patient_id = _patient(client, headers)
    extraction = _extraction(client, headers, patient_id)

    response = _review(
        client,
        headers,
        patient_id,
        extraction["id"],
        decision="accept",
        accepted_entities=selection,
    )

    patient, _ = _state(client, headers, patient_id)
    assert response.status_code == 422
    assert patient["current_medications"] == []


def test_repeated_review_is_idempotent_and_divergent_review_conflicts(
    client, headers, db_session: Session
) -> None:
    patient_id = _patient(client, headers)
    extraction = _extraction(client, headers, patient_id)
    body = {"decision": "accept", "accepted_entities": {"medications": ["sertralina"]}}

    first = _review(client, headers, patient_id, extraction["id"], **body)
    replay = _review(client, headers, patient_id, extraction["id"], **body)
    divergent = _review(
        client,
        headers,
        patient_id,
        extraction["id"],
        decision="accept",
        accepted_entities={"medications": ["diazepam"]},
    )
    late_reject = _review(client, headers, patient_id, extraction["id"], decision="reject")

    patient, _ = _state(client, headers, patient_id)
    assert (first.status_code, replay.status_code) == (200, 200)
    assert replay.json() == first.json()
    assert (divergent.status_code, late_reject.status_code) == (409, 409)
    assert patient["current_medications"] == ["sertralina"]
    history = db_session.scalar(select(func.count(PatientMedicationHistoryModel.id)))
    audits = db_session.scalar(
        select(func.count(AuditEventModel.id)).where(
            AuditEventModel.action == "patient.document.reviewed"
        )
    )
    assert (history, audits) == (1, 1)


def test_reextraction_keeps_accepted_facts_and_supersedes_old_proposal(client, headers) -> None:
    patient_id = _patient(client, headers)
    first = _extraction(client, headers, patient_id)
    accepted = _review(
        client,
        headers,
        patient_id,
        first["id"],
        decision="accept",
        accepted_entities={"medications": ["sertralina"]},
    )
    assert accepted.status_code == 200
    extract_url = f"/api/patients/{patient_id}/documents/{first['document_id']}/extract"
    second = client.post(extract_url, headers=headers).json()
    third = client.post(extract_url, headers=headers).json()

    stale = _review(client, headers, patient_id, second["id"], decision="reject")
    _, during = _state(client, headers, patient_id)
    rejected = _review(client, headers, patient_id, third["id"], decision="reject")
    _, after = _state(client, headers, patient_id)

    assert stale.status_code == 409
    assert rejected.status_code == 200
    for bundle in (during, after):
        assert bundle["reviewed_entities"]["medications"] == ["sertralina"]


def test_accepting_a_second_reading_adds_to_what_was_accepted(client, headers) -> None:
    patient_id = _patient(client, headers)
    first = _extraction(client, headers, patient_id)
    url = f"/api/patients/{patient_id}/documents/{first['document_id']}/extract"

    def accept(extraction_id: int, name: str) -> None:
        answer = _review(
            client,
            headers,
            patient_id,
            extraction_id,
            decision="accept",
            accepted_entities={"medications": [name]},
        )
        assert answer.status_code == 200, answer.text

    accept(first["id"], "sertralina")
    accept(client.post(url, headers=headers).json()["id"], "diazepam")
    _, bundle = _state(client, headers, patient_id)
    assert bundle["reviewed_entities"]["medications"] == ["sertralina", "diazepam"]


def test_accepting_a_document_keeps_the_vocabulary_codes(client, headers) -> None:
    patient_id = _patient(client, headers)
    url = f"/api/patients/{patient_id}"
    stored = {
        "mental_health_factors": ["transtorno_bipolar"],
        "reproductive_gynecologic_factors": ["uso_anticoncepcional_hormonal"],
    }
    assert client.put(url, headers=headers, json=stored).status_code == 200
    extraction = _extraction(client, headers, patient_id)
    answer = _review(
        client,
        headers,
        patient_id,
        extraction["id"],
        decision="accept",
        accepted_entities={"medications": ["sertralina"]},
    )
    assert answer.status_code == 200, answer.text
    after = client.get(url, headers=headers).json()
    assert {field: after[field] for field in stored} == stored


@pytest.mark.skipif(
    not os.getenv("PRESCRIPTA_TEST_DATABASE_URL", "").startswith("postgresql"),
    reason="Concorrência real exige PostgreSQL (PRESCRIPTA_TEST_DATABASE_URL).",
)
def test_concurrent_reviews_apply_exactly_one_decision(client, headers, db_session) -> None:
    for _ in range(5):
        patient_id = _patient(client, headers)
        extraction = _extraction(client, headers, patient_id)
        barrier = threading.Barrier(2)
        results: dict[str, int] = {}

        def submit(
            name: str,
            barrier: threading.Barrier = barrier,
            results: dict[str, int] = results,
            patient_id: int = patient_id,
            extraction_id: int = extraction["id"],
        ) -> None:
            barrier.wait()
            results[name] = _review(
                client,
                headers,
                patient_id,
                extraction_id,
                decision="accept",
                accepted_entities={"medications": [name]},
            ).status_code

        threads = [threading.Thread(target=submit, args=(n,)) for n in ("sertralina", "diazepam")]
        [thread.start() for thread in threads]
        [thread.join() for thread in threads]

        patient, _ = _state(client, headers, patient_id)
        assert sorted(results.values()) == [200, 409]
        winner = next(name for name, code in results.items() if code == 200)
        assert patient["current_medications"] == [winner]


@pytest.mark.skipif(
    not os.getenv("PRESCRIPTA_TEST_DATABASE_URL", "").startswith("postgresql"),
    reason="Concorrência real exige PostgreSQL (PRESCRIPTA_TEST_DATABASE_URL).",
)
def test_concurrent_reviews_of_two_documents_lose_no_update(client, headers) -> None:
    for _ in range(5):
        patient_id = _patient(client, headers)
        names = ("sertralina", "diazepam")
        extractions = {
            name: _extraction(client, headers, patient_id, f"Paciente usa {name}.")["id"]
            for name in names
        }
        barrier = threading.Barrier(2)

        def submit(
            name: str,
            barrier: threading.Barrier = barrier,
            extractions: dict[str, int] = extractions,
            patient_id: int = patient_id,
        ) -> None:
            barrier.wait()
            _review(
                client,
                headers,
                patient_id,
                extractions[name],
                decision="accept",
                accepted_entities={"medications": [name]},
            )

        threads = [threading.Thread(target=submit, args=(n,)) for n in names]
        [thread.start() for thread in threads]
        [thread.join() for thread in threads]

        patient, _ = _state(client, headers, patient_id)
        assert sorted(patient["current_medications"]) == sorted(names)


def test_automatic_summary_with_line_breaks_stays_out_of_the_context(
    client: TestClient, headers: dict[str, str]
) -> None:
    patient_id = _patient(client, headers)
    text = "Laudo sintetico\nMae com HIV positivo\n\nUsa sertralina."
    extraction = _extraction(client, headers, patient_id, text)
    reviewed = _review(
        client,
        headers,
        patient_id,
        extraction["id"],
        decision="accept",
        accepted_entities={"medications": ["sertralina"]},
    )
    assert reviewed.status_code == 200, reviewed.text
    bundle = client.get(f"/api/patients/{patient_id}/knowledge-bundle", headers=headers)
    assert "sertralina" in bundle.text
    assert "HIV" not in bundle.text
