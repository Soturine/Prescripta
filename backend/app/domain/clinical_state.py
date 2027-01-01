"""Presente, ausente confirmado, desconhecido ou em conflito.

"Não informado" nunca equivale a "não tem". Um campo vazio só significa ausência quando alguém
confirmou: `False` nos campos sim/não, o código "sem doença conhecida" nas condições por órgão e
`confirmed_absent` nas listas. Toda leitura (motor, contexto, relatório, IA e tela) usa esta
mesma classificação, para que nenhuma delas transforme uma lacuna em resposta.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from enum import StrEnum
from typing import Any, Literal, get_args

from app.services.normalizer import normalize_text


class ClinicalState(StrEnum):
    PRESENT = "present"
    CONFIRMED_ABSENT = "confirmed_absent"
    UNKNOWN = "unknown"
    # Duas fontes do próprio cadastro se contradizem. As regras tratam como presente.
    CONFLICTING = "conflicting"


# "Não há" é resposta conhecida, não um item da lista.
NONE_STATED = frozenset(
    {
        "nenhum",
        "nenhuma",
        "nega",
        "nega alergias",
        "nao ha",
        "nao possui",
        "nao tem",
        "sem alergias",
        "sem alergias conhecidas",
        "none",
        "none known",
        "no known allergies",
        "no known drug allergies",
        "nka",
        "nkda",
    }
)
UNKNOWN_STATED = frozenset(
    {
        "sem informacao",
        "sem informacoes",
        "nao informado",
        "nao informada",
        "nao sabe",
        "desconhecido",
        "desconhecida",
        "unknown",
        "not reported",
        "not informed",
    }
)
UNKNOWN_CODE = "sem_informacao"
ABSENT_CODES = {
    "renal_condition": "sem_doenca_renal_conhecida",
    "hepatic_condition": "sem_doenca_hepatica_conhecida",
    "cardiac_condition": "sem_doenca_cardiaca_conhecida",
    "gastrointestinal_history": "sem_historico_gastrointestinal_conhecido",
}
# Negação do assunto inteiro em outras palavras. "Nega alergia a penicilina" não entra: fala de um
# item só, e lê-la como "sem alergias" inventaria uma resposta.
_SUBJECTS = {
    "allergies": r"alergias?",
    "current_medications": r"(?:medicamentos?|medicac(?:ao|oes)|remedios?)",
    "comorbidities": r"(?:comorbidades?|doencas?|problemas? de saude)",
    "adverse_reactions": r"reac(?:ao|oes) adversas?",
    "renal_condition": r"(?:doencas?|problemas?) (?:renal|renais)",
    "hepatic_condition": r"(?:doencas?|problemas?) hepatic[oa]s?",
    "cardiac_condition": r"(?:doencas?|problemas?) cardiac[oa]s?",
    "gastrointestinal_history": r"(?:doencas?|problemas?) gastrointestina(?:l|is)",
}
_DENIALS = {
    field: re.compile(
        r"(?:paciente )?(?:nega|sem|nao (?:possui|tem|ha|apresenta|relata|refere|usa|toma))"
        rf" (?:qualquer |nenhuma? |historico de |uso de )?{subject}"
        r"(?: (?:medicamentosas?|conhecid[oa]s?|previ[oa]s?|em uso|continuos?))*"
    )
    for field, subject in _SUBJECTS.items()
}


def denies(field: str, text: str) -> bool:
    """O texto nega este assunto pelo nome. "Nenhum" sozinho não diz qual."""

    denial = _DENIALS.get(field)
    return bool(denial and denial.fullmatch(normalize_text(text)))


def states_none(field: str, text: str) -> bool:
    return normalize_text(text) in NONE_STATED or denies(field, text)


ClinicalListField = Literal[
    "allergies",
    "current_medications",
    "comorbidities",
    "adverse_reactions",
    "mental_health_factors",
    "reproductive_gynecologic_factors",
]
LIST_FIELDS: tuple[str, ...] = get_args(ClinicalListField)

# Uma comorbidade digitada em texto livre também informa o campo sim/não correspondente.
_FLAG_EVIDENCE: dict[str, tuple[tuple[str, frozenset[str]], ...]] = {
    "hypertension": (
        ("comorbidities", frozenset({"hipertensao", "hipertensao arterial"})),
        ("cardiac_condition", frozenset({"hipertensao"})),
    ),
    "diabetes": (
        (
            "comorbidities",
            frozenset({"diabetes", "diabetes tipo 1", "diabetes tipo 2", "diabetes mellitus"}),
        ),
    ),
    "pregnancy_or_lactation": (
        ("reproductive_gynecologic_factors", frozenset({"gestante", "lactante"})),
    ),
}
# O mesmo vale para os órgãos: negar a doença renal de quem tem "insuficiência renal" entre as
# comorbidades é registro em conflito, não ausência confirmada. Os termos já estão normalizados.
# Hipertensão fica de fora: tem campo próprio.
_KIDNEY_STAGES = {
    f"{name} estagio {stage}" for name in ("drc", "doenca renal cronica") for stage in range(1, 6)
}
_ORGAN_EVIDENCE: dict[str, frozenset[str]] = {
    "renal_condition": frozenset({"renal", "calculo renal recorrente", *_KIDNEY_STAGES}),
    "hepatic_condition": frozenset({"hepatico"}),
    "cardiac_condition": frozenset({"cardiaco", "arritmia"}),
    "gastrointestinal_history": frozenset({"gastrointestinal"}),
}
FLAG_FIELDS: tuple[str, ...] = tuple(_FLAG_EVIDENCE)
STATE_FIELDS: tuple[str, ...] = (*LIST_FIELDS, *ABSENT_CODES, *FLAG_FIELDS)

# Rótulos já usados em `missing_data`; mudar um deles muda o contrato.
MISSING_LABELS = {
    "height_cm": "altura",
    "allergies": "alergias",
    "current_medications": "medicamentos atuais",
    "renal_condition": "condição renal",
    "hepatic_condition": "condição hepática",
    "cardiac_condition": "condição cardíaca",
    "gastrointestinal_history": "histórico gastrointestinal",
    "hypertension": "status de hipertensão",
    "diabetes": "status de diabetes",
    "pregnancy_or_lactation": "gestação ou lactação",
}
REQUIRED_CONTEXT = (
    "allergies",
    "current_medications",
    "renal_condition",
    "hepatic_condition",
    "hypertension",
    "diabetes",
)


def _terms(value: Any) -> set[str]:
    values = value if isinstance(value, (list, tuple, set)) else [value]
    return {normalize_text(str(item)) for item in values if item}


def present_condition(field: str, value: str | None) -> str | None:
    """Só o valor que descreve um achado. Ausência confirmada e desconhecido viram `None`."""

    if not value or value in {UNKNOWN_CODE, ABSENT_CODES[field]}:
        return None
    return value


def state_of(source: Any, field: str) -> ClinicalState:
    """`source` pode ser o registro do banco ou a entidade de domínio."""

    value = getattr(source, field, None)
    confirmed = set(getattr(source, "confirmed_absent", None) or ())
    if field in _FLAG_EVIDENCE:
        described = any(
            _terms(getattr(source, origin, None)) & terms
            for origin, terms in _FLAG_EVIDENCE[field]
        )
        if value is None:
            return ClinicalState.PRESENT if described else ClinicalState.UNKNOWN
        if value:
            return ClinicalState.PRESENT
        return ClinicalState.CONFLICTING if described else ClinicalState.CONFIRMED_ABSENT
    if field in ABSENT_CODES:
        if value == ABSENT_CODES[field] or (not value and field in confirmed):
            described = _terms(getattr(source, "comorbidities", None)) & _ORGAN_EVIDENCE[field]
            return ClinicalState.CONFLICTING if described else ClinicalState.CONFIRMED_ABSENT
        return (
            ClinicalState.PRESENT if present_condition(field, value) else ClinicalState.UNKNOWN
        )
    stated = _terms(value) - UNKNOWN_STATED - {""}
    if stated and all(states_none(field, item) for item in stated):
        return ClinicalState.CONFIRMED_ABSENT
    if stated:
        return ClinicalState.CONFLICTING if field in confirmed else ClinicalState.PRESENT
    return ClinicalState.CONFIRMED_ABSENT if field in confirmed else ClinicalState.UNKNOWN


def clinical_states(source: Any) -> dict[str, str]:
    return {field: state_of(source, field).value for field in STATE_FIELDS}


def snapshot_states(patient: dict) -> dict[str, str]:
    """Estados gravados na decisão. Sem eles não se lê o snapshot: falta não vira "não tem"."""

    return dict(patient["clinical_states"])


def is_known(source: Any, field: str) -> bool:
    return state_of(source, field) in {ClinicalState.PRESENT, ClinicalState.CONFIRMED_ABSENT}


def missing_labels(source: Any, fields: Iterable[str]) -> list[str]:
    """Lacunas e conflitos, com o rótulo exibido em `missing_data`."""

    labels = []
    for field in fields:
        state = state_of(source, field)
        if state is ClinicalState.UNKNOWN:
            labels.append(MISSING_LABELS[field])
        elif state is ClinicalState.CONFLICTING:
            labels.append(f"{MISSING_LABELS[field]} (registros em conflito)")
    return labels
