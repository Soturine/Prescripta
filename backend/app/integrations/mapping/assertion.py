"""O que a origem afirma sobre um registro: existe, não vale mais, não há nenhum, não se sabe.

O texto do registro sozinho não basta: "Asma" com `verificationStatus=refuted` é uma doença
descartada, e "sem alergias conhecidas" não é o nome de uma alergia.
"""

from __future__ import annotations

from enum import StrEnum

from app.domain.clinical_state import ABSENT_CODES, NONE_STATED, UNKNOWN_STATED, states_none
from app.services.normalizer import normalize_text


class Assertion(StrEnum):
    CURRENT = "current"
    # Descartado, encerrado, suspenso, ainda não iniciado ou lançado por engano na origem.
    NOT_CURRENT = "not_current"
    NONE_KNOWN = "none_known"
    NOT_INFORMED = "not_informed"


_NOT_CURRENT_STATUS = frozenset(
    {
        "refuted",
        "entered-in-error",
        "inactive",
        "resolved",
        "remission",
        "completed",
        "stopped",
        "not-taken",
        "cancelled",
        "on-hold",
        "draft",
        "intended",
    }
)
_NONE_KNOWN = NONE_STATED | {
    "nao usa medicamentos",
    "nenhum medicamento",
    "sem medicamentos em uso",
    "no known allergy",
    "no known drug allergy",
    "no current medications",
    "no known medications",
}


def assertion_from_text(field: str, text: str, *, mapped_code: str | None = None) -> Assertion:
    normalized = normalize_text(text)
    if (
        mapped_code in ABSENT_CODES.values()
        or normalized in _NONE_KNOWN
        or states_none(field, text)
    ):
        return Assertion.NONE_KNOWN
    # "Nega alergia a penicilina" não confirma ausência nem é nome de alergia: uma pessoa lê.
    unclear = not normalized or normalized in UNKNOWN_STATED or normalized.startswith("nega ")
    return Assertion.NOT_INFORMED if unclear else Assertion.CURRENT


def _codes(value: object) -> set[str]:
    """R4 usa CodeableConcept, com `coding` ou só `text`; algumas origens mandam o código puro."""

    if isinstance(value, dict):
        coding = value.get("coding")
        coded = [item.get("code") for item in coding or [] if isinstance(item, dict)]
        found = [item for item in coded if item] or [value.get("text")]
    else:
        found = [value]
    return {str(item).strip().lower() for item in found if item}


def assertion_from_fhir(resource: dict, text: Assertion) -> Assertion:
    """Um estado que nega o registro vale mais que o texto, inclusive o de "sem alergias"."""

    clinical = _codes(resource.get("clinicalStatus"))
    codes = clinical | _codes(resource.get("status")) | _codes(resource.get("verificationStatus"))
    ended = not clinical and any(name.startswith("abatement") for name in resource)
    if codes & _NOT_CURRENT_STATUS or ended or resource.get("doNotPerform") is True:
        return Assertion.NOT_CURRENT
    return Assertion.NOT_INFORMED if "unknown" in codes else text
