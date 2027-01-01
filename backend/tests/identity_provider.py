"""Provedor de identidade fictício, em HTTP de verdade nesta máquina e com assinatura de verdade.

Só para teste: aceita qualquer pessoa que o teste disser e não guarda nada.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

CLIENT, SECRET = "prescripta-teste", "segredo-do-cliente-de-teste"


class Provider:
    def __init__(self) -> None:
        provider = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                provider.asked.append(self.path)
                pages = {
                    "/.well-known/openid-configuration": provider.discovery(),
                    "/keys": {"keys": [provider.public_key()]},
                }
                self._answer(pages.get(self.path))

            def do_POST(self) -> None:  # noqa: N802
                provider.asked.append(self.path)
                size = int(self.headers.get("Content-Length") or 0)
                form = {k: v[0] for k, v in parse_qs(self.rfile.read(size).decode()).items()}
                self._answer(provider.exchange(form, self.headers.get("Authorization") or ""))

            def _answer(self, body: dict | None) -> None:
                content = json.dumps(body or {"error": "invalid_grant"}).encode()
                self.send_response(200 if body else 400)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *_args: Any) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.asked: list[str] = []
        self.codes: dict[str, dict[str, str]] = {}
        # O que o teste muda para o provedor responder errado.
        self.changes: dict[str, Any] = {}
        self.claims: dict[str, Any] = {}
        self.sign = self._sign
        self.new_key()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def new_key(self) -> None:
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = secrets.token_hex(4)

    def public_key(self) -> dict[str, Any]:
        data = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        return data | {"kid": self.kid, "use": "sig", "alg": "RS256"}

    def discovery(self) -> dict[str, Any]:
        return {
            "issuer": self.url,
            "authorization_endpoint": f"{self.url}/authorize",
            "token_endpoint": f"{self.url}/token",
            "jwks_uri": f"{self.url}/keys",
            "code_challenge_methods_supported": ["S256"],
        } | self.changes

    def sign_in(self, address: str, subject: str) -> tuple[str, str]:
        """A pessoa entra no provedor e volta com `state` e código."""

        query = {k: v[0] for k, v in parse_qs(urlsplit(address).query).items()}
        assert (query["client_id"], query["response_type"]) == (CLIENT, "code")
        code = secrets.token_urlsafe(16)
        self.codes[code] = query | {"subject": subject}
        return query["state"], code

    def exchange(self, form: dict[str, str], authorization: str) -> dict[str, Any] | None:
        asked = self.codes.pop(form.get("code", ""), None)
        expected = base64.b64encode(f"{CLIENT}:{SECRET}".encode()).decode()
        if asked is None or authorization != f"Basic {expected}":
            return None
        digest = hashlib.sha256(form.get("code_verifier", "").encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        if challenge != asked["code_challenge"] or form["redirect_uri"] != asked["redirect_uri"]:
            return None
        now = int(time.time())
        claims = {
            "iss": self.url, "aud": CLIENT, "sub": asked["subject"], "iat": now, "exp": now + 300,
            "nonce": asked["nonce"], "email": "admin@b.local", "email_verified": True,
        } | self.claims  # fmt: skip
        kept = {name: value for name, value in claims.items() if value is not None}
        return {
            "token_type": "Bearer",
            "access_token": "acesso-nao-usado",
            "id_token": self.sign(kept),
        }

    def _sign(self, claims: dict[str, Any]) -> str:
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": self.kid})
