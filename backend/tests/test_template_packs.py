"""Pacote de modelos: um arquivo sem código, que entra como rascunho e uma pessoa publica."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_clinic_operations import Clinic, clinic  # noqa: F401  (fixture)

from app.database.models import AuditEventModel, UserModel

EXAMPLE = Path(__file__).parents[2] / "examples" / "packs" / "nutrition-first-visit.json"


def _form(label: str = "Queixa") -> dict[str, Any]:
    fields = [{"key": "queixa", "label": label, "type": "text"}]
    return {"sections": [{"key": "inicio", "title": "Início", "fields": fields}]}


def _pack(*titles: str, **changes: Any) -> dict[str, Any]:
    return {
        "format": "prescripta.pack/1",
        "id": "org.example.teste",
        "version": "1.0.0",
        "name": "Pacote de teste",
        "publisher": "Exemplo Fictício",
        "license": "CC0-1.0",
        "locale": "pt-BR",
        "templates": [{"title": title, "form": _form()} for title in titles],
    } | changes


@pytest.fixture
def manager(clinic: Clinic, db_session: Session) -> Clinic:  # noqa: F811
    doctor = db_session.get(UserModel, clinic.ids["doctor"])
    doctor.capabilities = [*doctor.capabilities, "record_template.manage"]
    db_session.commit()
    return clinic


def _install(clinic_: Clinic, pack: dict[str, Any], who: str = "doctor"):
    return clinic_.client.post(
        "/api/record-templates/packs", headers=clinic_.headers[who], json=pack
    )


def _titles(clinic_: Clinic) -> dict[str, dict[str, Any]]:
    answer = clinic_.client.get("/api/record-templates", headers=clinic_.headers["doctor"])
    return {item["title"]: item for item in answer.json()}


def test_a_pack_becomes_drafts_that_nobody_can_use_yet(
    manager: Clinic, db_session: Session
) -> None:
    done = _install(manager, _pack("Primeira consulta", "Retorno"))
    assert done.status_code == 201, done.text
    assert [item["title"] for item in done.json()] == ["Primeira consulta", "Retorno"]
    for template in _titles(manager).values():
        assert (template["published"], template["draft"]["number"]) == (None, 1)
    event = db_session.scalar(
        select(AuditEventModel).where(AuditEventModel.action == "record_template.pack_added")
    )
    assert event.details["pack"] == "org.example.teste"
    assert event.details["version"] == "1.0.0"


def test_it_enters_whole_or_not_at_all(manager: Clinic) -> None:
    assert _install(manager, _pack("Retorno")).status_code == 201
    again = _install(manager, _pack("Primeira consulta", "Retorno"))
    assert (again.status_code, again.json()["detail"]["code"]) == (409, "duplicate_title")
    assert list(_titles(manager)) == ["Retorno"]


@pytest.mark.parametrize(
    "changes",
    [
        # Um formato novo pode querer dizer outra coisa: melhor recusar do que entender pela metade.
        {"format": "prescripta.pack/2"},
        {"script": "https://example.org/a.js"},
        {"templates": []},
        {"templates": [{"title": "A", "form": _form(), "on_open": "alert(1)"}]},
        {"templates": [{"title": "Igual", "form": _form()}] * 2},
        {"id": "Sem Ponto"},
        {"version": "última"},
        {"locale": "fr-FR"},
    ],
)
def test_what_it_does_not_understand_is_refused(manager: Clinic, changes: dict[str, Any]) -> None:
    assert _install(manager, _pack("A") | changes).status_code == 422
    assert _titles(manager) == {}


def test_only_who_manages_templates_adds_or_takes_a_pack(clinic: Clinic) -> None:  # noqa: F811
    assert _install(clinic, _pack("A")).status_code == 403
    assert _install(clinic, _pack("A"), "reception").status_code == 403
    assert "A" not in _titles(clinic)


def test_what_leaves_can_enter_somewhere_else(manager: Clinic) -> None:
    headers = manager.headers["doctor"]
    created = _install(manager, _pack("Primeira consulta", "Rascunho")).json()
    url = f"/api/record-templates/{created[0]['id']}"
    manager.client.post(f"{url}/publish", headers=headers)
    manager.client.put(
        f"{url}/retention", headers=headers, json={"retention_years": 20, "retention_basis": "X"}
    )
    about = {key: value for key, value in _pack().items() if key not in {"templates", "format"}}
    taken = manager.client.post(
        "/api/record-templates/packs/export",
        headers=headers,
        json=about | {"template_ids": [created[0]["id"]]},
    )
    assert taken.status_code == 200, taken.text
    pack = taken.json()
    (template,) = pack["templates"]
    assert template["title"] == "Primeira consulta"
    # O prazo de guarda é decisão de cada organização, e não viaja com o modelo.
    assert "retention" not in taken.text
    assert "institution" not in taken.text

    template["title"] = "Outra casa"
    assert _install(manager, pack).status_code == 201

    draft = manager.client.post(
        "/api/record-templates/packs/export",
        headers=headers,
        json=about | {"template_ids": [created[1]["id"]]},
    )
    assert (draft.status_code, draft.json()["detail"]["code"]) == (409, "not_published")
    missing = manager.client.post(
        "/api/record-templates/packs/export",
        headers=headers,
        json=about | {"template_ids": [999_999]},
    )
    assert missing.status_code == 404


def test_the_published_example_still_enters(manager: Clinic) -> None:
    example = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    done = _install(manager, example)
    assert done.status_code == 201, done.text


def test_the_smallest_pack_of_the_guide_enters(manager: Clinic) -> None:
    guide = EXAMPLE.parents[2] / "docs" / "interoperability" / "extending.md"
    example = guide.read_text(encoding="utf-8").split("```json")[1].split("```")[0]
    assert _install(manager, json.loads(example)).status_code == 201
