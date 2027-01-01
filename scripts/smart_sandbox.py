#!/usr/bin/env python3
"""Um prontuário de teste com SMART App Launch: descoberta, autorização com PKCE e leitura FHIR.

    python scripts/smart_sandbox.py --port 8090
    PRESCRIPTA_SMART_ISSUERS='{"http://127.0.0.1:8090/fhir": "prescripta-teste"}'  # no backend

Só escuta nesta máquina, só tem um paciente inventado e não confere quem entra: é para teste.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import secrets
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

CLIENT = "prescripta-teste"
Json = dict[str, Any]


def searchset(*items: Json) -> Json:
    entries = [{"resource": item} for item in items]
    return {"resourceType": "Bundle", "type": "searchset", "entry": entries}


class Sandbox:
    """Uma autorização por vez. Os testes mudam `changes`, `patient` e `resources` para falhar."""

    def __init__(self, port: int = 0) -> None:
        self.asked: dict[str, str] = {}
        self.code = self.token = ""
        self.patient = "ext-1"
        self.changes: Json = {}
        self.reads: list[str] = []
        about = {"reference": "Patient/ext-1"}
        active = {"coding": [{"code": "active"}]}
        self.resources: dict[str, Json] = {
            "Patient/ext-1": {
                "resourceType": "Patient", "id": "ext-1",
                "name": [{"text": "Eva Ficticia"}], "birthDate": "1990-05-04"},
            "AllergyIntolerance": searchset({
                "resourceType": "AllergyIntolerance", "id": "a1", "patient": about,
                "clinicalStatus": active, "code": {"text": "Penicilina"}}),
            "Condition": searchset(),
            "MedicationStatement": searchset(),
        }  # fmt: skip
        self.server = ThreadingHTTPServer(("127.0.0.1", port), _handler(self))
        self.url = f"http://127.0.0.1:{self.server.server_port}/fhir"

    def configuration(self) -> Json:
        return {
            "authorization_endpoint": f"{self.url}/authorize",
            "token_endpoint": f"{self.url}/token",
            "code_challenge_methods_supported": ["S256"],
            "capabilities": ["launch-standalone", "client-public", "context-standalone-patient"],
        } | self.changes

    def authorize(self, asked: dict[str, str]) -> str:
        """A pessoa autorizou: guarda o pedido e devolve o endereço de volta."""

        self.asked, self.code = asked, secrets.token_urlsafe(24)
        back = urlencode({"code": self.code, "state": asked["state"]})
        return f"{asked['redirect_uri']}?{back}"

    def exchange(self, form: dict[str, str]) -> Json | None:
        proof = hashlib.sha256(form.get("code_verifier", "").encode()).digest()
        challenge = base64.urlsafe_b64encode(proof).rstrip(b"=").decode()
        fair = (
            self.code
            and form.get("code") == self.code
            and form.get("client_id") == CLIENT
            and form.get("redirect_uri") == self.asked["redirect_uri"]
            and challenge == self.asked["code_challenge"]
        )
        if not fair:
            return None
        self.code, self.token = "", secrets.token_urlsafe(24)  # O código só vale uma vez.
        return {"access_token": self.token, "token_type": "Bearer", "expires_in": 300,
                "scope": self.asked["scope"], "patient": self.patient}  # fmt: skip


def _handler(sandbox: Sandbox) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args: Any) -> None:
            """Sem registro: o endereço traz o código."""

        def _send(self, status: int, body: str, kind: str = "application/json") -> None:
            data = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _json(self, body: Json | None, otherwise: int) -> None:
            self._send(200 if body else otherwise, json.dumps(body or {"error": "refused"}))

        def _back(self, target: str) -> None:
            self.send_response(302)
            self.send_header("Location", target)
            self.end_headers()

        def do_GET(self) -> None:
            address = urlsplit(self.path)
            path = address.path.removeprefix("/fhir/")
            asked = {name: values[0] for name, values in parse_qs(address.query).items()}
            if path == ".well-known/smart-configuration":
                self._json(sandbox.configuration(), 404)
            elif path == "authorize":
                fields = "".join(
                    f'<input type="hidden" name="{escape(name)}" value="{escape(value)}">'
                    for name, value in asked.items()
                )
                self._send(200, (
                    '<!doctype html><html lang="pt-BR"><title>Prontuário de teste</title>'
                    "<h1>Prontuário de teste</h1><p>Prescripta quer ler os dados de Eva Fictícia."
                    f'</p><form action="allow">{fields}<button>Autorizar</button></form></html>'
                ), "text/html")  # fmt: skip
            elif path == "allow":
                self._back(sandbox.authorize(asked))
            else:
                sandbox.reads.append(self.path)
                held = self.headers.get("Authorization") == f"Bearer {sandbox.token}"
                self._json(sandbox.resources.get(path) if sandbox.token and held else None, 401)

        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"])).decode()
            form = {name: values[0] for name, values in parse_qs(body).items()}
            self._json(sandbox.exchange(form), 400)

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8090)
    sandbox = Sandbox(parser.parse_args().port)
    print(f"Prontuário de teste em {sandbox.url} (cliente {CLIENT})")
    try:
        sandbox.server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
