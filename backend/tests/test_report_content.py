"""O relatório mostra o que falta, o que foi negado e nenhum código interno."""

import re
from io import BytesIO

import pytest
from pypdf import PdfReader

from app.database.seed import DEMO_USERS, seed_demo_data

INTERNAL = re.compile(
    r"\b(atencao|critico|manual_curated|lexical_demo|demo_curated|pending_review|"
    r"confirmed_absent|unknown|severity|jurisdiction|review_status|validation_status|None|"
    r"deterministico|nao|decisao)\b"
)
DOT_NUMBER = re.compile(r"\d+\.\d+ (?:mg|dias|x ao dia)")


@pytest.fixture
def checked(client, db_session, auth_headers):
    seed_demo_data(db_session)
    doctor = next(item for item in DEMO_USERS if item[1] == "medico@prescripta.local")
    headers = auth_headers(doctor[1], doctor[2])

    def check(dose_mg: float = 100, **person):
        patient = client.post(
            "/api/patients",
            headers=headers,
            json={"name": "Pessoa de teste", "age": 40, "weight_kg": 70} | person,
        ).json()
        result = client.post(
            "/api/prescriptions/check",
            headers=headers,
            json={
                "patient_id": patient["id"],
                "medication_id": 2,
                "dose_mg": dose_mg,
                "frequency_per_day": 2,
                "duration_days": 5,
                "route": "oral",
            },
        ).json()
        root = f"/api/reports/prescriptions/{result['audit_id']}"
        preview = client.get(f"{root}/preview", headers=headers).json()

        def pdf(path: str) -> str:
            answer = client.post(f"{root}{path}", headers=headers)
            assert answer.status_code == 200, answer.text
            pages = PdfReader(BytesIO(answer.content)).pages
            return " ".join(" ".join(page.extract_text() for page in pages).split())

        plain = re.sub(r"<style.*?</style>|<[^>]+>", " ", preview["html"], flags=re.S)
        result["missing"] = preview["evidence_bundle"]["patient_context"]["missing_data"]
        return result, " ".join(plain.split()), pdf("/pdf"), pdf("/patient-guidance.pdf")

    return check


def test_report_shows_what_is_missing_and_what_was_denied(checked) -> None:
    result, page, pdf, guidance = checked(
        renal_condition="sem_doenca_renal_conhecida", diabetes=True
    )
    missing = result["missing"]
    assert missing
    for text in (page, pdf):
        assert re.search(r"Doença renal:? não, confirmado", text)
        assert re.search(r"Doença hepática:? não informado", text)
        assert re.search(r"Diabetes:? sim", text)
        assert "Dados que faltam" in text
        assert all(" ".join(item.split()) in text for item in missing)
    assert "O que a equipe ainda precisa confirmar" in guidance


def test_report_names_the_condition_instead_of_its_code(checked) -> None:
    _, page, pdf, _ = checked(renal_condition="drc_estagio_3")
    for text in (page, pdf):
        assert "drc_estagio_3" not in text
        assert re.search(r"Doença renal:? Doença renal crônica estágio 3", text)


def test_report_uses_words_and_brazilian_numbers(checked) -> None:
    _, *texts = checked()
    for text in texts:
        assert INTERNAL.search(text) is None, INTERNAL.search(text)
        assert DOT_NUMBER.search(text) is None, DOT_NUMBER.search(text)
        assert "100 mg" in text and "5 dias" in text


def test_a_blocked_prescription_does_not_become_an_instruction_for_the_patient(checked) -> None:
    result, page, _, guidance = checked(dose_mg=40_000)
    assert result["status"] == "bloqueado"
    assert "Bloqueado" in page
    assert "bloqueou esta prescrição" in guidance
    assert "40000 mg" not in guidance and "Dose registrada" not in guidance


def test_protocol_report_has_no_field_names(client, db_session, auth_headers) -> None:
    seed_demo_data(db_session)
    doctor = next(item for item in DEMO_USERS if item[1] == "medico@prescripta.local")
    headers = auth_headers(doctor[1], doctor[2])
    run = client.post(
        "/api/protocols/hipoglicemia/run",
        headers=headers,
        json={
            "patient_id": 1,
            "context": {"glucose_mg_dl": 52, "conscious": True, "can_swallow": True},
            "selected_step_orders": [1],
        },
    ).json()
    number = run.get("id") or run.get("run_id")
    answer = client.get(f"/api/reports/protocol-runs/{number}/preview", headers=headers)
    text = re.sub(r"<style.*?</style>|<[^>]+>", " ", answer.json()["html"], flags=re.S)
    assert "Classificação glicêmica: Hipoglicemia provável: 52 mg/dL" in text
    assert "Gravidade" in text and "condição renal" in text
    assert re.search(r"renal_condition|functional_profile|'label'|\bhigh\b|bundle", text) is None
