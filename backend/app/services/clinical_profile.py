from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

from app.domain.clinical_state import LIST_FIELDS, UNKNOWN_STATED, is_known, states_none
from app.services.controlled_vocabulary import normalize_patient_clinical_fields
from app.services.normalizer import dedupe_terms, normalize_text

REQUIRED_PROFILE_ITEMS = (
    "allergies",
    "current_medications",
    "adverse_reactions",
    "renal_condition",
    "hepatic_condition",
    "cardiac_condition",
    "gastrointestinal_history",
    "hypertension",
    "diabetes",
    "mental_health_factors",
    "reproductive_gynecologic_factors",
)
COMPLETE_PROFILE_SCORE = 75


def clinical_profile_score(profile: Any) -> float:
    """Percentual de itens com resposta conhecida: presente ou ausência confirmada."""

    completed = sum(is_known(profile, item) for item in REQUIRED_PROFILE_ITEMS)
    return round((completed / len(REQUIRED_PROFILE_ITEMS)) * 100, 2)


def clinical_profile_badge(score: float) -> str:
    if score >= COMPLETE_PROFILE_SCORE:
        return "Perfil clínico completo"
    if score >= 45:
        return "Revisar histórico"
    return "Perfil clínico incompleto"


class ContradictoryAbsenceError(ValueError):
    """O mesmo campo foi marcado como vazio confirmado e recebeu itens."""


def normalize_patient_payload(values: dict, current: Any | None = None) -> dict:
    """Normaliza o que foi enviado. `current` é o cadastro que uma edição parcial altera."""

    normalized = normalize_patient_clinical_fields(values)
    for field in (
        "allergies",
        "comorbidities",
        "current_medications",
        "adverse_reactions",
    ):
        if field in normalized and normalized[field] is not None:
            normalized[field] = dedupe_terms(normalized[field])

    stated_none = set()
    for field in LIST_FIELDS:
        # "Não informado" não é item: some da lista e o campo segue desconhecido.
        values_given = [
            item
            for item in normalized.get(field) or ()
            if normalize_text(item) not in UNKNOWN_STATED
        ]
        if normalized.get(field):
            normalized[field] = values_given
        if values_given and all(states_none(field, item) for item in values_given):
            normalized[field] = []
            stated_none.add(field)
    if stated_none:
        previous = normalized.get("confirmed_absent", getattr(current, "confirmed_absent", None))
        normalized["confirmed_absent"] = sorted({*(previous or ()), *stated_none})

    def effective(field: str) -> Any:
        return normalized[field] if field in normalized else getattr(current, field, None)

    # Item novo desfaz uma ausência confirmada antes; os dois juntos no mesmo envio são erro.
    before = set(getattr(current, "confirmed_absent", None) or ())
    confirmed = set(effective("confirmed_absent") or ())
    filled = {field for field in LIST_FIELDS if effective(field)}
    if (confirmed - before) & filled:
        raise ContradictoryAbsenceError(
            "Um campo com itens registrados não pode ser confirmado como vazio."
        )
    normalized["confirmed_absent"] = sorted(confirmed - filled)
    profile = SimpleNamespace(
        **{
            field: effective(field)
            for field in (*REQUIRED_PROFILE_ITEMS, "comorbidities", "confirmed_absent")
        }
    )
    normalized["clinical_profile_completeness_score"] = clinical_profile_score(profile)
    return normalized


def refresh_profile(patient: Any) -> None:
    """Depois de aceitar um fato: ele desfaz a ausência confirmada e muda a completude."""

    patient.confirmed_absent = sorted(
        field for field in patient.confirmed_absent or () if not getattr(patient, field)
    )
    patient.clinical_profile_completeness_score = clinical_profile_score(patient)


def reviewed_now() -> datetime:
    return datetime.now(UTC)
