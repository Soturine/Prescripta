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
from app.services.clinical_terms import OTHER_NAMES, ClinicalTermResolver
from app.services.normalizer import normalize_text
from tests.doses import mg_dose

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
            prescription=PrescriptionInput(dose=mg_dose(500, 2)),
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
    names = [name for group in OTHER_NAMES.items() for name in (group[0], *group[1])]
    assert len(names) == len(set(names))
    assert all(normalize_text(name) == name for name in names)


def _product(db: Session, ingredient: str, brand: str = "Produto Teste", **values) -> Medication:
    """Produto cadastrado pela API sem vínculo com o princípio ativo."""

    record = MedicationModel(
        brand_name=brand,
        active_ingredient=ingredient,
        therapeutic_class=values.pop("therapeutic_class", "nao informada"),
        max_daily_dose_mg=4000,
        usual_dose_low=500,
        usual_dose_high=2000,
        dose_source_refs=["teste"],
        dose_rule_validation_status="curated",
        allowed_routes=["oral"],
        contraindications=[],
        **values,
    )
    db.add(record)
    db.flush()
    return Medication.from_record(record)


@pytest.mark.parametrize(
    ("ingredient", "allergy"),
    [
        ("varfarina sódica", "varfarina"),
        ("varfarina sódica", "Marevan Demo"),
        ("warfarin sodium", "varfarina"),
        ("cloridrato de sertralina", "sertralina"),
        ("dipirona monoidratada", "Novalgina"),
        ("paracetamol + codeína", "paracetamol"),
        ("fosfato de codeína + paracetamol", "codeine"),
        ("amoxicilina + clavulanato de potássio", "amoxicilina"),
        ("amoxicilina/ácido clavulânico", "amoxicillin"),
        ("sulfametoxazol + trimetoprima", "sulfametoxazol"),
        ("varfarina", "varfarina sódica"),
        ("paracetamol", "paracetamol + codeína"),
    ],
)
def test_salts_and_combinations_of_the_prescribed_drug_block(
    db_session: Session, catalog: dict[str, Medication], ingredient: str, allergy: str
) -> None:
    envelope = _evaluate(db_session, _product(db_session, ingredient), allergies=[allergy])
    assert "ALLERGY_BLOCK" in _codes(envelope)
    assert envelope.decision_status == DecisionStatus.BLOCKED


@pytest.mark.parametrize("ingredient", ["varfarina sódica", "warfarin", "Warfarin Sodium"])
def test_interaction_reaches_the_salt_of_the_prescribed_drug(
    db_session: Session, catalog: dict[str, Medication], ingredient: str
) -> None:
    envelope = _evaluate(
        db_session, _product(db_session, ingredient), current_medications=["ibuprofeno"]
    )
    assert "DRUG_INTERACTION" in _codes(envelope)


@pytest.mark.parametrize("ingredient", ["substancia nova", "dipirona + substancia nova"])
def test_unknown_ingredient_is_never_a_favorable_silence(
    db_session: Session, catalog: dict[str, Medication], ingredient: str
) -> None:
    product = _product(db_session, ingredient)
    envelope = _evaluate(db_session, product, allergies=["ibuprofeno"])
    assert envelope.coverage.status == CoverageStatus.TERMINOLOGY_UNRESOLVED
    assert "substancia nova" in " ".join(envelope.coverage.reasons)
    # Sem alergia nem uso atual não há termo que pudesse coincidir.
    alone = _evaluate(db_session, product)
    assert alone.coverage.status != CoverageStatus.TERMINOLOGY_UNRESOLVED


def test_the_link_to_one_ingredient_does_not_vouch_for_the_rest_of_the_product(
    db_session: Session, catalog: dict[str, Medication]
) -> None:
    product = _product(
        db_session,
        "dipirona + substancia nova",
        active_ingredient_id=catalog["dipirona"].active_ingredient_id,
    )
    envelope = _evaluate(db_session, product, allergies=["ibuprofeno"])
    assert envelope.coverage.status == CoverageStatus.TERMINOLOGY_UNRESOLVED
    assert "substancia nova" in " ".join(envelope.coverage.reasons)


def test_class_of_the_ingredient_reaches_a_product_that_does_not_state_it(
    db_session: Session, catalog: dict[str, Medication]
) -> None:
    for linked in (catalog["ibuprofeno"].active_ingredient_id, None):
        product = _product(db_session, "ibuprofeno", active_ingredient_id=linked)
        envelope = _evaluate(db_session, product, allergies=["AINE"])
        assert "ALLERGY_BLOCK" in _codes(envelope), linked


def test_brand_shared_by_two_drugs_identifies_neither(
    db_session: Session, catalog: dict[str, Medication]
) -> None:
    losartan = _product(db_session, "losartana", brand="Genérico")
    _product(db_session, "dipirona", brand="Genérico")
    unrelated = _evaluate(db_session, losartan, allergies=["dipirona"])
    assert "ALLERGY_BLOCK" not in _codes(unrelated)
    ambiguous = _evaluate(db_session, catalog["ibuprofeno"], allergies=["Genérico"])
    assert ambiguous.coverage.status == CoverageStatus.TERMINOLOGY_UNRESOLVED
