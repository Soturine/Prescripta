"""Código que aparece na tela precisa de nome: sem ele, a pessoa lê o valor interno em inglês."""

import json
from pathlib import Path
from typing import get_args

import pytest

from app.schemas.evidence_schema import EvidenceSourceCreate
from app.schemas.pharmacy_schema import INTERVENTION_TYPES
from app.schemas.research_schema import ResearchStudyCreate
from app.schemas.terminology_schema import TerminologyMappingCreate
from app.services.agentic_research_service import TEMPLATES

LOCALES = Path(__file__).parents[2] / "frontend/src/i18n/locales"


def _values(schema, field: str) -> tuple[str, ...]:
    return get_args(schema.model_fields[field].annotation)


@pytest.mark.parametrize("locale", ["pt-BR", "en-US", "es-ES"])
@pytest.mark.parametrize(
    ("group", "codes"),
    [
        ("researchCodes", _values(ResearchStudyCreate, "design")),
        ("researchCodes", _values(TerminologyMappingCreate, "mapping_method")),
        ("researchCodes", [tool for one in TEMPLATES.values() for tool in one["tools"]]),
        ("evidenceCodes", _values(EvidenceSourceCreate, "source_type")),
        ("interventionType", get_args(INTERVENTION_TYPES)),
    ],
)
def test_every_value_the_api_accepts_has_a_name(locale: str, group: str, codes) -> None:
    catalog = json.loads((LOCALES / f"{locale}.json").read_text("utf-8"))
    assert codes
    assert set(codes) - set(catalog.get(group, {})) == set()
