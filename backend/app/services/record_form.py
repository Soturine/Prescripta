"""Confere respostas contra a definição do formulário. Sem banco e sem conclusão clínica."""

from __future__ import annotations

import math
from datetime import date
from typing import Any

from app.schemas.clinical_record_schema import Absence, FieldType, FormField, RecordForm

TEXT_LIMIT = {FieldType.TEXT: 500, FieldType.LONG_TEXT: 20_000}


class FormAnswerError(ValueError):
    def __init__(self, problems: dict[str, str]) -> None:
        super().__init__("Há campos a corrigir.")
        self.problems = problems


def _empty(value: Any) -> bool:
    return value is None or value == [] or (isinstance(value, str) and not value.strip())


def shown_fields(form: RecordForm, answers: dict[str, Any]) -> set[str]:
    """Campos que se aplicam. Campo escondido esconde os que dependem dele."""

    shown: set[str] = set()
    for field in form.fields:
        rule = field.show_if
        if rule is not None:
            answer = answers.get(rule.field)
            given = answer if isinstance(answer, list) else [answer]
            # `1 == True` em Python; o tipo separa resposta numérica de "sim".
            matches = any(
                type(item) is type(expected) and item == expected
                for item in given
                for expected in rule.is_any_of
            )
            if rule.field not in shown or not matches:
                continue
        shown.add(field.key)
    return shown


def hidden_from(form: RecordForm, profession: str) -> set[str]:
    hidden: set[str] = set()
    for field in form.fields:
        reserved = bool(field.visible_to) and profession not in field.visible_to
        # Um campo que só aparece com certa resposta contaria essa resposta.
        if reserved or (field.show_if is not None and field.show_if.field in hidden):
            hidden.add(field.key)
    return hidden


def _problem(field: FormField, value: Any) -> str | None:
    match field.type:
        case FieldType.TEXT | FieldType.LONG_TEXT:
            if not isinstance(value, str):
                return "wrong_type"
            return "too_long" if len(value) > TEXT_LIMIT[field.type] else None
        case FieldType.YES_NO:
            return None if isinstance(value, bool) else "wrong_type"
        case FieldType.NUMBER:
            if isinstance(value, bool) or not isinstance(value, int | float):
                return "wrong_type"
            try:
                finite = math.isfinite(value)
            except OverflowError:
                finite = False
            if not finite:
                return "wrong_type"
            below = field.minimum is not None and value < field.minimum
            above = field.maximum is not None and value > field.maximum
            return "out_of_range" if below or above else None
        case FieldType.DATE:
            try:
                valid = isinstance(value, str) and date.fromisoformat(value).isoformat() == value
            except ValueError:
                valid = False
            return None if valid else "wrong_type"
    options = {option.value for option in field.options}
    if field.type == FieldType.CHOICE:
        if not isinstance(value, str):
            return "wrong_type"
        return None if value in options else "unknown_option"
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        return "wrong_type"
    return None if set(value) <= options and len(set(value)) == len(value) else "unknown_option"


def check_answers(
    form: RecordForm,
    answers: dict[str, Any],
    absences: dict[str, str],
    *,
    complete: bool,
) -> None:
    fields = {field.key: field for field in form.fields}
    problems = {key: "unknown_field" for key in {*answers, *absences} - set(fields)}
    shown = shown_fields(form, answers)
    for key, field in fields.items():
        value, absence = answers.get(key), absences.get(key)
        if key not in shown:
            if not _empty(value) or absence is not None:
                problems[key] = "not_applicable"
        elif not _empty(value):
            problem = "answered_and_absent" if absence is not None else _problem(field, value)
            if problem:
                problems[key] = problem
        elif absence is not None:
            if absence not in Absence:
                problems[key] = "unknown_absence"
        elif complete and field.required:
            problems[key] = "required"
    if problems:
        raise FormAnswerError(problems)
