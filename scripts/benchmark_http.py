#!/usr/bin/env python3
"""Consultas SQL e latência por leitura da API, com dados sintéticos em escala.

Roda contra qualquer checkout (`--source-root`), o que permite comparar versões com os mesmos dados
e na mesma máquina. Exige um banco vazio e recusa qualquer outro.

    python scripts/benchmark_http.py --database-url postgresql+psycopg://.../vazio

Depois das medidas em série, um servidor uvicorn real atende leituras e checagens de prescrição ao
mesmo tempo. O gerador de carga divide a CPU com o servidor, então a vazão é um piso, não um limite.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
PATHS = (
    "/api/patients",
    "/api/patients/1",
    "/api/patients/1/knowledge-bundle",
    "/api/medications",
    "/api/dashboard",
    "/api/audit",
    "/api/reports",
    "/api/protocols",
)


def clone(session, model, copies: int, **changes) -> None:
    from sqlalchemy import inspect, select

    template = session.scalar(select(model).order_by(model.id))
    if template is None:
        raise SystemExit(f"Sem registro-base de {model.__tablename__}.")
    columns = [item.key for item in inspect(model).mapper.column_attrs if item.key != "id"]
    values = {name: getattr(template, name) for name in columns}
    session.bulk_insert_mappings(
        model,
        [
            values | {key: make(index) for key, make in changes.items()}
            for index in range(copies)
        ],
    )


def sign_in(client, email: str, password: str):
    client.post(
        "/api/auth/login", json={"email": email, "password": password}
    ).raise_for_status()
    return client


def percentiles(elapsed: list[float]) -> dict[str, float]:
    ordered = sorted(elapsed)
    return {
        f"p{share}_ms": round(ordered[max(0, round(share / 100 * len(ordered)) - 1)], 1)
        for share in (50, 95, 99)
    }


def under_load(app, patients: int, medication_id: int, workers: int, seconds: float) -> dict:
    """Quatro leituras para cada checagem, com uma sessão por trabalhador."""

    import threading
    import time

    import httpx
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    base = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    samples: dict[str, list[float]] = {"read": [], "check": []}
    failures: dict[str, int] = {}
    lock = threading.Lock()
    stop = perf_counter() + seconds

    def work(worker: int) -> None:
        with httpx.Client(base_url=base, timeout=30) as http:
            sign_in(http, "medico@prescripta.local", "Medico@12345")
            turn = worker
            while perf_counter() < stop:
                turn += 1
                started = perf_counter()
                if turn % 5:
                    kind = "read"
                    answer = http.get(PATHS[turn % 4])
                else:
                    kind = "check"
                    answer = http.post(
                        "/api/prescriptions/check",
                        json={
                            "patient_id": turn % patients + 1,
                            "medication_id": medication_id,
                            "dose": {
                                "amount": 100,
                                "amount_unit": "mg",
                                "frequency_per_day": 2,
                                "route": "oral",
                                "duration_value": 5,
                                "duration_unit": "day",
                            },
                        },
                    )
                spent = (perf_counter() - started) * 1000
                # A leitura completa do corpo já terminou; só a contagem disputa a trava.
                with lock:
                    if answer.status_code == 200:
                        samples[kind].append(spent)
                    else:
                        key = f"{kind} {answer.status_code}"
                        failures[key] = failures.get(key, 0) + 1

    started = perf_counter()
    threads = [threading.Thread(target=work, args=(index,)) for index in range(workers)]
    for item in threads:
        item.start()
    for item in threads:
        item.join()
    spent = perf_counter() - started
    server.should_exit = True
    thread.join(timeout=10)
    return {
        "workers": workers,
        "seconds": round(spent, 1),
        "requests_per_second": round(sum(map(len, samples.values())) / spent, 1),
        "failures": failures,
        **{kind: {"count": len(items), **percentiles(items)} for kind, items in samples.items()},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--patients", type=int, default=500)
    parser.add_argument("--records", type=int, default=2000)
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--workers", type=int, default=0, help="0 pula a etapa concorrente")
    parser.add_argument("--seconds", type=float, default=10)
    args = parser.parse_args()
    os.environ["PRESCRIPTA_DATABASE_URL"] = args.database_url
    os.environ["PRESCRIPTA_AI_ENABLE_EXTERNAL_CALLS"] = "false"
    sys.path.insert(0, str(args.source_root.resolve() / "backend"))

    from fastapi.testclient import TestClient
    from sqlalchemy import event, inspect

    from app.database.models import AuditEventModel, GeneratedReportModel, PatientModel
    from app.database.seed import seed_demo_data
    from app.database.session import Base, SessionLocal, engine
    from app.main import app

    if inspect(engine).get_table_names():
        raise SystemExit("O banco precisa estar vazio.")
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        seed_demo_data(session)
    client, auditor = (
        sign_in(TestClient(app), email, password)
        for email, password in (
            ("medico@prescripta.local", "Medico@12345"),
            ("auditor@prescripta.local", "Auditor@12345"),
        )
    )
    medication = client.get("/api/medications").json()[0]
    check = client.post(
        "/api/prescriptions/check",
        json={
            "patient_id": 1,
            "medication_id": medication["id"],
            "dose": {
                "amount": 100,
                "amount_unit": "mg",
                "frequency_per_day": 2,
                "route": "oral",
                "duration_value": 5,
                "duration_unit": "day",
            },
        },
    )
    check.raise_for_status()
    audit_id = 1
    report = f"/api/reports/prescriptions/{audit_id}/pdf"
    if client.post(report).status_code == 405:  # Até a 1.1.0 a emissão era um GET.
        client.get(report).raise_for_status()
    with SessionLocal() as session:
        clone(session, PatientModel, args.patients, name=lambda index: f"Pessoa ficticia {index}")
        clone(session, AuditEventModel, args.records)
        clone(session, GeneratedReportModel, args.records // 4)
        session.commit()

    statements: list[str] = []
    event.listen(engine, "before_cursor_execute", lambda *call: statements.append(call[2]))
    results = {}
    for path in PATHS:
        reader = auditor if path == "/api/audit" else client
        reader.get(path)
        elapsed, size, queries = [], 0, 0
        for _ in range(args.rounds):
            statements.clear()
            started = perf_counter()
            answer = reader.get(path)
            elapsed.append((perf_counter() - started) * 1000)
            if answer.status_code != 200:
                raise SystemExit(f"{path} respondeu {answer.status_code}.")
            size, queries = len(answer.content), len(statements)
        results[path] = {"queries": queries, **percentiles(elapsed), "bytes": size}
    load = (
        under_load(app, 1, medication["id"], args.workers, args.seconds) if args.workers else None
    )
    print(
        json.dumps(
            {
                "schema": "prescripta-http-benchmark-v1",
                "workload": "synthetic",
                "dialect": engine.dialect.name,
                "python": platform.python_version(),
                "patients": args.patients,
                "records": args.records,
                "rounds": args.rounds,
                "results": results,
                "concurrent": load,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
