"""Regras puras do portal: quem pode ver o quê, e até quando.

Uma conta do portal não é uma conta profissional. O que ela alcança vem só do vínculo com cada
paciente. Parentesco sozinho não abre nada: a clínica escreve em que se baseou e até quando vale.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum


class Relation(StrEnum):
    SELF = "self"
    # Responde legalmente pela pessoa. A clínica confere o documento e registra a base.
    LEGAL_REPRESENTATIVE = "legal_representative"
    # Alguém que a própria pessoa escolheu.
    AUTHORIZED = "authorized"


class Scope(StrEnum):
    APPOINTMENTS = "appointments"
    DOCUMENTS = "documents"
    REQUESTS = "requests"


class ShareKind(StrEnum):
    DOCUMENT = "document"
    # Registro assinado do prontuário, sem os campos reservados a uma profissão.
    RECORD = "record"
    # Orientação escrita para a pessoa, sem documento por trás.
    GUIDANCE = "guidance"


class RequestKind(StrEnum):
    CORRECTION = "correction"
    COPY = "copy"
    DELETION = "deletion"
    OTHER = "other"


class RequestOutcome(StrEnum):
    DONE = "done"
    PARTIAL = "partial"
    REFUSED = "refused"


class TermKind(StrEnum):
    # A pessoa declara que leu; sem isso o portal não abre os dados.
    NOTICE = "notice"
    # A pessoa escolhe, pode recusar sem perder nada e pode voltar atrás.
    CONSENT = "consent"


ALL_SCOPES = frozenset(Scope)
INVITATION_VALID_FOR = timedelta(days=7)
SESSION_VALID_FOR = timedelta(hours=4)
MAX_REPRESENTATION = timedelta(days=366)
OPEN_REQUESTS = 3
WAITING_UPLOADS = 5
WAITING_QUESTIONS = 5
DOWNLOAD_VALID_FOR = timedelta(minutes=5)


class PortalError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def check_link(
    relation: Relation,
    scopes: frozenset[Scope],
    valid_until: datetime | None,
    basis: str | None,
    now: datetime,
) -> None:
    """A própria pessoa vê tudo que é dela, sem prazo. Qualquer outra tem base, escopo e fim."""

    if relation is Relation.SELF:
        if valid_until is not None or scopes != ALL_SCOPES:
            raise PortalError("self_has_no_limits", "O acesso da própria pessoa não tem recorte.")
        return
    if not (basis or "").strip():
        raise PortalError("basis_required", "Informe em que se baseia o acesso desta pessoa.")
    if not scopes:
        raise PortalError("scope_required", "Escolha o que esta pessoa pode ver.")
    if valid_until is None or not now < valid_until <= now + MAX_REPRESENTATION:
        raise PortalError("end_required", "Escolha até quando o acesso vale, em até um ano.")


def link_is_active(
    valid_until: datetime | None, revoked_at: datetime | None, now: datetime
) -> bool:
    return revoked_at is None and (valid_until is None or as_utc(valid_until) > now)


def as_utc(value: datetime) -> datetime:
    """SQLite devolve a data sem fuso; o que foi gravado sempre é UTC."""

    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
