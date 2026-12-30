"""RE-A03: contexto de paciente nunca sai para provider externo.

Um transporte falso captura o payload efetivo enviado à rede. Os canários são sintéticos e ficam em
campos aninhados, onde minimização por regex ou denylist costuma falhar.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import (
    AIProviderSettingsModel,
    PatientClinicalDocumentModel,
    PatientModel,
)
from app.domain.user import UserRole
from app.services.ai_settings import (
    _MEMORY_CREDENTIALS,
    AIConfigurationError,
    AISettingsService,
)

CANARY = "CANARIO-SINTETICO-7731"


@pytest.fixture
def wire(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    sent: list[dict[str, Any]] = []

    def capture(_self, config, method, url, **kwargs: Any) -> httpx.Response:
        sent.append({"provider": config.provider, "url": url, "body": kwargs.get("json_body")})
        request = httpx.Request(method, url)
        content = json.dumps({"ok": True})
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [{"message": {"content": content}}],
                "message": {"content": content},
            },
        )

    monkeypatch.setattr(AISettingsService, "_request_outbound", capture)
    monkeypatch.setattr(AISettingsService, "_api_key", lambda _self, _provider: "sk-test-fake")
    return sent


def _enable(db: Session, provider: str) -> None:
    _MEMORY_CREDENTIALS.clear()
    db.add(
        AIProviderSettingsModel(
            provider=provider, selected_model="modelo-teste", enable_external_calls=True
        )
    )
    db.commit()


def _use_local_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        AISettingsService, "_env_base_url", lambda _self, _provider: "http://127.0.0.1:11434"
    )


@pytest.mark.parametrize("classification", ["sensitive", "restricted", "nao_classificado", ""])
def test_gateway_denies_external_provider_before_network(
    db_session: Session, wire, classification
) -> None:
    _enable(db_session, "openai")
    with pytest.raises(AIConfigurationError):
        AISettingsService(db_session).complete_json(
            system_instructions="x",
            payload={"nested": [{"deep": CANARY}]},
            purpose="teste",
            data_classification=classification,
        )
    assert wire == []


def test_gateway_requires_an_explicit_classification(db_session: Session, wire) -> None:
    _enable(db_session, "openai")
    with pytest.raises(TypeError):
        AISettingsService(db_session).complete_json(
            system_instructions="x", payload={}, purpose="teste"
        )
    assert wire == []


def test_gateway_allows_public_external_and_sensitive_local(
    db_session: Session, wire, monkeypatch
) -> None:
    _enable(db_session, "openai")
    service = AISettingsService(db_session)
    service.complete_json(
        system_instructions="x", payload={}, purpose="teste", data_classification="public"
    )
    _use_local_url(monkeypatch)
    service.complete_json(
        system_instructions="x",
        payload={},
        purpose="teste",
        data_classification="sensitive",
        config=service.runtime_config(provider_override="ollama", model_override="local"),
    )
    assert [item["provider"] for item in wire] == ["openai", "ollama"]


@pytest.fixture
def patient_with_canaries(
    client: TestClient, db_session: Session, create_test_user, auth_headers
) -> tuple[dict[str, str], int, int]:
    create_test_user(email="admin@egress.local", role=UserRole.ADMIN)
    headers = auth_headers("admin@egress.local", "Admin@12345")
    patient_id = client.post(
        "/api/patients",
        headers=headers,
        json={
            "name": f"Paciente {CANARY}",
            "age": 40,
            "weight_kg": 70,
            "comorbidities": [CANARY],
            "clinical_notes": CANARY,
        },
    ).json()["id"]
    document = client.post(
        f"/api/patients/{patient_id}/documents",
        headers=headers,
        json={
            "title": f"Laudo {CANARY}",
            "raw_text": f"Texto {CANARY}",
            "structured_payload": {"a": {"b": [{"contato": CANARY}]}},
        },
    ).json()
    assert db_session.get(PatientModel, patient_id) is not None
    assert db_session.get(PatientClinicalDocumentModel, document["id"]) is not None
    return headers, patient_id, document["id"]


def _medication(client: TestClient, headers: dict[str, str]) -> int:
    response = client.post(
        "/api/medications",
        headers=headers,
        json={
            "brand_name": "Demo Egress",
            "active_ingredient": "dipirona",
            "therapeutic_class": "analgesico",
            "max_daily_dose_mg": 4000,
            "allowed_routes": ["oral"],
            "contraindications": [],
            "notes": "Demo.",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_every_patient_flow_keeps_canaries_off_the_wire(
    client: TestClient, db_session: Session, wire, patient_with_canaries
) -> None:
    headers, patient_id, document_id = patient_with_canaries
    medication_id = _medication(client, headers)
    _enable(db_session, "openai")

    extraction = client.post(
        f"/api/patients/{patient_id}/documents/{document_id}/extract", headers=headers
    )
    checked = client.post(
        "/api/prescriptions/check",
        headers=headers,
        json={
            "patient_id": patient_id,
            "medication_id": medication_id,
            "dose_mg": 500,
            "frequency_per_day": 2,
            "route": "oral",
            "duration_days": 3,
        },
    )
    audit_id = checked.json()["audit_id"]
    explained = client.post(
        "/api/prescriptions/explain", headers=headers, json={"audit_id": audit_id}
    )
    report = client.get(f"/api/reports/prescriptions/{audit_id}/preview", headers=headers)
    protocol = client.post(
        "/api/protocols/anafilaxia/explain",
        headers=headers,
        json={"context": {"observacao": CANARY}, "question": CANARY},
    )

    # Controle: os fluxos completam pelo fallback, não por erro que mascare a ausência de rede.
    assert extraction.json()["provider"] == "fallback"
    assert explained.status_code == 200, explained.text
    assert explained.json()["used_fallback"] is True
    assert report.status_code == 200, report.text
    assert report.json()["narrative_metadata"]["fallback_used"] is True
    assert protocol.status_code == 200, protocol.text
    assert protocol.json()["used_fallback"] is True
    assert CANARY not in json.dumps(wire, ensure_ascii=False)
    assert wire == []


def test_local_provider_still_receives_document_extraction(
    client: TestClient, db_session: Session, wire, patient_with_canaries, monkeypatch
) -> None:
    headers, patient_id, document_id = patient_with_canaries
    _enable(db_session, "ollama")
    _use_local_url(monkeypatch)

    response = client.post(
        f"/api/patients/{patient_id}/documents/{document_id}/extract", headers=headers
    )

    assert response.status_code == 200
    assert {item["provider"] for item in wire} == {"ollama"}
