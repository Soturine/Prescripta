from dataclasses import fields

from app.domain.alert import RiskLevel
from app.domain.medication import Medication
from app.domain.patient import Patient
from app.domain.prescription import PrescriptionInput
from app.services.risk_engine import RiskEngine, RuleAssessment


def _patient(**overrides: object) -> Patient:
    values = {
        "id": 1,
        "name": "Paciente",
        "birth_date": None,
        "age": 40,
        "weight_kg": 70,
        "height_cm": 170,
        "allergies": [],
        "comorbidities": [],
        "current_medications": [],
    }
    values.update(overrides)
    return Patient(**values)


def _medication(**overrides: object) -> Medication:
    values = {
        "id": 1,
        "brand_name": "Seguro",
        "active_ingredient": "seguridina",
        "therapeutic_class": "teste",
        "max_daily_dose_mg": 1000,
        "allowed_routes": ["oral"],
        "contraindications": [],
        "notes": None,
    }
    values.update(overrides)
    return Medication(**values)


def test_polypharmacy_generates_moderate_alert() -> None:
    result = RiskEngine().evaluate(
        _patient(current_medications=["a", "b", "c", "d", "e"]),
        _medication(),
        PrescriptionInput(dose_mg=100, frequency_per_day=1, route="oral"),
    )

    polypharmacy = next(alert for alert in result.alerts if alert.code == "POLYPHARMACY")
    assert polypharmacy.severity == RiskLevel.MODERATE


def test_the_engine_reports_alerts_and_leaves_the_decision_to_the_orchestrator() -> None:
    """ADR 012: um segundo status calculado aqui já divergiu da decisão final."""

    assert {field.name for field in fields(RuleAssessment)} == {"alerts", "dose_summary"}


def test_release_when_no_relevant_risk_exists() -> None:
    result = RiskEngine().evaluate(
        _patient(),
        _medication(),
        PrescriptionInput(dose_mg=100, frequency_per_day=1, route="oral"),
    )

    assert result.alerts == []


def test_invalid_route_generates_high_alert() -> None:
    result = RiskEngine().evaluate(
        _patient(),
        _medication(allowed_routes=["oral"]),
        PrescriptionInput(dose_mg=100, frequency_per_day=1, route="intravenosa"),
    )

    invalid_route = next(alert for alert in result.alerts if alert.code == "INVALID_ROUTE")
    assert invalid_route.severity == RiskLevel.HIGH
