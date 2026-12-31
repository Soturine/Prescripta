"""Regra da revisão humana de documentos: proposta, aceite e rejeição são coisas distintas."""

from __future__ import annotations

import re
from typing import Any

from app.services.normalizer import normalize_text


class ReviewSelectionError(ValueError):
    """Seleção ausente ou que não é subconjunto da proposta extraída."""


class ReviewConflictError(ValueError):
    """Extração já revisada com outra decisão, ou substituída por extração mais nova."""


ENTITY_LIST_FIELDS = (
    "medications",
    "past_medications",
    "allergies",
    "conditions",
    "observations",
    "lab_results",
    "adverse_reactions",
    "mental_health_factors",
    "reproductive_factors",
    "notes",
)


# "Tentando engravidar" ou "anticoncepcional" são fatores reprodutivos, não gestação.
_PREGNANCY_TERMS = re.compile(
    r"\b(gestante|gravida|gravidez|gestacao|lactante|lactacao|"
    r"pregnant|pregnancy|breastfeeding|lactating|embarazada|embarazo|lactancia)\b"
)


def states_pregnancy(entities: dict[str, Any]) -> bool:
    return any(
        _PREGNANCY_TERMS.search(normalize_text(str(item)))
        for item in entities.get("reproductive_factors") or []
    )


def select_accepted_entities(
    proposed: dict[str, Any], selection: dict[str, Any] | None
) -> dict[str, Any]:
    """Valida a seleção humana contra a proposta. Campos vazios são omitidos do resultado."""

    if selection is None:
        raise ReviewSelectionError(
            "Informe accepted_entities com os itens aceitos; vazio significa nenhum."
        )
    unknown = set(selection) - {*ENTITY_LIST_FIELDS, "pregnancy_or_lactation"}
    if unknown:
        raise ReviewSelectionError(f"Campos não reconhecidos: {', '.join(sorted(unknown))}.")
    accepted: dict[str, Any] = {}
    for field in ENTITY_LIST_FIELDS:
        value = selection.get(field)
        if value is None:
            continue
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ReviewSelectionError(f"{field} deve ser uma lista de textos.")
        items = list(dict.fromkeys(value))
        if set(items) - set(proposed.get(field) or []):
            raise ReviewSelectionError(f"{field} contém item que não foi proposto na extração.")
        if items:
            accepted[field] = items
    pregnancy = selection.get("pregnancy_or_lactation")
    if pregnancy is not None:
        if pregnancy is not proposed.get("pregnancy_or_lactation"):
            raise ReviewSelectionError("pregnancy_or_lactation difere do valor proposto.")
        accepted["pregnancy_or_lactation"] = pregnancy
    return accepted


def rejected_entities(proposed: dict[str, Any], accepted: dict[str, Any]) -> dict[str, Any]:
    rejected: dict[str, Any] = {}
    for field in ENTITY_LIST_FIELDS:
        items = [i for i in proposed.get(field) or [] if i not in (accepted.get(field) or [])]
        if items:
            rejected[field] = items
    if proposed.get("pregnancy_or_lactation") is not None and (
        "pregnancy_or_lactation" not in accepted
    ):
        rejected["pregnancy_or_lactation"] = proposed["pregnancy_or_lactation"]
    return rejected
