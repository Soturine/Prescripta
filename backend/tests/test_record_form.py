"""Formulário de prontuário: o que uma definição aceita e o que uma resposta precisa cumprir."""

from __future__ import annotations

from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.schemas.clinical_record_schema import RecordForm
from app.services.record_form import FormAnswerError, check_answers, hidden_from, shown_fields

FORM = {
    "sections": [
        {
            "key": "queixa",
            "title": "Queixa",
            "fields": [
                {"key": "motivo", "label": "Motivo", "type": "long_text", "required": True},
                {"key": "dor", "label": "Sente dor?", "type": "yes_no", "required": True},
                {
                    "key": "intensidade",
                    "label": "Intensidade",
                    "type": "number",
                    "minimum": 0,
                    "maximum": 10,
                    "required": True,
                    "show_if": {"field": "dor", "is_any_of": [True]},
                },
                {
                    "key": "regiao",
                    "label": "Região",
                    "type": "choice",
                    "options": [
                        {"value": "ombro", "label": "Ombro"},
                        {"value": "joelho", "label": "Joelho"},
                    ],
                    "show_if": {"field": "dor", "is_any_of": [True]},
                },
                {
                    "key": "lado",
                    "label": "Lado",
                    "type": "multi_choice",
                    "options": [
                        {"value": "direito", "label": "Direito"},
                        {"value": "esquerdo", "label": "Esquerdo"},
                    ],
                    "show_if": {"field": "regiao", "is_any_of": ["ombro", "joelho"]},
                },
                {"key": "retorno", "label": "Retorno", "type": "date"},
                {
                    "key": "observacao",
                    "label": "Observação da equipe",
                    "type": "text",
                    "visible_to": ["physiotherapy"],
                },
            ],
        }
    ]
}


def form(**changes) -> RecordForm:
    definition = deepcopy(FORM)
    for key, values in changes.items():
        field = next(f for f in definition["sections"][0]["fields"] if f["key"] == key)
        field.update(values)
    return RecordForm.model_validate(definition)


def problems(answers: dict, absences: dict | None = None, *, complete: bool = True) -> dict:
    try:
        check_answers(form(), answers, absences or {}, complete=complete)
    except FormAnswerError as exc:
        return exc.problems
    return {}


GOOD = {"motivo": "Dor ao subir escada", "dor": True, "intensidade": 4, "regiao": "joelho"}


def test_a_complete_answer_is_accepted() -> None:
    assert problems(GOOD | {"lado": ["direito"], "retorno": "2027-01-20"}) == {}


@pytest.mark.parametrize(
    "change",
    [
        {"intensidade": 0},
        {"intensidade": 10},
        {"motivo": "x" * 20_000},
        {"observacao": "x" * 500},
        {"lado": ["esquerdo", "direito"]},
    ],
)
def test_the_limit_itself_is_accepted(change: dict) -> None:
    assert problems(GOOD | change) == {}


def test_a_draft_may_be_incomplete_but_never_malformed() -> None:
    assert problems({"motivo": "Início"}, complete=False) == {}
    assert problems({"intensidade": 4}, complete=False) == {"intensidade": "not_applicable"}


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"motivo": "  "}, {"motivo": "required"}),
        ({"dor": None}, {"dor": "required", "intensidade": "not_applicable"}),
        ({"intensidade": 11}, {"intensidade": "out_of_range"}),
        ({"intensidade": -1}, {"intensidade": "out_of_range"}),
        ({"intensidade": True}, {"intensidade": "wrong_type"}),
        ({"intensidade": float("nan")}, {"intensidade": "wrong_type"}),
        ({"intensidade": 10**400}, {"intensidade": "wrong_type"}),
        ({"motivo": "x" * 20_001}, {"motivo": "too_long"}),
        ({"observacao": "x" * 501}, {"observacao": "too_long"}),
        ({"dor": "sim"}, {"dor": "wrong_type"}),
        ({"regiao": "cotovelo"}, {"regiao": "unknown_option"}),
        ({"lado": ["direito", "direito"]}, {"lado": "unknown_option"}),
        ({"lado": "direito"}, {"lado": "wrong_type"}),
        ({"retorno": "20/01/2027"}, {"retorno": "wrong_type"}),
        ({"retorno": "20270120"}, {"retorno": "wrong_type"}),
        ({"retorno": "2027-02-30"}, {"retorno": "wrong_type"}),
        ({"inventado": "x"}, {"inventado": "unknown_field"}),
    ],
)
def test_each_wrong_answer_names_its_field(change: dict, expected: dict) -> None:
    found = problems(GOOD | change)
    assert {key: found.get(key) for key in expected} == expected


def test_not_informed_is_a_reason_and_never_becomes_a_no() -> None:
    answered = {key: value for key, value in GOOD.items() if key == "motivo"}
    assert problems(answered) == {"dor": "required"}
    assert problems(answered, {"dor": "declined"}) == {}
    assert problems(answered, {"dor": "nao_quis"}) == {"dor": "unknown_absence"}
    # Resposta e ausência ao mesmo tempo é contradição, não preferência por uma das duas.
    assert problems(GOOD, {"dor": "declined"}) == {"dor": "answered_and_absent"}


def test_a_hidden_field_hides_the_ones_that_depend_on_it() -> None:
    everything = GOOD | {"lado": ["direito"]}
    assert {"intensidade", "regiao", "lado"} <= shown_fields(form(), everything)
    without_pain = shown_fields(form(), everything | {"dor": False})
    assert without_pain == {"motivo", "dor", "retorno", "observacao"}


def test_a_field_reserved_to_a_profession_is_hidden_from_the_others() -> None:
    assert hidden_from(form(), "medicine") == {"observacao"}
    assert hidden_from(form(), "physiotherapy") == set()


def test_a_condition_on_a_reserved_field_does_not_reveal_it() -> None:
    """Mostrar o campo dependente contaria a resposta do campo reservado."""

    guarded = form(dor={"visible_to": ["physiotherapy"]})
    assert {"dor", "intensidade", "regiao", "lado"} <= hidden_from(guarded, "medicine")


@pytest.mark.parametrize(
    "changes",
    [
        {"regiao": {"options": []}},
        {"regiao": {"options": [{"value": "a", "label": "A"}, {"value": "a", "label": "B"}]}},
        {"motivo": {"options": [{"value": "a", "label": "A"}]}},
        {"motivo": {"minimum": 1}},
        {"intensidade": {"minimum": 10, "maximum": 0}},
        {"motivo": {"key": "dor"}},
        {"motivo": {"key": "Motivo da Queixa"}},
        {"motivo": {"type": "script"}},
        {"motivo": {"visible_to": ["bruxaria"]}},
        # Condição só pode olhar para trás e para um valor que o campo aceita.
        {"motivo": {"show_if": {"field": "dor", "is_any_of": [True]}}},
        {"dor": {"show_if": {"field": "dor", "is_any_of": [True]}}},
        {"intensidade": {"show_if": {"field": "sumido", "is_any_of": [True]}}},
        {"intensidade": {"show_if": {"field": "dor", "is_any_of": ["talvez"]}}},
        {"intensidade": {"show_if": {"field": "motivo", "is_any_of": ["x"]}}},
        {"intensidade": {"show_if": {"field": "dor", "is_any_of": []}}},
    ],
)
def test_a_broken_definition_is_refused(changes: dict) -> None:
    with pytest.raises(ValidationError):
        form(**changes)
