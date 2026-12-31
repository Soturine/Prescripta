"""Porta de saída das mensagens. O único adaptador é o simulador: nada sai desta máquina.

Um canal de verdade entra aqui, por API oficial do fornecedor e contrato da clínica. Ele recebe a
mesma chave em toda tentativa e deve entregar uma vez só para cada chave.
"""

from __future__ import annotations

import hashlib
from collections import deque
from dataclasses import dataclass, field
from typing import Protocol

from app.domain.messaging import Channel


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


def adapter_for(_channel: Channel) -> ChannelAdapter:
    return simulator
