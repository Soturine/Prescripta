"""Alergia escrita com sinônimo, marca, sal ou em inglês precisa bloquear igual ao nome DCB."""

from __future__ import annotations

from dataclasses import replace

import pytest
from sqlalchemy.orm import Session

from app.database.models import ActiveIngredientModel, MedicationModel
from app.domain.clinical_decision import CoverageStatus, DecisionStatus
from app.domain.medication import Medication
from app.domain.patient import Patient
from app.domain.prescription import PrescriptionInput
from app.services.clinical_decision_orchestrator import ClinicalDecisionOrchestrator
from app.services.clinical_terms import ENGLISH_NAMES, ClinicalTermResolver
from app.services.normalizer import normalize_text

PATIENT = Patient(id=1, name="P", birth_date=None, age=40, weight_kg=70, height_cm=170)


@pytest.fixture
def catalog(db_session: Session) -> dict[str, Medication]:
    records = {}
    for dcb, synonyms, brands, brand, klass in (
        ("dipirona", ["metamizol", "dipirona sódica"], ["Anador"], "Novalgina", "analgesico"),
        ("ibuprofeno", [], ["Ibuvida"], "Ibu Demo", "Anti-inflamatório não esteroidal"),
        ("varfarina", [], ["Marevan Demo"], "Marevan Demo", "anticoagulante"),
        ("valproato de sodio", [], [], "Valpro Demo", "psicotropico"),
    ):
        ingredient = ActiveIngredientModel(
            dcb_name=dcb,
            normalized_name=normalize_text(dcb),
            synonyms=synonyms,
            common_brands=brands,
            therapeutic_classes=[klass],
        )
        db_session.add(ingredient)
        db_session.flush()
        record = MedicationModel(
            brand_name=brand,
            active_ingredient="valproato" if dcb.startswith("valproato") else dcb,
            active_ingredient_id=ingredient.id,
            therapeutic_class=klass,
            max_daily_dose_mg=4000,
            usual_dose_low=500,
            dose_source_refs=["teste"],
            dose_rule_validation_status="curated",
            usual_dose_high=2000,
            allowed_routes=["oral"],
            contraindications=["ulcera ativa"],
        )
        db_session.add(record)
        db_session.flush()
        records[dcb] = Medication.from_record(record)
    return records


def _evaluate(db: Session, medication: Medication, **patient: list[str]):
    return (
        ClinicalDecisionOrchestrator(db)
        .evaluate(
            patient=replace(PATIENT, **patient),
            medication=medication,
            prescription=PrescriptionInput(dose_mg=500, frequency_per_day=2, route="oral"),
            user={"role": "medico"},
        )
        .envelope
    )


def _codes(envelope) -> set[str]:
    return {finding.code for finding in envelope.findings}


@pytest.mark.parametrize(
    "allergy",
    [
        "dipirona",
        "Dipirona Sódica",
        "METAMIZOL",
        "Novalgina",
        "anador",
        "dipyrone",
        "metamizole",
        "alergia à dipirona",
        "Allergic to dipyrone",
        "dipyrone allergy",
    ],
)
def test_every_declared_name_of_the_allergen_blocks(
    db_session: Session, catalog: dict[str, Medication], allergy: str
) -> None:
    envelope = _evaluate(db_session, catalog["dipirona"], allergies=[allergy])
    assert "ALLERGY_BLOCK" in _codes(envelope)
    assert envelope.decision_status == DecisionStatus.BLOCKED


@pytest.mark.parametrize("allergy", ["ibuprofen", "amoxicillin", "nenhuma", "NKDA"])
def test_other_known_answers_do_not_block_nor_reduce_coverage(
    db_session: Session, catalog: dict[str, Medication], allergy: str
) -> None:
    envelope = _evaluate(db_session, catalog["dipirona"], allergies=[allergy])
    assert "ALLERGY_BLOCK" not in _codes(envelope)
    assert envelope.coverage.status != CoverageStatus.TERMINOLOGY_UNRESOLVED


def test_class_and_linked_ingredient_names_block(
    db_session: Session, catalog: dict[str, Medication]
) -> None:
    for name in ("AINE", "NSAIDs"):
        envelope = _evaluate(db_session, catalog["ibuprofeno"], allergies=[name])
        assert "ALLERGY_BLOCK" in _codes(envelope), name
    # O produto diz "valproato"; o catálogo, "valproato de sódio".
    for name in ("valproato de sódio", "valproic acid"):
        envelope = _evaluate(db_session, catalog["valproato de sodio"], allergies=[name])
        assert "ALLERGY_BLOCK" in _codes(envelope), name


@pytest.mark.parametrize("current", ["varfarina", "warfarin", "Marevan Demo"])
def test_interaction_is_found_by_any_name_without_counting_the_drug_twice(
    db_session: Session, catalog: dict[str, Medication], current: str
) -> None:
    envelope = _evaluate(db_session, catalog["ibuprofeno"], current_medications=[current])
    assert "DRUG_INTERACTION" in _codes(envelope)
    assert "POLYPHARMACY" not in _codes(envelope)


@pytest.mark.parametrize("field", ["allergies", "current_medications", "comorbidities"])
def test_unrecognized_term_never_ends_in_a_favorable_silence(
    db_session: Session, catalog: dict[str, Medication], field: str
) -> None:
    envelope = _evaluate(db_session, catalog["dipirona"], **{field: ["dipirrona xyz"]})
    assert "ALLERGY_BLOCK" not in _codes(envelope)
    assert envelope.coverage.status == CoverageStatus.TERMINOLOGY_UNRESOLVED
    assert envelope.decision_status == DecisionStatus.INSUFFICIENT_COVERAGE
    assert "dipirrona xyz" in " ".join(envelope.coverage.reasons)
    assert any("Conferir manualmente" in action for action in envelope.required_actions)


@pytest.mark.parametrize(
    "condition",
    ["Chronic kidney disease", "doença renal crônica", "Úlcera ativa", "Epilepsia/convulsões"],
)
def test_known_conditions_are_recognized_in_both_languages(
    db_session: Session, catalog: dict[str, Medication], condition: str
) -> None:
    resolved = ClinicalTermResolver(db_session).resolve(replace(PATIENT, comorbidities=[condition]))
    assert resolved.unresolved == ()
    assert resolved.patient.comorbidities == [condition]


def test_english_names_never_point_to_two_ingredients() -> None:
    names = [name for group in ENGLISH_NAMES.items() for name in (group[0], *group[1])]
    assert len(names) == len(set(names))
    assert all(normalize_text(name) == name for name in names)
