"""Regras puras das mensagens: o que dizem, quando saem e quando desistem.

O texto nunca diz paciente, serviço, profissional ou conteúdo. Quem lê a tela bloqueada do telefone
de outra pessoa só descobre que há algo no portal.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo


class Channel(StrEnum):
    EMAIL = "email"
    SMS = "sms"
    WHATSAPP = "whatsapp"


class ChannelState(StrEnum):
    REAL = "real"
    # Só no ambiente local: a mensagem é registrada e não sai da máquina.
    SIMULATED = "simulated"
    OFF = "off"


class MessageKind(StrEnum):
    APPOINTMENT_REMINDER = "appointment_reminder"
    APPOINTMENT_CHANGED = "appointment_changed"
    CONTENT_RELEASED = "content_released"
    CLINIC_ANSWERED = "clinic_answered"
    PASSWORD_RESET = "password_reset"


class MessageStatus(StrEnum):
    PENDING = "pending"
    # O canal aceitou. Entrega só com o aviso dele.
    SENT = "sent"
    DELIVERED = "delivered"
    # Esgotou as tentativas ou o endereço não existe: alguém precisa olhar.
    DEAD = "dead"
    CANCELLED = "cancelled"


BACKOFF = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=30),
    timedelta(hours=2),
)
MAX_ATTEMPTS = len(BACKOFF) + 1
KEEP_TRYING_FOR = timedelta(days=3)
RESET_VALID_FOR = timedelta(hours=1)
STAFF_RESET_VALID_FOR = timedelta(hours=24)

_TEXTS = {
    "pt-BR": {
        MessageKind.APPOINTMENT_REMINDER: (
            "Lembrete de {sender}: você tem um horário em {day} às {hour}. Detalhes no portal."
        ),
        MessageKind.APPOINTMENT_CHANGED: (
            "Aviso de {sender}: um horário seu mudou. Veja no portal."
        ),
        MessageKind.CONTENT_RELEASED: "Aviso de {sender}: há algo novo para você no portal.",
        MessageKind.CLINIC_ANSWERED: (
            "Aviso de {sender}: há uma resposta ao que você enviou. Veja no portal."
        ),
        MessageKind.PASSWORD_RESET: (
            "Mensagem de {sender}. Para criar uma senha nova, abra {link} em até 1 hora. "
            "Se não foi você quem pediu, ignore."
        ),
    },
    "en-US": {
        MessageKind.APPOINTMENT_REMINDER: (
            "Reminder from {sender}: you have a visit on {day} at {hour}. Details in the portal."
        ),
        MessageKind.APPOINTMENT_CHANGED: (
            "Notice from {sender}: one of your visits changed. See the portal."
        ),
        MessageKind.CONTENT_RELEASED: (
            "Notice from {sender}: there is something new for you in the portal."
        ),
        MessageKind.CLINIC_ANSWERED: (
            "Notice from {sender}: there is an answer to what you sent. See the portal."
        ),
        MessageKind.PASSWORD_RESET: (
            "Message from {sender}. To create a new password, open {link} within 1 hour. "
            "If you did not ask for this, ignore it."
        ),
    },
    "es-ES": {
        MessageKind.APPOINTMENT_REMINDER: (
            "Recordatorio de {sender}: tiene una cita el {day} a las {hour}. Más en el portal."
        ),
        MessageKind.APPOINTMENT_CHANGED: (
            "Aviso de {sender}: ha cambiado una de sus citas. Consúltelo en el portal."
        ),
        MessageKind.CONTENT_RELEASED: "Aviso de {sender}: tiene algo nuevo en el portal.",
        MessageKind.CLINIC_ANSWERED: (
            "Aviso de {sender}: hay una respuesta a lo que envió. Consúltela en el portal."
        ),
        MessageKind.PASSWORD_RESET: (
            "Mensaje de {sender}. Para crear una contraseña nueva, abra {link} antes de 1 hora. "
            "Si no la ha pedido usted, no haga nada."
        ),
    },
}
_DATES = {
    "pt-BR": ("%d/%m/%Y", "%H:%M"),
    "en-US": ("%m/%d/%Y", "%I:%M %p"),
    "es-ES": ("%d/%m/%Y", "%H:%M"),
}
_SUBJECTS = {
    "pt-BR": "Mensagem de {sender}",
    "en-US": "Message from {sender}",
    "es-ES": "Mensaje de {sender}",
}
_SENDER = {"pt-BR": "sua clínica", "en-US": "your clinic", "es-ES": "su clínica"}


def compose(
    kind: MessageKind,
    locale: str,
    *,
    sender: str | None = None,
    starts_at: datetime | None = None,
    link: str = "",
) -> str:
    """`starts_at` já no fuso do local de atendimento."""

    language = locale if locale in _TEXTS else "pt-BR"
    day, hour = _DATES[language]
    return _TEXTS[language][kind].format(
        sender=sender or _SENDER[language],
        day=starts_at.strftime(day) if starts_at else "",
        hour=starts_at.strftime(hour) if starts_at else "",
        link=link,
    )


def subject_for(locale: str, sender: str | None) -> str:
    """O mesmo para todo aviso: o assunto aparece na tela bloqueada do telefone."""

    language = locale if locale in _SUBJECTS else "pt-BR"
    return _SUBJECTS[language].format(sender=" ".join((sender or _SENDER[language]).split()))


def after_quiet_hours(moment: datetime, tz: ZoneInfo, start: int, end: int) -> datetime:
    """O próprio instante, se pode sair agora; senão, o fim do silêncio. Horas iguais: sem silêncio.

    O período pode atravessar a meia-noite (das 21 às 8).
    """

    local = moment.astimezone(tz)
    hour = local.hour
    quiet = start <= hour < end if start < end else hour >= start or hour < end
    if start == end or not quiet:
        return moment
    opening = local.replace(hour=end, minute=0, second=0, microsecond=0, fold=0)
    if opening <= local:
        opening += timedelta(days=1)
    return opening.astimezone(moment.tzinfo)


def retry_at(attempts: int, now: datetime) -> datetime | None:
    """`None` quando não vale mais tentar."""

    return None if attempts >= MAX_ATTEMPTS else now + BACKOFF[attempts - 1]
