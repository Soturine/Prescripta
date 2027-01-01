"""Extração com escopo: negação, tempo, família, alergia e unidades. Textos sintéticos."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.services.clinical_text_extraction import (
    as_records,
    build_proposal,
    extract_candidates,
    fold,
    ground_external_items,
    segment,
)


def _proposal(text: str) -> dict:
    return build_proposal(extract_candidates(text))[0]


@pytest.mark.parametrize(
    ("text", "field", "expected"),
    [
        ("Paciente usa sertralina.", "medications", ["sertralina"]),
        ("Nega uso de sertralina.", "medications", []),
        ("Não usa diazepam.", "medications", []),
        ("Nega diazepam, mas usa sertralina.", "medications", ["sertralina"]),
        ("Suspendeu fluoxetina; em uso de sertralina.", "medications", ["sertralina"]),
        ("Suspendeu fluoxetina; em uso de sertralina.", "past_medications", ["fluoxetina"]),
        ("Fluoxetina suspensa em 2024.", "past_medications", ["fluoxetina"]),
        ("Alergia: dipirona.", "medications", []),
        ("Alergia: dipirona.", "allergies", ["dipirona"]),
        ("Alérgica a dipirona e penicilina.", "allergies", ["dipirona", "penicilina"]),
        ("Nega alergia a dipirona.", "allergies", []),
        ("Alergias: nega.", "allergies", []),
        ("Alergias:\n- Dipirona\n- Penicilina", "allergies", ["Dipirona", "Penicilina"]),
        ("Alergias:\n- Dipirona\n- Penicilina", "medications", []),
        ("ALERGIAS\n1. Dipirona (urticária)\n2) AAS: asma", "allergies", ["Dipirona", "AAS"]),
        ("Alergias:\nDipirona e penicilina\nEm uso de sertralina.", "medications", ["sertralina"]),
        ("Alergias:\n- nega\n\nMedicamentos:\n- sertralina", "medications", ["sertralina"]),
        ("Alergias:\n- nega\n\nMedicamentos:\n- sertralina", "allergies", []),
        ("Alergias:\n- Dipirona\nMedicamentos em uso: diazepam", "medications", ["diazepam"]),
        ("Alergias:\n- Ibuprofeno (urticária em 2019)", "allergies", ["Ibuprofeno"]),
        ("Alergia a dipirona em 2015.", "allergies", ["dipirona"]),
        ("Alergia a dipirona (urticária) e penicilina.", "allergies", ["dipirona", "penicilina"]),
        ("Reação adversa: tontura em 2019", "adverse_reactions", ["tontura em 2019"]),
        ("Alergias:\n\n- Ibuprofeno\n\n- Dipirona", "allergies", ["Ibuprofeno", "Dipirona"]),
        ("Alergias:\n \n- Ibuprofeno (urticária)", "medications", []),
        ("Alergias:\n\n- Ibuprofeno em 2019\n", "past_medications", []),
        ("Alergias:\n\nDipirona\n\nSono preservado", "allergies", ["Dipirona"]),
        ("Alergias:\n\nRetorno em 30 dias", "allergies", []),
        ("Alergias:\n\nMedicamentos:\n- sertralina", "allergies", []),
        ("Intolerância a dipirona.", "allergies", ["dipirona"]),
        ("Intolerância a dipirona.", "medications", []),
        ("Nega tabagismo, alérgica a dipirona.", "allergies", ["dipirona"]),
        ("Sem comorbidades, alergia a dipirona.", "allergies", ["dipirona"]),
        ("Glicemia 12/05/2026: 98 mg/dL", "lab_results", []),
        ("Glicemia 98 mg/dL em 12/05/2026", "lab_results", ["Glicemia 98 mg/dL"]),
        ("Mãe com diabetes.", "conditions", []),
        ("História familiar de epilepsia. Tem asma.", "conditions", ["asma"]),
        ("Suspeita de epilepsia.", "conditions", []),
        ("Paciente não gestante.", "reproductive_factors", []),
        ("Uso de carbonato de lítio.", "medications", ["carbonato de litio"]),
        ("Creatinina 1,2 mg/dL", "lab_results", ["Creatinina 1,2 mg/dL"]),
        ("Potássio: 5.1 mEq/L", "lab_results", ["Potássio: 5.1 mEq/L"]),
        ("TSH <0,5 µUI/mL", "lab_results", ["TSH <0,5 µUI/mL"]),
    ],
)
def test_assertion_scope(text: str, field: str, expected: list[str]) -> None:
    assert _proposal(text).get(field, []) == expected


def test_negated_candidates_remain_visible_with_source() -> None:
    text = "Página um.\fNega uso de sertralina."
    candidate = next(c for c in extract_candidates(text) if c.category == "medications")
    assert (candidate.assertion, candidate.page) == ("negated", 2)
    assert text[candidate.start : candidate.end] == "sertralina"
    assert "Nega uso de sertralina" in candidate.excerpt


def test_vocabulary_comes_from_the_catalog_and_respects_word_boundaries() -> None:
    found = extract_candidates("Usa Fictamina. Refere fictaminose.", ["Fictamina"])
    assert [c.value for c in found if c.category == "medications"] == ["fictamina"]


@pytest.mark.parametrize("text", ["!", "- - -\n***", ".;\n\f!", "mas", "porém\n!"])
def test_text_without_a_sentence_does_not_break_the_extraction(text: str) -> None:
    assert all(item.value.strip(" !.-*") for item in extract_candidates(text))


@settings(max_examples=600, deadline=None)
@given(st.text(max_size=400))
def test_offsets_always_point_into_the_original(text: str) -> None:
    assert len(fold(text)) == len(text)
    for candidate in extract_candidates(text):
        assert 0 <= candidate.start < candidate.end <= len(text)


@settings(max_examples=100, deadline=None)
@given(st.text(alphabet="abc \n", max_size=600), st.integers(20, 60))
def test_segmentation_never_drops_text(text: str, size: int) -> None:
    overlap = 5
    parts = segment(text, size=size, overlap=overlap)
    assert all(part in text for part in parts)
    position = 0
    for part in parts:
        start = text.index(part, max(0, position - overlap - 1))
        assert start <= position
        position = max(position, start + len(part))
    assert position == len(text)


def test_ai_items_need_support_in_the_source() -> None:
    text = "Nega sertralina. Usa diazepam."
    grounded, rejected = ground_external_items(
        text,
        {"medications": ["Diazepam", "sertralina", "varfarina"]},
        extract_candidates(text),
    )
    assert grounded["medications"] == ["Diazepam"]
    assert rejected == {"not_in_source": 1, "contradicts_negation": 1}


def test_leftover_line_keeps_its_place_and_a_heading_is_not_an_observation() -> None:
    text = "Conduta:\nRetorno em 30 dias\n\fUsa sertralina"
    observation = next(c for c in extract_candidates(text) if c.category == "observations")
    assert (observation.value, observation.page) == ("Retorno em 30 dias", 1)
    assert observation.excerpt == "Retorno em 30 dias"
    assert _proposal(text)["observations"] == ["Retorno em 30 dias"]


def test_long_documents_keep_facts_before_leftover_lines() -> None:
    text = "\n".join(f"linha solta {index}" for index in range(1500)) + "\nUsa sertralina"
    records = as_records(extract_candidates(text))
    assert len(records) == 1000
    assert records[0]["value"] == "sertralina"


@pytest.mark.parametrize(
    "text",
    [
        "Alergias:\n- Ibuprofeno (urticária em 2019)\nMãe com diabetes.",
        "Alergias:\n- Ibuprofeno\n- Pai com asma",
        "Allergies:\n- Ibuprofen (hives)\nMother with diabetes.",
        "Alergias:\n- Ibuprofeno\nMadre con diabetes.",
    ],
)
def test_a_relative_below_the_allergy_list_is_not_an_allergy(text: str) -> None:
    found = [item for item in extract_candidates(text) if item.category == "allergies"]
    assert [item.value.lower()[:9] for item in found] == ["ibuprofen"]
    conditions = [item for item in extract_candidates(text) if item.category == "conditions"]
    assert {item.assertion for item in conditions} == {"family"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Alergias:\n- Dipirona\n- Filha relata penicilina", ["dipirona", "penicilina"]),
        ("Alergias:\nMãe informa dipirona e penicilina", ["dipirona", "penicilina"]),
        ("Allergies:\n- Mother reports penicillin\n- Latex", ["penicillin", "latex"]),
        ("Alergias:\nMadre informa penicilina", ["penicilina"]),
    ],
)
def test_what_a_relative_tells_about_the_patient_is_not_lost(text: str, expected: list) -> None:
    """Perder uma alergia é pior do que pedir ao revisor que corte uma palavra."""

    found = [item for item in extract_candidates(text) if item.category == "allergies"]
    read = " ".join(item.value.lower() for item in found)
    assert [name for name in expected if name not in read] == []


@pytest.mark.parametrize(
    ("text", "assertion"),
    [
        ("Taking sertraline 50 mg in the morning.", "affirmed"),
        ("Takes lithium carbonate 300 mg.", "affirmed"),
        ("Not taking sertraline.", "negated"),
        ("Stopped taking sertraline in 2019.", "historical"),
    ],
)
def test_the_base_medicines_are_read_by_their_english_names(text: str, assertion: str) -> None:
    found = [item for item in extract_candidates(text) if item.category == "medications"]
    assert [item.assertion for item in found] == [assertion]
