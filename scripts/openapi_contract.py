#!/usr/bin/env python3
"""Contrato da API: um arquivo canônico no Git, comparado com o da última release.

Subir a versão do produto não muda o contrato, então a versão fica fora do arquivo canônico
(`VERSION_POINTERS`). A base de comparação é lida da tag publicada, com o hash conferido, em vez de
ser copiada a cada release. Toda diferença que não seja acréscimo compatível reprova, a menos que
esteja na lista revisada com o motivo.

  write            regenera docs/api/openapi.json a partir da aplicação
  check-app        falha se o arquivo versionado não for o que a aplicação gera
  compat           compara com a base declarada em docs/api/openapi-policy.json
  release <saida>  grava o contrato completo da versão em VERSION, para anexar à release
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "docs" / "api"
CONTRACT = API / "openapi.json"
POLICY = API / "openapi-policy.json"
# Os dois únicos lugares em que a versão do produto aparece no contrato.
VERSION_POINTERS = (
    ("info", "version"),
    ("components", "schemas", "ReportPreview", "properties", "prescripta_version", "default"),
)
PLACEHOLDER = "0.0.0+contract"
METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
# Texto para pessoas: mudar não altera o que o cliente envia ou recebe.
PROSE = {"title", "description", "summary", "example", "examples", "tags", "externalDocs"}


class ContractError(SystemExit):
    pass


def dump(document: dict) -> bytes:
    text = json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True)
    return f"{text}\n".encode()


def with_version(document: dict, version: str) -> dict:
    """Cópia com a versão trocada nos ponteiros conhecidos; ponteiro ausente é erro."""

    copy = json.loads(json.dumps(document))
    for pointer in VERSION_POINTERS:
        node = copy
        for key in pointer[:-1]:
            if key not in node:
                raise ContractError(f"Ponteiro de versão ausente: /{'/'.join(pointer)}")
            node = node[key]
        if pointer[-1] not in node:
            raise ContractError(f"Ponteiro de versão ausente: /{'/'.join(pointer)}")
        prefix = "v" if str(node[pointer[-1]]).startswith("v") else ""
        node[pointer[-1]] = f"{prefix}{version}"
    return copy


def _walk(old: Any, new: Any, pointer: str, found: list[str]) -> None:
    """Fecha em caso de dúvida: só o que é sabidamente compatível fica de fora."""

    if isinstance(old, dict) and isinstance(new, dict):
        kind = pointer.rsplit("/", 1)[-1]
        # Chaves destes mapas são nomes da API; `description` ali é um campo, não uma explicação.
        names = kind in {"properties", "schemas", "paths", "responses", "patternProperties"}
        prose = set() if names else PROSE
        for key in sorted(set(old) - set(new) - prose):
            found.append(f"removed:{pointer}/{key}")
        for key in sorted(set(new) - set(old) - prose):
            if names or _is_method(pointer, key):
                continue  # caminho, operação, schema, campo opcional ou resposta nova
            found.append(f"added_constraint:{pointer}/{key}")
        for key in sorted((set(old) & set(new)) - prose):
            _walk(old[key], new[key], f"{pointer}/{key}", found)
        return
    if isinstance(old, list) and isinstance(new, list):
        kind = pointer.rsplit("/", 1)[-1]
        if kind == "required":
            found.extend(f"new_required:{pointer}/{name}" for name in sorted(set(new) - set(old)))
            found.extend(f"no_longer_required:{pointer}/{name}" for name in sorted(set(old) - set(new)))
        elif kind == "enum":
            found.extend(f"enum_removed:{pointer}/{item}" for item in old if item not in new)
            found.extend(f"enum_added:{pointer}/{item}" for item in new if item not in old)
        elif kind == "parameters":
            before = {(item["in"], item["name"]): item for item in old}
            after = {(item["in"], item["name"]): item for item in new}
            for key in sorted(set(before) - set(after)):
                found.append(f"removed:{pointer}/{key[0]}:{key[1]}")
            for key in sorted(set(after) - set(before)):
                if after[key].get("required"):
                    found.append(f"new_required:{pointer}/{key[0]}:{key[1]}")
            for key in sorted(set(before) & set(after)):
                _walk(before[key], after[key], f"{pointer}/{key[0]}:{key[1]}", found)
        elif old != new:
            found.append(f"changed:{pointer}")
        return
    if old != new or type(old) is not type(new):
        found.append(f"changed:{pointer}")


def _is_method(pointer: str, key: str) -> bool:
    return pointer.startswith("/paths/") and pointer.count("/") == 2 and key in METHODS


def changes(old: dict, new: dict) -> list[str]:
    before, after = with_version(old, PLACEHOLDER), with_version(new, PLACEHOLDER)
    found: list[str] = []
    # A barra do caminho vira `~1` para o ponteiro ter sempre a mesma profundidade.
    for document in (before, after):
        document["paths"] = {key.replace("/", "~1"): value for key, value in document["paths"].items()}
        document.pop("openapi", None)
    _walk(before, after, "", found)
    return sorted(found)


def baseline(policy: dict) -> dict:
    """Contrato da release anterior, lido da tag. Sem a tag ou com outro conteúdo, falha."""

    source = f"{policy['baseline_tag']}:{policy['baseline_path']}"
    result = subprocess.run(["git", "show", source], cwd=ROOT, capture_output=True, check=False)
    if result.returncode:
        raise ContractError(
            f"Base {source} indisponível. Rode: git fetch origin tag {policy['baseline_tag']}"
        )
    digest = hashlib.sha256(result.stdout).hexdigest()
    if digest != policy["baseline_sha256"]:
        raise ContractError(f"Base {source} não confere: {digest}")
    return json.loads(result.stdout)


def compare() -> int:
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    detected = changes(baseline(policy), json.loads(CONTRACT.read_text(encoding="utf-8")))
    reviewed: dict[str, str] = policy["reviewed_changes"]
    unexpected = sorted(set(detected) - set(reviewed))
    stale = sorted(set(reviewed) - set(detected))
    unexplained = sorted(item for item, reason in reviewed.items() if not reason.strip())
    print(
        json.dumps(
            {
                "baseline": policy["baseline_tag"],
                "detected": len(detected),
                "unexpected": unexpected,
                "stale": stale,
                "without_reason": unexplained,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 1 if unexpected or stale or unexplained else 0


def app_contract() -> bytes:
    sys.path.insert(0, str(ROOT / "backend"))
    from app.main import app

    return dump(with_version(app.openapi(), PLACEHOLDER))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("write", "check-app", "compat", "release"))
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.command == "compat":
        return compare()
    if args.command == "release":
        if args.output is None:
            parser.error("release exige o arquivo de saída")
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        document = json.loads(CONTRACT.read_text(encoding="utf-8"))
        args.output.write_bytes(dump(with_version(document, version)))
        return 0
    generated = app_contract()
    if args.command == "write":
        CONTRACT.write_bytes(generated)
        return 0
    if CONTRACT.read_bytes().replace(b"\r\n", b"\n") != generated:
        raise ContractError("docs/api/openapi.json está desatualizado: openapi_contract.py write")
    print("Contrato versionado igual ao da aplicação.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
