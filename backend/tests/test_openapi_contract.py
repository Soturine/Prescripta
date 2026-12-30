"""Controles negativos do contrato: uma quebra real reprova; subir a versão não aparece."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import openapi_contract as contract  # noqa: E402


@pytest.fixture(scope="module")
def current() -> dict:
    return json.loads(contract.CONTRACT.read_text(encoding="utf-8"))


def _operation(document: dict) -> dict:
    return document["paths"]["/api/patients"]["post"]


def _schema(document: dict, name: str = "PatientCreate") -> dict:
    return document["components"]["schemas"][name]


def _rename_enum(document: dict) -> None:
    schema = next(
        item for item in document["components"]["schemas"].values() if len(item.get("enum", [])) > 1
    )
    schema["enum"] = schema["enum"][1:]


BREAKS = {
    "rota removida": lambda d: d["paths"].pop("/api/patients"),
    "operação removida": lambda d: d["paths"]["/api/patients"].pop("post"),
    "resposta removida": lambda d: _operation(d)["responses"].pop("201"),
    "autenticação removida": lambda d: _operation(d).pop("security"),
    "campo removido": lambda d: _schema(d)["properties"].pop("weight_kg"),
    "campo passa a ser obrigatório": lambda d: _schema(d)["required"].append("phone"),
    "tipo trocado": lambda d: _schema(d)["properties"]["weight_kg"].update(type="string"),
    "limite apertado": lambda d: _schema(d)["properties"]["weight_kg"].update(maximum=100),
    "valor de enum removido": _rename_enum,
    "padrão trocado": lambda d: d["components"]["schemas"]["PatientIdentifierCreate"][
        "properties"
    ]["is_primary"].update(default=True),
    "parâmetro obrigatório novo": lambda d: d["paths"]["/api/patients"]["get"][
        "parameters"
    ].append({"in": "query", "name": "novo", "required": True, "schema": {"type": "string"}}),
    "campo chamado description removido": lambda d: d["components"]["schemas"]["AlertRead"][
        "properties"
    ].pop("description"),
}


@pytest.mark.parametrize("name", BREAKS)
def test_every_real_break_is_reported(current: dict, name: str) -> None:
    altered = copy.deepcopy(current)
    BREAKS[name](altered)
    assert altered != current
    assert contract.changes(current, altered)


def test_additions_and_prose_are_compatible(current: dict) -> None:
    altered = copy.deepcopy(current)
    altered["paths"]["/api/novo"] = {"get": {"responses": {"200": {"description": "ok"}}}}
    altered["paths"]["/api/patients"]["options"] = {"responses": {}}
    altered["components"]["schemas"]["Novo"] = {"type": "object"}
    _schema(altered)["properties"]["novo"] = {"type": "string"}
    _operation(altered)["summary"] = "Outro texto"
    assert contract.changes(current, altered) == []


def test_a_new_product_version_does_not_change_the_contract(current: dict) -> None:
    bumped = contract.with_version(current, "9.9.9")
    assert bumped != current
    assert contract.changes(current, bumped) == []
    # Só os dois ponteiros conhecidos mudam; nenhum outro valor é normalizado.
    assert contract.with_version(bumped, contract.PLACEHOLDER) == current
    assert contract.dump(bumped).count(b"9.9.9") == len(contract.VERSION_POINTERS)


def test_a_missing_version_pointer_is_an_error(current: dict) -> None:
    altered = copy.deepcopy(current)
    altered["components"]["schemas"].pop("ReportPreview")
    with pytest.raises(SystemExit):
        contract.with_version(altered, "1.0.0")


def test_release_file_is_the_application_contract_byte_for_byte(tmp_path: Path) -> None:
    from app.main import app

    output = tmp_path / "openapi-release.json"
    argv, sys.argv = sys.argv, ["openapi_contract.py", "release", str(output)]
    try:
        assert contract.main() == 0
    finally:
        sys.argv = argv
    assert output.read_bytes() == contract.dump(app.openapi())


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({}, 0),
        ({"reviewed_changes": {"changed:/nada": "motivo"}}, 1),
        ({"reviewed_changes": None}, 1),
    ],
)
def test_reviewed_list_must_match_exactly(monkeypatch, tmp_path, current, change, expected) -> None:
    altered = copy.deepcopy(current)
    BREAKS["tipo trocado"](altered)
    found = contract.changes(current, altered)
    policy = {"baseline_tag": "v0", "reviewed_changes": dict.fromkeys(found, "motivo")}
    if change:
        reviewed = change["reviewed_changes"]
        policy["reviewed_changes"] = reviewed or dict.fromkeys(found, " ")
    files = {"POLICY": policy, "CONTRACT": altered}
    for name, content in files.items():
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(content), encoding="utf-8")
        monkeypatch.setattr(contract, name, path)
    monkeypatch.setattr(contract, "baseline", lambda _policy: current)
    assert contract.compare() == expected


def test_a_baseline_with_other_content_is_refused(monkeypatch) -> None:
    class Result:
        returncode = 0
        stdout = b"{}"

    monkeypatch.setattr(contract.subprocess, "run", lambda *a, **k: Result())
    with pytest.raises(SystemExit):
        contract.baseline(
            {"baseline_tag": "v0", "baseline_path": "x", "baseline_sha256": "0" * 64}
        )
