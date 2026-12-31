"""Avisos sobre o documento inteiro, para quem revisa. Nenhum deles aceita ou recusa nada."""

from __future__ import annotations

import re
from typing import Any

from app.database.models import PatientModel
from app.services.clinical_text_extraction import Candidate, fold

_NAMED = re.compile(
    r"^[ \t]*(?:nome(?: d[oa] paciente)?|paciente|patient(?: name)?|nombre(?: del paciente)?)"
    r"[ \t]*:[ \t]*(?P<name>\S+(?:[ \t]\S+)*)",
    re.MULTILINE,
)
_PARTICLES = {"da", "das", "de", "del", "do", "dos", "e", "la", "y"}
_CHART_FIELDS = {
    "allergies": "allergies",
    "medications": "current_medications",
    "conditions": "comorbidities",
}
MIN_COMPARED = 60


def normalized(text: str) -> str:
    return " ".join(fold(text).split())


def _name_parts(name: str) -> set[str]:
    return {part.strip(".,") for part in fold(name).split()} - _PARTICLES


def identity(text: str, patient_name: str) -> dict[str, Any]:
    """Compara o nome escrito no documento com o do prontuário."""

    folded = fold(text)
    for match in _NAMED.finditer(folded):
        start, end = match.span("name")
        stated = text[start:end]
        parts = _name_parts(stated)
        if len(parts) < 2 or any(not part.isalpha() for part in parts):
            continue
        expected = _name_parts(patient_name)
        same = parts <= expected or expected <= parts
        return {"status": "match" if same else "mismatch", "stated": stated[:160]}
    return {"status": "not_stated", "stated": None}


def conflicts(candidates: list[Candidate], patient: PatientModel) -> list[dict[str, str]]:
    affirmed = {
        (item.category, normalized(item.value))
        for item in candidates
        if item.assertion == "affirmed"
    }
    found: dict[tuple[str, str], dict[str, str]] = {}
    for item in candidates:
        if item.assertion != "negated":
            continue
        key = (item.category, normalized(item.value))
        chart = getattr(patient, _CHART_FIELDS.get(item.category, ""), None) or []
        where = (
            "document"
            if key in affirmed
            else "chart"
            if key[1] in {normalized(value) for value in chart}
            else None
        )
        if where:
            found.setdefault(
                key, {"category": item.category, "value": item.value, "with": where}
            )
    return list(found.values())
