"""Porta de saída das mensagens: e-mail por SMTP e, no ambiente local, um simulador.

Outro canal entra aqui, por API oficial do fornecedor e contrato da clínica. Ele recebe a mesma
chave em toda tentativa e deve entregar uma vez só para cada chave.
"""

from __future__ import annotations

import hashlib
import re
import smtplib
import ssl
from collections import deque
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formatdate
from typing import Protocol
from urllib.parse import unquote, urlsplit

from app.core.config import is_local_environment, settings
from app.domain.messaging import Channel, ChannelState

TIMEOUT_SECONDS = 15


class TemporaryFailure(Exception):
    """Fora do ar ou ocupado. Vale tentar de novo."""


class InvalidAddress(Exception):
    """O endereço não existe. Insistir não resolve."""


@dataclass(frozen=True)
class Outgoing:
    channel: Channel
    address: str
    text: str
    key: str
    subject: str = ""


class ChannelAdapter(Protocol):
    def send(self, message: Outgoing) -> str:
        """Devolve a referência do fornecedor, a mesma para a mesma chave."""


@dataclass
class SimulatedChannel:
    """Endereços com marca simulam falha: `+fora-do-ar@` ou final 0001; `+inexistente@` ou 0002."""

    # Só na memória deste processo, para teste. Nenhuma rota mostra o texto de uma senha nova.
    recent: deque[Outgoing] = field(default_factory=lambda: deque(maxlen=50))

    def send(self, message: Outgoing) -> str:
        if "+fora-do-ar@" in message.address or message.address.endswith("0001"):
            raise TemporaryFailure
        if "+inexistente@" in message.address or message.address.endswith("0002"):
            raise InvalidAddress
        if all(item.key != message.key for item in self.recent):
            self.recent.append(message)
        return f"sim-{hashlib.sha256(message.key.encode()).hexdigest()[:32]}"


simulator = SimulatedChannel()


def _no_such_address(code: int, text: bytes) -> bool:
    """Só o que fala do destinatário. "Relay denied" também é 5xx, mas o erro é de quem envia."""

    detail = re.match(rb"5\.\d+\.\d+\b", text.strip())
    if detail:
        return detail.group() in {b"5.1.1", b"5.1.2", b"5.1.3", b"5.1.6", b"5.1.10", b"5.2.1"}
    return code in {550, 551, 553}


@dataclass(frozen=True)
class SmtpChannel:
    """Entrega a um servidor de e-mail. Aceito por ele não quer dizer lido, nem entregue.

    O SMTP não evita repetição. Se o processo cair entre o envio e a gravação, a próxima tentativa
    repete a mensagem com o mesmo `Message-ID`, e o programa de e-mail costuma juntar as duas.
    """

    url: str
    sender: str
    local: bool

    def send(self, message: Outgoing) -> str:
        reference = hashlib.sha256(message.key.encode()).hexdigest()[:40]
        identity = f"<{reference}@{self.sender.rpartition('@')[2]}>"
        mail = EmailMessage()
        mail["Message-ID"] = identity
        mail["Date"] = formatdate()
        mail["From"] = self.sender
        mail["To"] = message.address
        mail["Subject"] = message.subject
        # Evita resposta automática de férias e afins.
        mail["Auto-Submitted"] = "auto-generated"
        mail.set_content(message.text)
        try:
            with self._connect() as server:
                server.send_message(mail)
        except smtplib.SMTPRecipientsRefused as exc:
            answer = next(iter(exc.recipients.values()))
            raise (InvalidAddress if _no_such_address(*answer) else TemporaryFailure) from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise TemporaryFailure from exc
        return identity

    def _connect(self) -> smtplib.SMTP:
        parts = urlsplit(self.url)
        host = parts.hostname or ""
        context = ssl.create_default_context()
        if parts.scheme == "smtps":
            server: smtplib.SMTP = smtplib.SMTP_SSL(
                host, parts.port or 465, timeout=TIMEOUT_SECONDS, context=context
            )
        else:
            server = smtplib.SMTP(host, parts.port or 587, timeout=TIMEOUT_SECONDS)
        try:
            if parts.scheme == "smtp":
                server.ehlo()
                # Sem criptografia, só para um servidor de teste na própria máquina.
                if server.has_extn("starttls") or not self.local:
                    server.starttls(context=context)
            if parts.username:
                server.login(unquote(parts.username), unquote(parts.password or ""))
        except Exception:
            server.close()
            raise
        return server


def channel_state(channel: Channel) -> ChannelState:
    """Fora do ambiente local, canal sem fornecedor fica desligado: ninguém acha que foi avisado."""

    if channel is Channel.EMAIL and settings.mail_url:
        return ChannelState.REAL
    local = is_local_environment(settings.environment)
    return ChannelState.SIMULATED if local else ChannelState.OFF


def mail_is_on() -> bool:
    return channel_state(Channel.EMAIL) is ChannelState.REAL


def adapter_for(channel: Channel) -> ChannelAdapter:
    match channel_state(channel):
        case ChannelState.REAL:
            local = is_local_environment(settings.environment)
            return SmtpChannel(settings.mail_url, settings.mail_from, local)
        case ChannelState.SIMULATED:
            return simulator
        case _:
            raise TemporaryFailure


def public_link(path: str, fragment: str) -> str:
    """Depois do `#`: o navegador não manda esta parte a servidor nenhum."""

    base = (settings.public_url or settings.cors_origins[0]).rstrip("/")
    return f"{base}{path}#{fragment}"
