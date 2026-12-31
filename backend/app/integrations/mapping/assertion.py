"""O que a origem afirma sobre um registro: existe, não vale mais, não há nenhum, não se sabe.

O texto do registro sozinho não basta: "Asma" com `verificationStatus=refuted` é uma doença
descartada, e "sem alergias conhecidas" não é o nome de uma alergia.
"""

from __future__ import annotations

from enum import StrEnum

from app.domain.clinical_state import ABSENT_CODES, NONE_STATED, UNKNOWN_STATED
from app.services.normalizer import normalize_text


class Assertion(StrEnum):
    CURRENT = "current"
    # Descartado, encerrado, suspenso ou lançado por engano na origem.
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


def assertion_from_text(text: str, *, mapped_code: str | None = None) -> Assertion:
    normalized = normalize_text(text)
    if mapped_code in ABSENT_CODES.values() or normalized in _NONE_KNOWN:
        return Assertion.NONE_KNOWN
    return Assertion.NOT_INFORMED if normalized in UNKNOWN_STATED else Assertion.CURRENT


def assertion_from_fhir(resource: dict, text: Assertion) -> Assertion:
    """Um estado que nega o registro vale mais que o texto, inclusive o de "sem alergias"."""

    status = resource.get("status")
    codes = {status} if isinstance(status, str) else set()
    for field in ("clinicalStatus", "verificationStatus"):
        concept = resource.get(field)
        coding = concept.get("coding") if isinstance(concept, dict) else None
        codes.update(str(item.get("code")) for item in coding or [] if isinstance(item, dict))
    return Assertion.NOT_CURRENT if codes & _NOT_CURRENT_STATUS else text
