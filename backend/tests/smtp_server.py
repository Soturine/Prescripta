"""Servidor SMTP mínimo para os testes: fala o protocolo de verdade e guarda o que recebeu."""

from __future__ import annotations

import socketserver
import threading
from email import message_from_bytes, policy
from email.message import EmailMessage


class _Conversation(socketserver.StreamRequestHandler):
    server: SmtpServer

    def _say(self, line: str) -> None:
        self.wfile.write(f"{line}\r\n".encode())

    def handle(self) -> None:
        self._say("220 teste")
        while line := self.rfile.readline():
            command = line.decode().strip()
            verb = command.split(" ")[0].split(":")[0].upper()
            if verb == "EHLO":
                self._say("250 teste")
            elif verb == "RCPT":
                address = command.partition("<")[2].partition(">")[0]
                self._say(self.server.answers.get(address, "250 ok"))
            elif verb == "DATA":
                self._say("354 pode mandar")
                body = b""
                while (part := self.rfile.readline()) != b".\r\n":
                    body += part.removeprefix(b".") if part.startswith(b"..") else part
                self.server.received.append(message_from_bytes(body, policy=policy.default))
                self._say("250 recebido")
            elif verb == "QUIT":
                self._say("221 tchau")
                return
            else:
                self._say("250 ok")


class SmtpServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Conversation)
        self.received: list[EmailMessage] = []
        # Endereço → resposta a `RCPT TO`. Sem entrada, aceita.
        self.answers: dict[str, str] = {}
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"smtp://127.0.0.1:{self.server_address[1]}"

    def close(self) -> None:
        self.shutdown()
        self.server_close()
