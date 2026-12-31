#!/usr/bin/env python3
"""Alinha as bibliotecas da demonstração com `backend/requirements-lock.txt`.

    python scripts/update_demo_lock.py           regrava frontend/demo/runtime.lock.json
    python scripts/update_demo_lock.py --check   só avisa o que ficou diferente, sem rede

`cffi`, `pycparser` e o próprio Pyodide seguem a versão do Pyodide e não são alterados aqui.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "frontend" / "demo" / "runtime.lock.json"
REQUIREMENTS = ROOT / "backend" / "requirements-lock.txt"


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def main() -> int:
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    pinned = re.findall(r"^([\w.-]+)==([^\s;]+)", REQUIREMENTS.read_text(encoding="utf-8"), re.MULTILINE)
    wanted = {canonical(name): version for name, version in pinned}
    changed = 0
    for wheel in lock["wheels"]:
        name, version, tags = wheel["url"].rsplit("/", 1)[1].split("-", 2)
        target = wanted.get(canonical(name))
        if "pyodide/" in wheel["url"] or target in (None, version):
            continue
        changed += 1
        if "--check" in sys.argv:
            print(f"::warning::Demonstração usa {name} {version}; o backend usa {target}.")
            continue
        address = f"https://pypi.org/pypi/{name}/{target}/json"
        with urllib.request.urlopen(address, timeout=30) as response:
            files = json.load(response)["urls"]
        suffix = "none-any.whl" if tags.endswith("none-any.whl") else tags
        match = next((item for item in files if item["filename"].endswith(suffix)), None)
        if match is None:
            print(f"{name} {target} não tem pacote para o navegador ({suffix}). Nada foi gravado.")
            return 1
        wheel.update(url=match["url"], sha256=match["digests"]["sha256"])
        print(f"{name}: {version} para {target}")
    if changed and "--check" not in sys.argv:
        LOCK.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Bibliotecas da demonstração: {changed} diferença(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
