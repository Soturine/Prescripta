"""Roda a suíte inteira do backend em partes simultâneas, cada uma com o próprio banco.

    python scripts/test_in_parts.py                     # SQLite em memória
    python scripts/test_in_parts.py --postgres postgresql+psycopg://dono:senha@localhost:5432
    python scripts/test_in_parts.py --parts 4 tests/test_finance.py tests/test_portal.py

Nenhum teste fica de fora: a soma das partes é conferida contra a coleta completa. Com `--postgres`,
os bancos `prescripta_part_PROCESSO_N` são criados, usados e apagados. O número do processo no nome deixa
duas execuções simultâneas no mesmo servidor. Use um servidor descartável.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
TIMES = Path(tempfile.gettempdir()) / "prescripta-test-times.json"


def collect(paths: list[str], env: dict[str, str]) -> dict[str, int]:
    """Arquivo → número de testes."""

    out = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *paths],
        cwd=BACKEND, env=env, capture_output=True, text=True, encoding="utf-8",
    )
    counts: dict[str, int] = {}
    for line in out.stdout.splitlines():
        if "::" in line:
            name = line.split("::", 1)[0]
            counts[name] = counts.get(name, 0) + 1
    if out.returncode or not counts:
        raise SystemExit(out.stdout[-4000:] + out.stderr[-4000:])
    return counts


def divide(counts: dict[str, int], parts: int) -> list[list[str]]:
    """Os arquivos mais demorados primeiro, sempre na parte mais leve."""

    known = json.loads(TIMES.read_text("utf-8")) if TIMES.exists() else {}
    weight = {name: known.get(name, total * 0.5) for name, total in counts.items()}
    groups: list[list[str]] = [[] for _ in range(parts)]
    load = [0.0] * parts
    for name in sorted(weight, key=weight.__getitem__, reverse=True):
        lightest = load.index(min(load))
        groups[lightest].append(name)
        load[lightest] += weight[name]
    return [group for group in groups if group]


def databases(server: str, names: list[str], create: bool) -> None:
    import sqlalchemy as sa

    engine = sa.create_engine(f"{server.rstrip('/')}/postgres", isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        for name in names:
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
            if create:
                connection.exec_driver_sql(f"CREATE DATABASE {name}")
    engine.dispose()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--parts", type=int, default=max(1, min(6, (os.cpu_count() or 2) // 2)))
    parser.add_argument("--postgres", metavar="SERVIDOR", help="Endereço sem o nome do banco.")
    parser.add_argument("paths", nargs="*")
    options = parser.parse_args()

    base = {**os.environ, "PRESCRIPTA_ENV": "test", "PRESCRIPTA_AUTO_SEED": "false"}
    base.setdefault("PYTHONIOENCODING", "utf-8")
    counts = collect(options.paths, base)
    groups = divide(counts, options.parts)
    prefix = f"prescripta_part_{os.getpid()}"
    names = [f"{prefix}_{i}{kind}" for i in range(len(groups)) for kind in ("", "_main")]
    if options.postgres:
        databases(options.postgres, names, create=True)
        # Alguns testes leem o banco da aplicação, que só existe depois das migrações.
        for name in names[1::2]:
            subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                cwd=BACKEND,
                env=base | {"PRESCRIPTA_DATABASE_URL": f"{options.postgres.rstrip('/')}/{name}"},
                check=True,
                capture_output=True,
            )
    started = time.monotonic()
    folder = Path(tempfile.mkdtemp(prefix="prescripta-parts-"))
    running = []
    for index, group in enumerate(groups):
        env = dict(base)
        if options.postgres:
            server = options.postgres.rstrip("/")
            env["PRESCRIPTA_TEST_DATABASE_URL"] = f"{server}/{prefix}_{index}"
            env["PRESCRIPTA_DATABASE_URL"] = f"{server}/{prefix}_{index}_main"
        log = (folder / f"{index}.log").open("w", encoding="utf-8")
        command = [
            sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider",
            f"--basetemp={folder / f'tmp-{index}'}", f"--junitxml={folder / f'{index}.xml'}", *group,
        ]
        running.append(
            subprocess.Popen(command, cwd=BACKEND, env=env, stdout=log, stderr=subprocess.STDOUT)
        )
    failed = [index for index, process in enumerate(running) if process.wait() != 0]

    times: dict[str, float] = {}
    total = skipped = 0
    broken: list[str] = []
    for index in range(len(groups)):
        report = folder / f"{index}.xml"
        if not report.exists():
            continue
        for case in ET.parse(report).iter("testcase"):
            total += 1
            skipped += case.find("skipped") is not None
            if case.find("failure") is not None or case.find("error") is not None:
                broken.append(f"{case.get('classname')}::{case.get('name')}")
            module = re.match(r"(tests\.test_\w+)", case.get("classname", ""))
            if module:
                name = module.group(1).replace(".", "/") + ".py"
                times[name] = times.get(name, 0) + float(case.get("time", 0))
    if options.postgres:
        databases(options.postgres, names, create=False)
    for index in failed:
        print(f"--- parte {index}\n" + (folder / f"{index}.log").read_text("utf-8")[-12000:])
    if not failed and times:
        known = json.loads(TIMES.read_text("utf-8")) if TIMES.exists() else {}
        TIMES.write_text(json.dumps(known | times), "utf-8")
    for index in range(len(groups)):
        for line in (folder / f"{index}.log").read_text("utf-8").splitlines():
            if line.startswith("SKIPPED"):
                print(line)
    expected = sum(counts.values())
    for name in broken:
        print(f"FALHOU {name}")
    print(
        f"{total} de {expected} testes, {skipped} pulados, {len(groups)} partes, "
        f"{time.monotonic() - started:.0f} s. Registros em {folder}"
    )
    return 1 if failed or total != expected else 0


if __name__ == "__main__":
    raise SystemExit(main())
