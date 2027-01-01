from dataclasses import replace
from decimal import Decimal

import pytest

from app.domain.medication import Medication
from app.domain.patient import Patient
from app.domain.prescription import PrescriptionInput
from app.integrations.services.clinical_deduplication_service import ClinicalDeduplicationService
from app.schemas.prescription_schema import MedicationDoseInputSchema
from app.services.clinical_context_graph import build_clinical_context_graph
from app.services.patient_identifier_service import PatientIdentifierService
from app.services.risk_engine import RiskEngine
from tests.doses import mg, mg_dose


def _patient(**overrides: object) -> Patient:
    values = {
        "id": 1,
        "name": "Paciente da segurança",
        "birth_date": None,
        "age": 36,
        "weight_kg": 70,
        "height_cm": 168,
        "allergies": [],
        "comorbidities": [],
        "current_medications": [],
        "clinical_profile_completeness_score": 90,
    }
    values.update(overrides)
    return Patient(**values)


def _medication(**overrides: object) -> Medication:
    values = {
        "id": 1,
        "brand_name": "Demo",
        "active_ingredient": "demo",
        "therapeutic_class": "teste",
        "max_daily_dose_mg": 1000,
        "max_duration_days": 10,
        "max_cumulative_dose_mg": 5000,
        "allowed_routes": ["oral"],
        "contraindications": [],
    }
    values.update(overrides)
    return Medication(**values)


def _codes(result) -> set[str]:
    return {alert.code for alert in result.alerts}


def test_exposure_plan_calculates_daily_and_cumulative_dose() -> None:
    result = RiskEngine().evaluate(
        _patient(),
        _medication(),
        PrescriptionInput(dose=mg_dose(250, 2, days=6)),
    )

    assert result.dose_summary["daily_total_mg"] == 500
    assert result.dose_summary["estimated_cumulative_dose_mg"] == 3000
    assert result.dose_summary["exposure_plan"]["calculated_cumulative_dose_mg"] == 3000


def test_monitoring_and_pharmacokinetic_profile_generate_review_alerts() -> None:
    result = RiskEngine().evaluate(
        _patient(renal_condition="funcao_renal_a_revisar"),
        _medication(
            monitoring_required=True,
            monitoring_notes="Monitorar funcao renal.",
            renal_elimination_level="alto",
        ),
        PrescriptionInput(dose=mg_dose(100, 1, days=40)),
    )

    codes = _codes(result)
    assert "MONITORING_REQUIRED" in codes
    assert "PROLONGED_USE_REVIEW" in codes
    assert "RENAL_ELIMINATION_REVIEW" in codes


@pytest.mark.parametrize(("value", "unit"), [("60", "day"), ("1440", "h"), ("60.5", "day")])
def test_a_long_use_is_noticed_in_any_unit(value: str, unit: str) -> None:
    dose = replace(mg_dose(100, 1), duration_value=Decimal(value), duration_unit=unit)
    patient, medication = _patient(), _medication(continuous_use=True)
    prescription = PrescriptionInput(dose=dose)

    codes = _codes(RiskEngine().evaluate(patient, medication, prescription))
    assert "PROLONGED_USE_REVIEW" in codes and "CONTINUOUS_USE_REVIEW" not in codes
    graph = build_clinical_context_graph(patient, medication, prescription, [])
    labels = [node["label"] for node in graph["nodes"]]
    assert "não informada" not in labels


@pytest.mark.parametrize(
    ("value", "unit"), [("3000000000", "day"), ("3651", "day"), ("90000", "h")]
)
def test_a_duration_of_more_than_ten_years_is_refused(value: str, unit: str) -> None:
    given = mg(500, 2) | {"duration_value": value, "duration_unit": unit}
    with pytest.raises(ValueError, match="dez anos"):
        MedicationDoseInputSchema.model_validate(given)


def test_neuropsychiatric_serotonergic_and_seizure_reviews() -> None:
    result = RiskEngine().evaluate(
        _patient(
            current_medications=["fluoxetina"],
            mental_health_factors=["epilepsia_convulsoes"],
        ),
        _medication(
            therapeutic_class="inibidor seletivo da recaptacao de serotonina",
            neuropsychiatric_cautions=["risco_serotoninergico", "limiar_convulsivo"],
        ),
        PrescriptionInput(dose=mg_dose(50, 1, days=5)),
    )

    codes = _codes(result)
    assert "SEROTONERGIC_REVIEW" in codes
    assert "SEIZURE_THRESHOLD_REVIEW" in codes


def test_rifamycin_contraceptive_rule_does_not_apply_to_all_antibiotics() -> None:
    patient = _patient(reproductive_gynecologic_factors=["uso_anticoncepcional_hormonal"])
    rifampicin = RiskEngine().evaluate(
        patient,
        _medication(active_ingredient="rifampicina"),
        PrescriptionInput(dose=mg_dose(300, 1, days=5)),
    )
    amoxicillin = RiskEngine().evaluate(
        patient,
        _medication(active_ingredient="amoxicilina", therapeutic_class="antibiotico"),
        PrescriptionInput(dose=mg_dose(500, 3, days=5)),
    )

    assert "RIFAMYCIN_HORMONAL_CONTRACEPTIVE_REVIEW" in _codes(rifampicin)
    assert "RIFAMYCIN_HORMONAL_CONTRACEPTIVE_REVIEW" not in _codes(amoxicillin)


def test_patient_identifier_hash_mask_and_matching(db_session) -> None:
    from app.database.models import PatientModel

    patient = PatientModel(name="Paciente Match", age=30, weight_kg=70)
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)

    identifier = PatientIdentifierService(db_session).create(
        patient_id=patient.id,
        identifier_type="hospital_record_number",
        identifier_value="HOSP-ABC-1234",
        issuing_system="hospital_demo",
        is_primary=True,
    )
    assert identifier.display_masked.endswith("1234")
    assert identifier.identifier_value_hash != "HOSP-ABC-1234"


def test_clinical_deduplication_preserves_original_value() -> None:
    result = ClinicalDeduplicationService().deduplicate_medication("Novalgina")
    condition = ClinicalDeduplicationService().deduplicate_condition("problema nos rins")

    assert result.original_value == "Novalgina"
    assert result.normalized_value == "dipirona"
    assert result.mapped_code == "dipirona"
    assert condition.original_value == "problema nos rins"
    assert condition.requires_review is True
