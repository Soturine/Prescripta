#!/usr/bin/env python3
"""Um recebedor de avisos: confere a assinatura, a hora e se o aviso já chegou antes.

    PRESCRIPTA_WEBHOOK_SECRET=whsec_... python scripts/webhook_receiver.py --port 8091

Só escuta nesta máquina. Copie `verify` para o seu sistema, ou use uma biblioteca do Standard
Webhooks (https://www.standardwebhooks.com), que confere o mesmo formato.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import time
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, HTTPServer

TOLERANCE_SECONDS = 300
MAX_BYTES = 64 * 1024


def verify(secret: str, headers: Mapping[str, str], body: bytes, now: float) -> bool:
    """Use o corpo como chegou: reescrever o JSON muda os bytes e a assinatura não fecha."""

    message_id, moment = headers.get("webhook-id") or "", headers.get("webhook-timestamp") or ""
    if not (moment.isascii() and moment.isdigit()) or abs(now - int(moment)) > TOLERANCE_SECONDS:
        return False
    key = base64.b64decode(secret.removeprefix("whsec_"))
    signed = f"{message_id}.{moment}.".encode() + body
    expected = b"v1," + base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest())
    offered = (headers.get("webhook-signature") or "").encode().split(b" ")
    return any(hmac.compare_digest(expected, one) for one in offered)


class Receiver(HTTPServer):
    def __init__(self, secret: str, port: int) -> None:
        super().__init__(("127.0.0.1", port), Handler)
        self.secret = secret
        # Em um sistema de verdade, guarde os números no banco.
        self.seen: set[str] = set()


class Handler(BaseHTTPRequestHandler):
    server: Receiver

    def do_POST(self) -> None:
        size = self.headers.get("Content-Length") or ""
        if not size.isdigit() or int(size) > MAX_BYTES:
            return self._answer(413)
        body = self.rfile.read(int(size))
        if not verify(self.server.secret, self.headers, body, time.time()):
            return self._answer(401)
        message_id = self.headers["webhook-id"]
        if message_id in self.server.seen:
            print(message_id, "repetido")
        else:
            self.server.seen.add(message_id)
            notice = json.loads(body)
            # Responda rápido e busque depois, pela conexão: o aviso só diz onde olhar.
            print(message_id, notice["type"], notice["data"]["reference"])
        return self._answer(204)

    def _answer(self, code: int) -> None:
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_: object) -> None:
        """O que interessa já foi impresso."""


def serve(secret: str, port: int) -> Receiver:
    return Receiver(secret, port)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8091)
    options = parser.parse_args()
    secret = os.environ.get("PRESCRIPTA_WEBHOOK_SECRET", "")
    if not secret.startswith("whsec_"):
        parser.error("Defina PRESCRIPTA_WEBHOOK_SECRET com o segredo mostrado ao salvar o aviso.")
    print(f"Ouvindo em http://127.0.0.1:{options.port}/avisos", flush=True)
    serve(secret, options.port).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
