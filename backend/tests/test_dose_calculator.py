from decimal import Decimal

import pytest

from app.domain.alert import RiskLevel
from app.domain.dose import MedicationDoseInput
from app.domain.medication import Medication
from app.domain.patient import Patient
from app.domain.prescription import PrescriptionInput
from app.services.dose_calculator import check_max_daily_dose, check_weight_based_dose


def _medication(**changes: object) -> Medication:
    values: dict = {
        "id": 1,
        "brand_name": "Dosemed",
        "active_ingredient": "dosemida",
        "therapeutic_class": "teste",
        "max_daily_dose_mg": 100,
        "allowed_routes": ["oral"],
        "contraindications": [],
    }
    return Medication(**(values | changes))


def _patient(weight_kg: float = 20) -> Patient:
    return Patient(
        id=1,
        name="Paciente Fictício",
        birth_date=None,
        age=8,
        weight_kg=weight_kg,
        height_cm=None,
    )


def _daily(dose_mg: float, frequency_per_day: int = 1) -> PrescriptionInput:
    return PrescriptionInput(dose_mg=dose_mg, frequency_per_day=frequency_per_day, route="oral")


def _as_needed(amount_mg: str, maximum: int | None) -> PrescriptionInput:
    dose = MedicationDoseInput(
        amount=Decimal(amount_mg),
        amount_unit="mg",
        route="oral",
        prn=True,
        max_administrations_per_day=maximum,
    )
    return PrescriptionInput(dose_mg=None, frequency_per_day=None, route="oral", dose=dose)


def test_blocks_when_daily_dose_exceeds_maximum() -> None:
    prescription = _daily(60, 2)

    alerts = check_max_daily_dose(_medication(), prescription)

    assert prescription.daily_total_mg == 120
    assert alerts[0].severity == RiskLevel.CRITICAL


def test_daily_maximum_is_the_last_accepted_dose() -> None:
    assert check_max_daily_dose(_medication(), _daily(20)) == []
    assert check_max_daily_dose(_medication(), _daily(50, 2)) == []
    [alert] = check_max_daily_dose(_medication(), _daily(100.01))
    assert alert.code == "MAX_DAILY_DOSE_EXCEEDED"


def test_as_needed_dose_is_checked_by_its_daily_ceiling() -> None:
    assert check_max_daily_dose(_medication(), _as_needed("25", 4)) == []
    [alert] = check_max_daily_dose(_medication(), _as_needed("25", 5))
    assert alert.code == "MAX_DAILY_DOSE_EXCEEDED"


# 1,5 mg/kg em 20 kg dá 30 mg por dia. O valor é calculado à mão, não copiado do código.
@pytest.mark.parametrize(
    ("dose_mg", "exceeds"), [(10, False), (30, False), (30.01, True), (90, True)]
)
def test_weight_limit_is_dose_per_kg_times_weight(dose_mg: float, exceeds: bool) -> None:
    medication = _medication(dose_by_weight_enabled=True, dose_mg_per_kg=1.5)

    alerts = check_weight_based_dose(_patient(), medication, _daily(dose_mg))

    assert [alert.code for alert in alerts] == (["WEIGHT_BASED_DOSE_EXCEEDED"] if exceeds else [])
    if exceeds:
        assert alerts[0].severity == RiskLevel.HIGH
        assert "30 mg/dia" in alerts[0].description


def test_weight_limit_follows_the_patient_weight() -> None:
    medication = _medication(dose_by_weight_enabled=True, dose_mg_per_kg=1.5)

    assert check_weight_based_dose(_patient(40), medication, _daily(60)) == []
    assert check_weight_based_dose(_patient(39), medication, _daily(60))


def test_weight_limit_covers_as_needed_doses() -> None:
    medication = _medication(dose_by_weight_enabled=True, dose_mg_per_kg=1.5)

    assert check_weight_based_dose(_patient(), medication, _as_needed("10", 3)) == []
    assert check_weight_based_dose(_patient(), medication, _as_needed("10", 4))
    assert check_weight_based_dose(_patient(), medication, _as_needed("10", None)) == []


@pytest.mark.parametrize(
    "rule",
    [
        {"dose_by_weight_enabled": False, "dose_mg_per_kg": 1.5},
        {"dose_by_weight_enabled": True, "dose_mg_per_kg": None},
    ],
)
def test_weight_rule_needs_both_the_switch_and_the_value(rule: dict) -> None:
    assert check_weight_based_dose(_patient(), _medication(**rule), _daily(500)) == []
