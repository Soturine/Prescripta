#!/usr/bin/env python3
"""Um prontuário fictício que usa a API do Prescripta como um sistema de fora usaria.

Peça uma conexão em **Minha conta** com todos os acessos, espere a aprovação e rode:

    PRESCRIPTA_CONNECTION_TOKEN=pcx_... python scripts/simulate_ehr.py --base http://127.0.0.1:8000

Só usa a biblioteca padrão e dados inventados. `--save pasta` grava as respostas FHIR, por exemplo
para o validador oficial da HL7 (docs/integrations/interoperability.md).
Não aponte para dados reais.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

Json = dict[str, Any]
# (método, caminho, corpo, cabeçalhos) -> (status, resposta)
Call = Callable[[str, str, Json | None, dict[str, str]], tuple[int, Json]]
FHIR = "/api/fhir/r4"
LISTS = ("AllergyIntolerance", "Condition", "MedicationStatement")
ABOUT = {"reference": "Patient/ext-1"}
ACTIVE = {"coding": [{"code": "active"}]}


def bundle(kind: str, *resources: Json) -> Json:
    return {"resourceType": "Bundle", "type": kind, "entry": [{"resource": r} for r in resources]}


def draft_order(service: Json, medication: str) -> Json:
    """O que o prontuário manda quando alguém vai assinar uma prescrição."""

    order = {
        "resourceType": "MedicationRequest", "id": "1", "status": "draft", "intent": "order",
        "subject": ABOUT, "medicationCodeableConcept": {"text": medication},
        "dosageInstruction": [{
            "timing": {"repeat": {"frequency": 1, "period": 8, "periodUnit": "h"}},
            "route": {"text": "oral"},
            "doseAndRate": [{"doseQuantity": {"value": 500, "code": "mg"}}],
        }],
    }  # fmt: skip
    chart = {
        "patient": {"resourceType": "Patient", "id": "ext-1", "birthDate": "1980-01-01"},
        "allergies": bundle("searchset", {
            "resourceType": "AllergyIntolerance", "id": "a", "patient": ABOUT,
            "clinicalStatus": ACTIVE, "code": {"text": "Penicilina"}}),
        "conditions": bundle("searchset"),
        "medications": bundle("searchset"),
        "weight": bundle("searchset", {
            "resourceType": "Observation", "id": "w", "status": "final", "subject": ABOUT,
            "code": {"coding": [{"system": "http://loinc.org", "code": "29463-7"}]},
            "valueQuantity": {"value": 70, "code": "kg"}}),
    }  # fmt: skip
    return {
        "hook": service["hook"],
        "hookInstance": str(uuid4()),
        "context": {"userId": "Practitioner/ficticio", "patientId": "ext-1",
                    "draftOrders": bundle("collection", order)},
        "prefetch": {name: chart[name] for name in service["prefetch"]},
    }  # fmt: skip


def incoming(run: str) -> Json:
    """Um paciente do outro sistema, para a equipe revisar."""

    return bundle(
        "collection",
        {"resourceType": "Patient", "id": "ext-1", "name": [{"text": f"Eva Ficticia {run}"}],
         "birthDate": "1980-01-01"},
        {"resourceType": "AllergyIntolerance", "id": "a", "patient": ABOUT,
         "clinicalStatus": ACTIVE, "code": {"text": "Penicilina"}},
    )  # fmt: skip


def run(call: Call, medication: str, say: Callable[[str], None] = print) -> dict[str, Json]:
    """O dia de um sistema de fora. Devolve as respostas FHIR; para no primeiro desvio."""

    kept: dict[str, Json] = {}

    def ask(method: str, path: str, body: Json | None = None, expect: int = 200, **headers: str):
        status, answer = call(method, path, body, headers)
        if status != expect:
            raise SystemExit(f"{method} {path}: esperava {expect}, veio {status}: {answer}")
        return answer

    def read(path: str, name: str, expect: int = 200) -> Json:
        kept[name] = ask("GET", f"{FHIR}/{path}", expect=expect)
        return kept[name]

    (service,) = ask("GET", "/api/cds-services")["services"]
    hook = f"/api/cds-services/{service['id']}"
    cards = ask("POST", hook, draft_order(service, medication))["cards"]
    say(f"Conferência de {medication}: {len(cards)} cartões")
    for card in cards:
        say(f"  [{card['indicator']}] {card['summary']}")
    if cards:
        ask("POST", f"{hook}/feedback", {"feedback": [
            {"card": cards[0]["uuid"], "outcome": "accepted", "acceptedSuggestions": []}
        ]})  # fmt: skip

    read("metadata", "metadata")
    page = read("Patient?_count=2", "patients")
    say(f"Pacientes que quem pediu a conexão pode ver: {len(page.get('entry', []))} nesta página")
    for entry in page.get("entry", []):
        number = entry["resource"]["id"]
        read(f"Patient/{number}", f"patient-{number}")
        for kind in LISTS:
            read(f"{kind}?patient=Patient/{number}", f"{kind}-{number}")
    read("Patient/999999999", "refusal", expect=404)

    key = str(uuid4())
    sent = incoming(key[:8])
    first = ask("POST", f"{FHIR}/Bundle", sent, 202, **{"Idempotency-Key": key})
    again = ask("POST", f"{FHIR}/Bundle", sent, 202, **{"Idempotency-Key": key})
    if first != again:
        raise SystemExit("O reenvio com a mesma chave criou outro lote.")
    kept["receipt"] = first
    say(first["issue"][0]["diagnostics"])
    return kept


def over_http(base: str, token: str) -> Call:
    if urlsplit(base).scheme not in {"http", "https"}:
        raise SystemExit("--base precisa começar com http:// ou https://")

    def call(method: str, path: str, body: Json | None, headers: dict[str, str]):
        data = json.dumps(body).encode() if body is not None else None
        kind = "application/fhir+json" if path.startswith(FHIR) else "application/json"
        request = Request(  # noqa: S310  (esquema conferido acima)
            base.rstrip("/") + path, data=data, method=method,
            headers={"Authorization": f"Bearer {token}", "Content-Type": kind, **headers},
        )  # fmt: skip
        try:
            with urlopen(request, timeout=30) as answer:  # noqa: S310
                return answer.status, json.load(answer)
        except HTTPError as refused:
            return refused.code, json.load(refused)

    return call


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--medication", default="dipirona")
    parser.add_argument("--save", type=Path, help="pasta para gravar as respostas FHIR")
    options = parser.parse_args()
    token = os.environ.get("PRESCRIPTA_CONNECTION_TOKEN")
    if not token:
        parser.error("defina PRESCRIPTA_CONNECTION_TOKEN com o código da conexão")
    kept = run(over_http(options.base, token), options.medication)
    if options.save:
        options.save.mkdir(parents=True, exist_ok=True)
        for name, answer in kept.items():
            text = json.dumps(answer, ensure_ascii=False, indent=1)
            (options.save / f"{name}.json").write_text(text + "\n", encoding="utf-8")
        print(f"{len(kept)} respostas gravadas em {options.save}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
