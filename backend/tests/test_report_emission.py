"""Leitura não emite, emissão repetida não duplica e exportação não vira fórmula."""

import csv
import io

import pytest
from sqlalchemy import func, select

from app.database.models import AuditEventModel, GeneratedReportModel, PatientMedicationHistoryModel
from app.reports.csv_exporter import export_csv_bytes
from app.repositories.patient_repository import PatientRepository
from app.services.ai_settings import AISettingsService
from app.services.patient_history_service import MAX_HISTORY, PatientHistoryService
from tests.test_reports_exports_audit_v080 import _admin_headers, _checked_prescription

NARRATIVE = {
    "executive_summary": "Resumo composto pelo modelo.",
    "professional_explanation": "ok",
    "patient_guidance": "ok",
    "evidence_summary": "ok",
    "missing_data_note": "",
    "functional_context_note": "",
    "reconciliation_summary": "",
    "safety_counseling_summary": "",
    "limitations_note": "ok",
    "human_review_note": "ok",
    "source_note": "ok",
    "confidence": 0.8,
    "requires_human_review": True,
    "warnings": [],
    "cited_source_ids": [],
}


@pytest.fixture
def ready(client, create_test_user, auth_headers, monkeypatch):
    """Prescrição verificada e IA externa ligada, com cada chamada ao modelo contada."""

    headers = _admin_headers(client, create_test_user, auth_headers)
    audit_id = _checked_prescription(client, headers)
    base = {"provider": "ollama", "base_url": "http://127.0.0.1:11434"}
    client.post("/api/settings/ai/credentials", headers=headers, json=base | {"persist": True})
    selected = client.post(
        "/api/settings/ai/select-model",
        headers=headers,
        json=base
        | {
            "selected_model": "modelo-teste",
            "custom_model": None,
            "enable_external_calls": True,
            "timeout_seconds": 30,
            "temperature": 0.2,
            "max_output_tokens": 900,
            "use_json_mode": True,
        },
    )
    assert selected.status_code == 200, selected.text
    calls: list[int] = []

    def complete(*_args, **_kwargs):
        calls.append(1)
        return NARRATIVE

    monkeypatch.setattr(AISettingsService, "complete_json", complete)
    return headers, audit_id, calls


def test_reading_never_calls_the_model_nor_records_an_emission(client, ready, db_session) -> None:
    headers, audit_id, calls = ready
    base = f"/api/reports/prescriptions/{audit_id}"
    for path in ("preview", "pdf", "patient-guidance.pdf"):
        assert client.get(f"{base}/{path}", headers=headers).status_code == 200
    assert calls == []
    assert db_session.scalar(select(func.count()).select_from(GeneratedReportModel)) == 0
    # O acesso continua auditado.
    actions = list(db_session.scalars(select(AuditEventModel.action)))
    assert actions.count("report.pdf_downloaded") == 2


def test_issuing_twice_is_one_report_and_one_model_call(client, ready) -> None:
    headers, audit_id, calls = ready
    base = f"/api/reports/prescriptions/{audit_id}"
    first = client.post(f"{base}/pdf", headers=headers)
    second = client.post(f"{base}/pdf", headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.content == second.content
    assert len(calls) == 1
    reports = client.get("/api/reports", headers=headers).json()
    assert len(reports) == 1 and reports[0]["ai_used"] is True
    assert "narrative_composition" not in reports[0]["metadata_json"]

    preview = client.get(f"{base}/preview", headers=headers).json()
    assert preview["narrative"]["executive_summary"] == NARRATIVE["executive_summary"]
    assert len(calls) == 1


def test_csv_text_never_becomes_a_formula() -> None:
    payloads = ['=HYPERLINK("http://x")', "+1+1", "-2+3", "@SUM(A1)", "\t=1", "  =1"]
    content = export_csv_bytes([{"texto": item, "dose": -5, "=chave": "ok"} for item in payloads])
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    assert [row["texto"] for row in rows] == [f"'{item}" for item in payloads]
    assert {row["dose"] for row in rows} == {"-5"}
    assert "'=chave" in rows[0]


def test_partial_patient_context_says_what_was_left_out(client, ready, db_session) -> None:
    headers, _audit_id, _calls = ready
    patient_id = client.get("/api/patients", headers=headers).json()[0]["id"]
    db_session.add_all(
        PatientMedicationHistoryModel(
            patient_id=patient_id,
            medication_name=f"Sintético {index}",
            status="historical",
            validation_status="reviewed",
        )
        for index in range(MAX_HISTORY + 3)
    )
    db_session.commit()
    patient = PatientRepository(db_session).get(patient_id)
    bundle = PatientHistoryService(db_session).knowledge_bundle(patient)
    assert len(bundle["medication_history"]) == MAX_HISTORY
    assert bundle["omitted"] == {"medication_history": 3}
    assert any("Contexto parcial" in item for item in bundle["limitations"])
