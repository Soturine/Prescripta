"""Uma informação a mais nunca pode apagar um risco já comprovado.

Cada caso veio da revisão da v2.0.0: o dado estava no prontuário ou na prescrição e a regra
deixava de olhar para ele.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from conftest import new_member
from sqlalchemy.orm import Session

from app.database.models import (
    ActiveIngredientModel,
    InstitutionalClinicalProtocolModel,
    InstitutionalClinicalProtocolVersionModel,
    MedicationModel,
    ProtocolMedicationScopeModel,
    ProtocolPrescribingScopeModel,
)
from app.domain.clinical_decision import DecisionStatus
from app.domain.clinical_state import ClinicalState, state_of
from app.domain.dose import MedicationDoseInput
from app.domain.medication import Medication
from app.domain.patient import Patient
from app.domain.prescription import PrescriptionInput
from app.integrations.services.clinical_deduplication_service import ClinicalDeduplicationService
from app.services.clinical_decision_orchestrator import ClinicalDecisionOrchestrator
from app.services.medication_metadata import normalize_medication_payload
from app.services.normalizer import normalize_text
from app.services.prescribing_policy import PrescribingPolicyService

PATIENT = Patient(id=1, name="P", birth_date=None, age=40, weight_kg=70, height_cm=170)
MEDICATION = Medication(
    id=1,
    brand_name="Demo",
    active_ingredient="paracetamol",
    therapeutic_class="analgesico",
    max_daily_dose_mg=4000,
    allowed_routes=["oral", "iv"],
    contraindications=[],
    dose_source_refs=["teste"],
)


def evaluate(
    patient: Patient = PATIENT,
    medication: Medication = MEDICATION,
    db: Session | None = None,
    **dose: object,
):
    values = {"amount": 500, "amount_unit": "mg", "route": "oral"} | dose
    if "max_administrations_per_day" not in values and "interval_value" not in values:
        values.setdefault("frequency_per_day", 2)
    return ClinicalDecisionOrchestrator(db).evaluate(
        patient=patient,
        medication=medication,
        prescription=PrescriptionInput(dose=MedicationDoseInput(**values)),
        user={"role": "medico"},
    )


def codes(result) -> set[str]:
    return {finding.code for finding in result.envelope.findings}


def years_ago(years: int) -> date:
    return date(date.today().year - years, 1, 1)


# --- Associações -------------------------------------------------------------------------------


def test_a_combination_keeps_its_parts_when_saved() -> None:
    saved = normalize_medication_payload({"active_ingredient": "Paracetamol + Codeína"})

    assert saved["active_ingredient"] == "paracetamol + codeina"


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("Dipirona sódica", "dipirona sodica"),
        ("Amoxicilina/Clavulanato", "amoxicilina + clavulanato"),
        ("Dipirona, Cafeína e Orfenadrina", "dipirona + cafeina + orfenadrina"),
    ],
)
def test_the_separator_does_not_matter(typed: str, expected: str) -> None:
    saved = normalize_medication_payload({"active_ingredient": typed})

    assert saved["active_ingredient"] == expected


def test_an_allergy_to_the_second_component_blocks(db_session: Session) -> None:
    ingredient = ActiveIngredientModel(
        dcb_name="paracetamol", normalized_name="paracetamol", synonyms=[], common_brands=[],
        therapeutic_classes=["analgesico"],
    )
    db_session.add(ingredient)
    db_session.flush()
    saved = normalize_medication_payload({"active_ingredient": "Paracetamol + Codeína"})
    record = MedicationModel(
        brand_name="Associação Demo",
        active_ingredient=saved["active_ingredient"],
        active_ingredient_id=ingredient.id,
        therapeutic_class="analgesico",
        max_daily_dose_mg=4000,
        allowed_routes=["oral"],
        contraindications=[],
    )
    db_session.add(record)
    db_session.flush()

    result = evaluate(
        replace(PATIENT, allergies=["codeína"]), Medication.from_record(record), db_session
    )

    assert result.envelope.decision_status == DecisionStatus.BLOCKED


@pytest.mark.parametrize("stored", ["paracetamol codeina", "paracetamol substancia nova"])
def test_a_combination_saved_without_its_separator_is_still_compared(
    db_session: Session, stored: str
) -> None:
    """Como a v2.0.0 gravava."""

    ingredients = [
        ActiveIngredientModel(
            dcb_name=name, normalized_name=name, synonyms=[], common_brands=[],
            therapeutic_classes=[],
        )
        for name in ("paracetamol", "codeina")
    ]
    db_session.add_all(ingredients)
    db_session.flush()
    record = MedicationModel(
        brand_name="Associação Demo",
        active_ingredient=stored,
        active_ingredient_id=ingredients[0].id,
        therapeutic_class="analgesico",
        max_daily_dose_mg=4000,
        allowed_routes=["oral"],
        contraindications=[],
    )
    db_session.add(record)
    db_session.flush()

    result = evaluate(
        replace(PATIENT, allergies=["codeína"]), Medication.from_record(record), db_session
    )

    assert result.envelope.decision_status == (
        DecisionStatus.BLOCKED
        if "codeina" in stored
        else DecisionStatus.INSUFFICIENT_DATA
        if result.envelope.missing_data
        else DecisionStatus.INSUFFICIENT_COVERAGE
    )
    if "codeina" not in stored:
        assert {"module": "terminology", "reason": "termo não reconhecido"} in (
            result.envelope.coverage.not_evaluated
        )


@pytest.mark.parametrize("brand", ["Dorflex", "Neosaldina", "Lisador"])
def test_a_combined_brand_is_never_reduced_to_dipyrone(brand: str) -> None:
    result = ClinicalDeduplicationService().deduplicate_medication(brand)

    assert result.mapped_code is None
    assert result.requires_review is True
    assert result.normalized_value != "dipirona"


# --- Dose ---------------------------------------------------------------------------------------


def test_an_informed_infusion_rate_does_not_hide_the_daily_excess() -> None:
    result = evaluate(
        amount=1500, frequency_per_day=4, route="iv", rate_value=100, rate_unit="mg/min"
    )

    assert "MAX_DAILY_DOSE_EXCEEDED" in codes(result)
    assert result.envelope.decision_status == DecisionStatus.BLOCKED


def test_a_procedure_note_does_not_hide_the_daily_excess() -> None:
    result = evaluate(amount=1500, frequency_per_day=4, procedure_context="sutura")

    assert "MAX_DAILY_DOSE_EXCEEDED" in codes(result)


def test_an_excess_above_the_rate_limit_survives_a_daily_dose_within_limits() -> None:
    result = evaluate(
        medication=replace(MEDICATION, max_rate=10, rate_unit="mg/min"),
        amount=100, frequency_per_day=1, route="iv", rate_value=100, rate_unit="mg/min",
    )

    assert result.dose_intelligence["status"] == "above_maximum"


def test_a_missing_item_does_not_erase_a_proven_excess() -> None:
    heavy = replace(MEDICATION, dose_calculation_basis="ideal_weight", dose_unit="mg/kg",
                    dose_mg_per_kg=10)
    result = evaluate(replace(PATIENT, height_cm=None), heavy, amount=3000, frequency_per_day=4)

    assert result.dose_intelligence["status"] == "above_maximum"
    assert result.dose_intelligence["missing_data"]


def test_a_single_dose_excess_does_not_hide_the_daily_excess() -> None:
    result = evaluate(
        medication=replace(MEDICATION, max_single_dose=1000), amount=3000, frequency_per_day=4
    )

    assert result.dose_intelligence["status"] == "above_maximum"


def test_a_single_dose_excess_does_not_hide_the_cumulative_excess() -> None:
    result = evaluate(
        medication=replace(MEDICATION, max_single_dose=1000, max_cumulative_dose_mg=5000),
        amount=1500, frequency_per_day=2, duration_value=10, duration_unit="day",
    )

    assert result.dose_intelligence["status"] == "above_cumulative_maximum"


def test_the_route_is_compared_without_case_or_accent() -> None:
    result = evaluate(route="Oral")

    assert "via compatível com a regra" not in result.dose_intelligence["missing_data"]


def test_an_as_needed_dose_respects_the_limit_of_the_condition() -> None:
    result = evaluate(
        replace(PATIENT, renal_condition="renal", comorbidities=["renal"]),
        replace(MEDICATION, condition_specific_limits={"renal": 2000}),
        amount=1000, prn=True, max_administrations_per_day=3,
    )

    assert "CONDITION_SPECIFIC_LIMIT_EXCEEDED" in codes(result)


# --- Psicotrópicos ------------------------------------------------------------------------------


def test_age_from_the_birth_date_counts_for_sedatives() -> None:
    elder = replace(PATIENT, age=None, birth_date=years_ago(80))

    assert "SEDATIVE_RESPIRATORY_ELDERLY" in codes(
        evaluate(elder, replace(MEDICATION, active_ingredient="clonazepam"))
    )


@pytest.mark.parametrize("name", ["valproato de sódio", "ácido valproico", "valproate"])
def test_valproate_is_recognized_by_any_of_its_names(name: str) -> None:
    pregnant = replace(PATIENT, pregnancy_or_lactation=True)

    assert "VALPROATE_REPRODUCTIVE_CONTEXT" in codes(
        evaluate(pregnant, replace(MEDICATION, active_ingredient=name))
    )


def test_a_brand_in_use_counts_for_the_interaction(db_session: Session) -> None:
    db_session.add(
        ActiveIngredientModel(
            dcb_name="fluoxetina", normalized_name="fluoxetina", synonyms=[],
            common_brands=["Marca Demo"], therapeutic_classes=[],
        )
    )
    db_session.flush()

    result = evaluate(
        replace(PATIENT, current_medications=["Marca Demo"]),
        replace(MEDICATION, active_ingredient="tramadol"),
        db_session,
    )

    assert "SEROTONERGIC_TRAMADOL" in codes(result)


def test_two_names_of_the_same_medicine_are_not_an_interaction() -> None:
    result = evaluate(
        replace(PATIENT, current_medications=["sertraline"]),
        replace(MEDICATION, active_ingredient="sertralina"),
    )

    assert not {code for code in codes(result) if code.startswith("SEROTONERGIC_POLY")}


# --- Estado clínico -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "denial", "evidence"),
    [
        ("renal_condition", "sem_doenca_renal_conhecida", "renal"),
        ("renal_condition", "sem_doenca_renal_conhecida", "insuficiência renal crônica"),
        ("hepatic_condition", "sem_doenca_hepatica_conhecida", "cirrose"),
        ("cardiac_condition", "sem_doenca_cardiaca_conhecida", "insuficiência cardíaca"),
        ("gastrointestinal_history", "sem_historico_gastrointestinal_conhecido", "gastrite"),
    ],
)
def test_denying_an_organ_disease_listed_as_comorbidity_is_a_conflict(
    field: str, denial: str, evidence: str
) -> None:
    patient = replace(PATIENT, comorbidities=[evidence], **{field: denial})

    assert state_of(patient, field) == ClinicalState.CONFLICTING


def test_denying_an_organ_disease_without_evidence_stays_confirmed() -> None:
    patient = replace(
        PATIENT, comorbidities=["asma"], renal_condition="sem_doenca_renal_conhecida"
    )

    assert state_of(patient, "renal_condition") == ClinicalState.CONFIRMED_ABSENT


# --- Escopo do protocolo ------------------------------------------------------------------------


def scope_errors(
    db: Session,
    patient: Patient = PATIENT,
    *,
    dose: dict[str, object] | None = None,
    contraindications: tuple[str, ...] = (),
    **limits: object,
) -> list[str]:
    now = datetime.now(UTC)
    author = new_member(
        db, "autor@test.local", name="Autor", role="admin"
    )
    record = MedicationModel(
        brand_name="Demo", active_ingredient="paracetamol", therapeutic_class="analgesico",
        max_daily_dose_mg=4000, allowed_routes=["oral"], contraindications=[],
    )
    db.add(record)
    db.flush()
    protocol = InstitutionalClinicalProtocolModel(
        institution_id="demo", code="p", name="P", created_by_user_id=author.id
    )
    db.add(protocol)
    db.flush()
    version = InstitutionalClinicalProtocolVersionModel(
        protocol_id=protocol.id, institution_id="demo", version="1", effective_from=now,
        required_capability="nursing.protocol_prescribe", required_parameters=[],
        contraindications=list(contraindications), definition_hash="0" * 64,
        created_by_user_id=author.id,
    )
    db.add(version)
    db.flush()
    db.add(ProtocolMedicationScopeModel(protocol_version_id=version.id, medication_id=record.id))
    db.add(
        ProtocolPrescribingScopeModel(
            protocol_version_id=version.id, allowed_routes=["oral"], **limits
        )
    )
    db.flush()
    values = {"amount": 500, "amount_unit": "mg", "route": "oral", "frequency_per_day": 2}
    return PrescribingPolicyService(db)._validate_protocol_scope(
        {"role": "medico"},
        record,
        PrescriptionInput(dose=MedicationDoseInput(**(dose or values))),
        patient,
        version,
    )


def test_scope_uses_the_age_from_the_birth_date(db_session: Session) -> None:
    child = replace(PATIENT, age=None, birth_date=years_ago(5))

    assert "age outside protocol scope" in scope_errors(db_session, child, min_age_years=18)


def test_scope_refuses_an_unknown_age_when_it_has_an_age_limit(db_session: Session) -> None:
    unknown = replace(PATIENT, age=None, birth_date=None)

    assert "age required by protocol scope" in scope_errors(db_session, unknown, min_age_years=18)


def test_scope_refuses_an_unknown_weight_when_it_has_a_weight_limit(db_session: Session) -> None:
    unknown = replace(PATIENT, weight_kg=None)

    errors = scope_errors(db_session, unknown, max_weight_kg=90)

    assert "weight required by protocol scope" in errors


@pytest.mark.parametrize(("ceiling", "problem"), [(12, "outside"), (None, "required by")])
def test_scope_checks_how_often_an_as_needed_dose_may_repeat(
    db_session: Session, ceiling: int | None, problem: str
) -> None:
    dose = {"amount": 500, "amount_unit": "mg", "route": "oral", "prn": True,
            "max_administrations_per_day": ceiling}

    assert f"frequency {problem} protocol scope" in scope_errors(
        db_session, dose=dose, frequency_max_per_day=4, dose_unit="mg"
    )


@pytest.mark.parametrize(
    "patient",
    [
        replace(PATIENT, allergies=["Dipirona"], term_aliases={"Dipirona": ("metamizol",)}),
        replace(PATIENT, renal_condition="insuficiencia renal"),
        replace(PATIENT, mental_health_factors=["insuficiência renal"]),
        replace(PATIENT, pregnancy_or_lactation=True),
    ],
)
def test_scope_finds_its_contraindication_wherever_the_chart_keeps_it(
    db_session: Session, patient: Patient
) -> None:
    errors = scope_errors(
        db_session, patient,
        contraindications=("Insuficiência Renal", "metamizol", "gestação ou lactação"),
    )

    assert "protocol contraindication" in errors


def test_normalizing_a_plain_name_is_unchanged() -> None:
    assert normalize_medication_payload({"active_ingredient": "Ibuprofeno"})[
        "active_ingredient"
    ] == normalize_text("ibuprofeno")
