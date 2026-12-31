"""Não informado nunca vale como "não tem", e "sem doença conhecida" nunca vale como doença.

Dados sintéticos. Cada teste segue o dado até onde ele decide algo: motor, decisão, contexto,
snapshot, relatório e migração.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.database.models import PatientModel, PrescriptionAuditModel
from app.domain.alert import PrescriptionStatus
from app.domain.clinical_state import ClinicalState, clinical_states, snapshot_states, state_of
from app.domain.document_review import states_pregnancy
from app.domain.patient import Patient
from app.domain.prescription import PrescriptionInput
from app.domain.user import UserRole
from app.reports.evidence_bundle import ReportEvidenceBundleBuilder
from app.services.ai_explainer import AIExplainer
from app.services.controlled_vocabulary import normalize_patient_clinical_fields
from app.services.risk_engine import RiskEngine
from tests.test_age_risk_composition import evaluate, medication, user
from tests.test_migrations_v086 import _alembic

RX = PrescriptionInput(dose_mg=100, frequency_per_day=1, route="oral", duration_days=3)


def _patient(**overrides: object) -> Patient:
    values: dict[str, object] = {
        "id": 1,
        "name": "Paciente fictício",
        "birth_date": None,
        "age": 40,
        "weight_kg": 70,
        "height_cm": 170,
    }
    return Patient(**(values | overrides))


def _codes(patient: Patient, **drug: object) -> set[str]:
    return {a.code for a in RiskEngine().evaluate(patient, medication(**drug), RX).alerts}


@pytest.fixture
def headers(client: TestClient, create_test_user, auth_headers) -> dict[str, str]:
    create_test_user(email="admin@states.local", role=UserRole.ADMIN)
    return auth_headers("admin@states.local", "Admin@12345")


def _create(client: TestClient, headers: dict[str, str], **fields: object) -> dict:
    body = {"name": f"Paciente Ficticio {uuid4().hex[:8]}", "age": 40, "weight_kg": 70} | fields
    response = client.post("/api/patients", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


# --- Motor e decisão ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "absent", "present", "drug", "code"),
    [
        (
            "renal_condition",
            "sem_doenca_renal_conhecida",
            "drc_estagio_4",
            {"renal_caution": True, "renal_elimination_level": "alto"},
            "RENAL_CAUTION",
        ),
        (
            "hepatic_condition",
            "sem_doenca_hepatica_conhecida",
            "cirrose",
            {"hepatic_caution": True, "hepatic_metabolism_level": "alto"},
            "HEPATIC_CAUTION",
        ),
        (
            "cardiac_condition",
            "sem_doenca_cardiaca_conhecida",
            "arritmia",
            {"cardiac_caution": True},
            "CARDIAC_CAUTION",
        ),
        (
            "gastrointestinal_history",
            "sem_historico_gastrointestinal_conhecido",
            "ulcera",
            {"gastrointestinal_caution": True},
            "GASTROINTESTINAL_CAUTION",
        ),
    ],
)
def test_only_a_finding_fires_the_organ_caution(field, absent, present, drug, code) -> None:
    assert _codes(_patient(**{field: absent}), **drug) == set()
    assert _codes(_patient(**{field: "sem_informacao"}), **drug) == set()
    assert code in _codes(_patient(**{field: present}), **drug)


def test_valproate_does_not_read_no_known_liver_disease_as_liver_disease() -> None:
    drug = medication(active_ingredient="valproato")

    def codes(value: str) -> set[str]:
        result = evaluate(
            patient=_patient(hepatic_condition=value), medication=drug, prescription=RX, user=user()
        )
        return {finding.code for finding in result.envelope.findings}

    assert "VALPROATE_HEPATIC_DISEASE" in codes("cirrose") | codes("hepatite")
    assert "VALPROATE_HEPATIC_DISEASE" not in codes("sem_doenca_hepatica_conhecida")


@pytest.mark.parametrize(
    ("field", "label", "answer", "drug"),
    [
        ("renal_condition", "condição renal", "sem_doenca_renal_conhecida", {"renal_caution": 1}),
        (
            "hepatic_condition",
            "condição hepática",
            "sem_doenca_hepatica_conhecida",
            {"hepatic_metabolism_level": "alto"},
        ),
        (
            "cardiac_condition",
            "condição cardíaca",
            "sem_doenca_cardiaca_conhecida",
            {"cardiac_caution": True},
        ),
        (
            "gastrointestinal_history",
            "histórico gastrointestinal",
            "sem_historico_gastrointestinal_conhecido",
            {"gastrointestinal_caution": True},
        ),
        (
            "pregnancy_or_lactation",
            "gestação ou lactação",
            False,
            {"reproductive_cautions": ["gestante"]},
        ),
    ],
)
def test_a_caution_that_needs_an_unanswered_question_is_never_favorable(
    field, label, answer, drug
) -> None:
    """O alerta não dispara porque ninguém respondeu; isso não pode virar resultado favorável."""

    def decide(patient: Patient, **extra: object):
        return evaluate(
            patient=patient, medication=medication(**extra), prescription=RX, user=user()
        )

    unknown = decide(_patient(), **drug).envelope
    assert unknown.missing_data == [label]
    assert unknown.legacy_status == PrescriptionStatus.ATTENTION
    # Falta de dado não vira bloqueio.
    assert unknown.decision_status.value == "insufficient_data"

    answered = decide(_patient(**{field: answer}), **drug).envelope
    assert answered.missing_data == []
    assert answered.decision_status.value == "evaluated_no_issue"

    # Quem não tem a cautela não precisa da resposta.
    assert decide(_patient()).envelope.missing_data == []


def test_compatibility_follows_the_final_decision() -> None:
    """O motor de regras não via dose, psicotrópicos nem política e dizia "alta"."""

    patient = _patient(clinical_profile_completeness_score=100)
    favorable = evaluate(patient=patient, medication=medication(), prescription=RX, user=user())
    assert favorable.legacy_result.compatibility["level"] == "alta"

    over_single_dose = evaluate(
        patient=patient,
        medication=medication(max_single_dose=50, max_single_dose_unit="mg"),
        prescription=RX,
        user=user(),
    )
    no_credentials = evaluate(
        patient=patient,
        medication=medication(),
        prescription=RX,
        user=replace_user(credential_verification_status="unverified", role="auditor"),
    )
    for result in (over_single_dose, no_credentials):
        assert result.envelope.decision_status.value != "evaluated_no_issue"
        assert result.legacy_result.compatibility["level"] != "alta"
        titles = [finding.title for finding in result.envelope.findings]
        assert result.legacy_result.compatibility["reasons"] == titles[:5]


def replace_user(**values: object):
    account = user()
    vars(account).update(values)
    return account


def test_age_from_the_birth_date_reaches_every_summary() -> None:
    patient = _patient(age=None, birth_date=date(1940, 1, 1))
    result = RiskEngine().evaluate(patient, medication(), RX)
    assert {"AGE_RISK"} == {alert.code for alert in result.alerts}
    assert result.dose_summary["anthropometrics"]["age"] == patient.computed_age
    assert result.dose_summary["anthropometrics"]["age_group"] == "idoso"


# --- Estados -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fields", "field", "expected"),
    [
        ({}, "diabetes", ClinicalState.UNKNOWN),
        ({"diabetes": False}, "diabetes", ClinicalState.CONFIRMED_ABSENT),
        ({"diabetes": True}, "diabetes", ClinicalState.PRESENT),
        ({"comorbidities": ["diabetes tipo 2"]}, "diabetes", ClinicalState.PRESENT),
        (
            {"diabetes": False, "comorbidities": ["diabetes tipo 2"]},
            "diabetes",
            ClinicalState.CONFLICTING,
        ),
        ({}, "allergies", ClinicalState.UNKNOWN),
        (
            {"confirmed_absent": frozenset({"allergies"})},
            "allergies",
            ClinicalState.CONFIRMED_ABSENT,
        ),
        ({"allergies": ["nega alergias"]}, "allergies", ClinicalState.CONFIRMED_ABSENT),
        (
            {"allergies": ["dipirona"], "confirmed_absent": frozenset({"allergies"})},
            "allergies",
            ClinicalState.CONFLICTING,
        ),
    ],
)
def test_states(fields, field, expected) -> None:
    assert state_of(_patient(**fields), field) is expected


def test_a_conflict_still_fires_the_rule() -> None:
    patient = _patient(allergies=["dipirona"], confirmed_absent=frozenset({"allergies"}))
    assert "ALLERGY_BLOCK" in _codes(patient, active_ingredient="dipirona")


def test_unlisted_text_is_kept_instead_of_becoming_no_information() -> None:
    kept = normalize_patient_clinical_fields(
        {
            "renal_condition": "nefropatia diabética",
            "hepatic_condition": "nega",
            "cardiac_condition": "não informado",
            "gastrointestinal_history": "gastrite",
            "mental_health_factors": ["esquizofrenia", "Depressão", "nenhum"],
        }
    )
    assert kept == {
        "renal_condition": "nefropatia diabética",
        "hepatic_condition": "sem_doenca_hepatica_conhecida",
        "cardiac_condition": None,
        "gastrointestinal_history": "gastrite",
        "mental_health_factors": ["esquizofrenia", "depressao"],
    }


def test_unlisted_organ_text_keeps_the_caution_and_is_reported_as_unrecognized() -> None:
    result = evaluate(
        patient=_patient(renal_condition="nefropatia diabética"),
        medication=medication(renal_caution=True),
        prescription=RX,
        user=user(),
    ).envelope
    assert "RENAL_CAUTION" in {finding.code for finding in result.findings}
    assert result.coverage.status.value == "terminology_unresolved"
    assert "nefropatia diabética" in result.coverage.reasons[0]


def test_only_pregnancy_terms_propose_pregnancy() -> None:
    for factor in ("tentando engravidar", "uso de anticoncepcional", "endometriose"):
        assert states_pregnancy({"reproductive_factors": [factor]}) is False
    for factor in ("gestante", "Grávida de 20 semanas", "lactante"):
        assert states_pregnancy({"reproductive_factors": [factor]}) is True


# --- API ---------------------------------------------------------------------------------------


def test_omitted_null_false_and_true_survive_the_round_trip(client, headers) -> None:
    for sent, stored, state in (
        ({}, None, "unknown"),
        ({"hypertension": None}, None, "unknown"),
        ({"hypertension": False}, False, "confirmed_absent"),
        ({"hypertension": True}, True, "present"),
    ):
        created = _create(client, headers, **sent)
        read = client.get(f"/api/patients/{created['id']}", headers=headers).json()
        assert read["hypertension"] is stored
        assert read["clinical_states"]["hypertension"] == state


def test_stated_none_is_stored_as_confirmed_absence(client, headers) -> None:
    created = _create(client, headers, allergies=["Nega alergias"])
    assert created["allergies"] == []
    assert created["confirmed_absent"] == ["allergies"]
    assert created["clinical_states"]["allergies"] == "confirmed_absent"
    assert created["clinical_states"]["current_medications"] == "unknown"


@pytest.mark.parametrize(
    ("sent", "field", "stored", "state"),
    [
        ({"allergies": ["Não informado"]}, "allergies", [], "unknown"),
        ({"allergies": ["dipirona", "não sabe"]}, "allergies", ["dipirona"], "present"),
        ({"allergies": ["Nega alergia"]}, "allergies", [], "confirmed_absent"),
        ({"allergies": ["Não possui alergias"]}, "allergies", [], "confirmed_absent"),
        ({"allergies": ["Nega alergias medicamentosas"]}, "allergies", [], "confirmed_absent"),
        (
            {"allergies": ["Nega alergia a penicilina"]},
            "allergies",
            ["nega alergia a penicilina"],
            "present",
        ),
        (
            {"current_medications": ["Não usa medicamentos"]},
            "current_medications",
            [],
            "confirmed_absent",
        ),
        (
            {"hepatic_condition": "Sem doença hepática"},
            "hepatic_condition",
            "sem_doenca_hepatica_conhecida",
            "confirmed_absent",
        ),
        (
            {"renal_condition": "Nega problemas renais"},
            "renal_condition",
            "sem_doenca_renal_conhecida",
            "confirmed_absent",
        ),
    ],
)
def test_a_denial_or_a_missing_answer_in_words(client, headers, sent, field, stored, state) -> None:
    created = _create(client, headers, **sent)
    assert created[field] == stored
    assert created["clinical_states"][field] == state


def test_contradiction_is_refused_and_a_new_item_undoes_the_confirmation(client, headers) -> None:
    body = {"name": "Paciente Ficticio", "age": 40, "weight_kg": 70}
    refused = client.post(
        "/api/patients",
        headers=headers,
        json=body | {"allergies": ["dipirona"], "confirmed_absent": ["allergies"]},
    )
    assert refused.status_code == 422

    patient = _create(client, headers, confirmed_absent=["allergies"])
    url = f"/api/patients/{patient['id']}"
    triaged = client.patch(f"{url}/quick-triage", headers=headers, json={"allergies": ["dipirona"]})
    assert triaged.status_code == 200, triaged.text
    assert triaged.json()["confirmed_absent"] == []
    assert triaged.json()["clinical_states"]["allergies"] == "present"


def test_partial_edit_does_not_reset_the_profile_completeness(client, headers) -> None:
    created = _create(
        client,
        headers,
        hypertension=False,
        diabetes=True,
        renal_condition="sem_doenca_renal_conhecida",
        confirmed_absent=["allergies", "current_medications"],
    )
    assert created["clinical_profile_completeness_score"] == pytest.approx(5 / 11 * 100, abs=0.01)
    edited = client.put(
        f"/api/patients/{created['id']}", headers=headers, json={"weight_kg": 80}
    ).json()
    assert edited["clinical_profile_completeness_score"] == (
        created["clinical_profile_completeness_score"]
    )


def _check(client, headers, patient_id: int) -> dict:
    drug = client.post(
        "/api/medications",
        headers=headers,
        json={
            "brand_name": f"Ficticina {uuid4().hex[:6]}",
            "active_ingredient": "ficticina",
            "therapeutic_class": "teste",
            "max_daily_dose_mg": 1000,
            "allowed_routes": ["oral"],
        },
    )
    assert drug.status_code == 201, drug.text
    checked = client.post(
        "/api/prescriptions/check",
        headers=headers,
        json={
            "patient_id": patient_id,
            "medication_id": drug.json()["id"],
            "dose_mg": 10,
            "frequency_per_day": 1,
            "route": "oral",
        },
    )
    assert checked.status_code == 200, checked.text
    return checked.json()


def test_the_same_state_reaches_decision_snapshot_and_report(client, headers, db_session) -> None:
    patient = _create(
        client,
        headers,
        diabetes=False,
        renal_condition="sem_doenca_renal_conhecida",
        confirmed_absent=["allergies"],
    )
    checked = _check(client, headers, patient["id"])
    missing = checked["decision"]["missing_data"]
    assert {"status de hipertensão", "medicamentos atuais", "condição hepática"} <= set(missing)
    assert not {"status de diabetes", "alergias", "condição renal"} & set(missing)
    assert checked["clinical_view"]["missing_data"] == missing
    assert checked["patient_knowledge_bundle"]["structured_profile"]["clinical_states"] == (
        patient["clinical_states"]
    )

    audit = db_session.get(PrescriptionAuditModel, checked["audit_id"])
    assert audit.clinical_snapshot["patient"]["clinical_states"] == patient["clinical_states"]
    report = ReportEvidenceBundleBuilder(db_session).prescription_bundle(audit)
    assert report.patient_context.clinical_profile == {
        "renal": "confirmed_absent",
        "hepatic": "unknown",
        "cardiac": "unknown",
        "gastrointestinal": "unknown",
        "hypertension": "unknown",
        "diabetes": "confirmed_absent",
    }


def test_old_snapshot_false_is_read_as_unknown() -> None:
    """Na v1 o `false` era o valor padrão; o relatório não pode apresentá-lo como resposta."""

    states = snapshot_states({"hypertension": False, "diabetes": True, "allergies": ["x"]})
    assert (states["hypertension"], states["diabetes"]) == ("unknown", "present")


def test_the_model_does_not_receive_an_old_false_as_an_answer(db_session) -> None:
    given = AIExplainer(db_session)._minimized_snapshot(
        {"patient": {"hypertension": False, "diabetes": True}}, "medico"
    )["patient_context"]
    assert (given["hypertension"], given["diabetes"]) == (None, True)
    assert given["clinical_states"]["hypertension"] == "unknown"


def test_import_that_contradicts_a_confirmed_absence_is_a_conflict(client, headers) -> None:
    patient = _create(client, headers, confirmed_absent=["allergies"])
    batch = client.post(
        "/api/integrations/json/import",
        headers=headers,
        json={
            "consent_confirmed": True,
            "purpose": "teste",
            "authorized_by": "Paciente Ficticio",
            "source_system": "sistema_ficticio",
            "patient_id": patient["id"],
            "payload": {
                "patient": {"name": patient["name"]},
                "allergies": ["dipirona"],
            },
        },
    )
    assert batch.status_code in {200, 201}, batch.text
    base = f"/api/integrations/imports/{batch.json()['id']}/reconciliation"
    item = next(
        item
        for item in client.get(base, headers=headers).json()["items"]
        if item["field_path"] == "allergies"
    )
    assert (item["badge"], item["conflict"]) == ("conflito", True)

    # O aceite em lote não decide conflito; o aceite humano do item desfaz a confirmação.
    client.post(f"{base}/accept-safe", headers=headers)
    url = f"/api/patients/{patient['id']}"
    assert client.get(url, headers=headers).json()["allergies"] == []
    accepted = client.post(
        f"{base}/items/{item['item_id']}/accept", headers=headers, json={"justification": "ok"}
    )
    assert accepted.status_code == 200, accepted.text
    after = client.get(url, headers=headers).json()
    assert after["allergies"] == ["dipirona"]
    assert after["clinical_states"]["allergies"] == "present"


@pytest.mark.parametrize("sent", [None, "sem_informacao"])
def test_cds_reports_the_caution_it_could_not_evaluate(client, headers, db_session, sent) -> None:
    from app.database.models import MedicationModel

    drug = MedicationModel(
        brand_name="Renalina Ficticia",
        active_ingredient="renalina ficticia",
        therapeutic_class="teste",
        max_daily_dose_mg=1000,
        allowed_routes=["oral"],
        contraindications=[],
        renal_caution=True,
    )
    db_session.add(drug)
    db_session.commit()

    def ask(renal: str | None) -> dict:
        response = client.post(
            "/api/cds/prescription-check",
            headers=headers,
            json={
                "patient": {
                    "age": 40,
                    "weight_kg": 70,
                    "hypertension": False,
                    "diabetes": False,
                    "renal_condition": renal,
                },
                "medication_request": {
                    "medication_id": drug.id,
                    "dose_mg": 10,
                    "frequency_per_day": 1,
                    "route": "oral",
                },
                "allergies": [],
                "conditions": [],
                "current_medications": [],
            },
        )
        assert response.status_code == 200, response.text
        return response.json()

    assert "condição renal" in ask(sent)["decision"]["missing_data"]
    assert "condição renal" not in ask("sem_doenca_renal_conhecida")["decision"]["missing_data"]


# --- Migração ----------------------------------------------------------------------------------


def test_migration_keeps_true_and_turns_ambiguous_false_into_unknown(tmp_path: Path) -> None:
    backend = Path(__file__).parents[1]
    url = f"sqlite:///{(tmp_path / 'states.db').as_posix()}"
    env = os.environ | {
        "PRESCRIPTA_ENV": "test",
        "PRESCRIPTA_AUTO_SEED": "false",
        "PRESCRIPTA_DATABASE_URL": url,
    }
    _alembic(backend, env, "upgrade", "f45e60718293")
    engine = create_engine(url)
    insert = text(
        "INSERT INTO patients (id, institution_id, name, weight_kg, allergies, comorbidities,"
        " current_medications, mental_health_factors, reproductive_gynecologic_factors,"
        " adverse_reactions, hypertension, diabetes, clinical_profile_completeness_score)"
        " VALUES (:id, 'demo', 'F', 70, '[]', '[]', '[]', '[]', '[]', '[]', :h, :d, :s)"
    )
    with engine.begin() as connection:
        connection.execute(insert, {"id": 1, "h": True, "d": False, "s": 50.0})
        connection.execute(insert, {"id": 2, "h": False, "d": False, "s": 18.18})
    _alembic(backend, env, "upgrade", "head")
    query = text(
        "SELECT hypertension, diabetes, confirmed_absent, clinical_profile_completeness_score"
        " FROM patients ORDER BY id"
    )
    with engine.connect() as connection:
        rows = connection.execute(query).all()
    assert [tuple(row[:3]) for row in rows] == [(1, None, "[]"), (None, None, "[]")]
    assert [row[3] for row in rows] == pytest.approx([50 - 100 / 11, 0], abs=0.02)

    _alembic(backend, env, "downgrade", "f45e60718293")
    with engine.connect() as connection:
        flags = connection.execute(
            text("SELECT hypertension, diabetes FROM patients ORDER BY id")
        ).all()
    engine.dispose()
    assert [tuple(row) for row in flags] == [(1, 0), (0, 0)]


def test_record_and_domain_entity_agree_on_every_state() -> None:
    record = PatientModel(
        name="F",
        age=40,
        weight_kg=70,
        allergies=["dipirona"],
        comorbidities=[],
        current_medications=[],
        renal_condition="sem_doenca_renal_conhecida",
        hepatic_condition="sem_informacao",
        diabetes=False,
        confirmed_absent=["comorbidities"],
    )
    entity = Patient.from_record(record)
    assert clinical_states(record) == entity.states == replace(entity, name="G").states


def test_a_local_database_from_1_2_1_accepts_a_patient_without_answers(tmp_path: Path) -> None:
    """O modo local não usa migração: abrir a versão nova sobre o arquivo antigo tem de bastar."""

    backend = Path(__file__).parents[1]
    url = f"sqlite:///{(tmp_path / 'local.db').as_posix()}"
    env = os.environ | {
        "PRESCRIPTA_ENV": "test",
        "PRESCRIPTA_AUTO_SEED": "false",
        "PRESCRIPTA_DATABASE_URL": url,
    }
    _alembic(backend, env, "upgrade", "f45e60718293")
    engine = create_engine(url)
    insert = text(
        "INSERT INTO patients (id, institution_id, name, weight_kg, allergies, comorbidities,"
        " current_medications, mental_health_factors, reproductive_gynecologic_factors,"
        " adverse_reactions, hypertension, diabetes, clinical_profile_completeness_score)"
        " VALUES (:id, 'demo', 'F', 70, '[]', '[]', '[]', '[]', '[]', '[]', :h, :d, 50.0)"
    )
    with engine.begin() as connection:
        connection.execute(insert, {"id": 1, "h": True, "d": False})
    script = "from app.database.session import init_db; init_db()"
    for _ in range(2):
        subprocess.run([sys.executable, "-c", script], cwd=backend, env=env, check=True)
    with engine.begin() as connection:
        connection.execute(insert, {"id": 2, "h": None, "d": None})
        rows = connection.execute(
            text(
                "SELECT hypertension, diabetes, clinical_profile_completeness_score"
                " FROM patients ORDER BY id"
            )
        ).all()
    engine.dispose()
    assert tuple(rows[0][:2]) == (1, None) and tuple(rows[1][:2]) == (None, None)
    assert rows[0][2] == pytest.approx(50 - 100 / 11, abs=0.02)
