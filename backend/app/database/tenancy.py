"""Segunda barreira entre organizações no PostgreSQL (ADR 023 e 029).

As políticas de linha comparam cada registro com o que a transação declarou: a organização de quem
já foi identificado ou, antes disso, a única linha que o pedido prova conhecer (o próprio vínculo, o
e-mail que está entrando ou o código de um convite). A autorização da aplicação continua sendo a
primeira barreira e a única no SQLite. Sem declaração, as tabelas protegidas aparecem vazias.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Connection, event, text
from sqlalchemy.orm import Session

PREFIX = "prescripta."
SETTING = f"{PREFIX}institution_id"
KEYS = frozenset(
    {"institution_id", "user_id", "identity_id", "login_email", "token_sha256", "platform"}
)


OWNED_ON_WRITE = frozenset({"audit_events", "consent_records", "generated_reports"})


def _apply(connection: Connection, values: dict[str, str]) -> None:
    if connection.dialect.name == "postgresql":
        for key, value in values.items():
            # `true` limita o valor à transação: a conexão volta limpa para o próximo do pool.
            connection.execute(
                text("SELECT set_config(:name, :value, true)"),
                {"name": f"{PREFIX}{key}", "value": value},
            )


def declare(db: Session, **values: str | int | None) -> None:
    """Informa ao banco em nome de quem a transação age. `None` retira a declaração.

    Use só com valor já verificado ou que o próprio pedido prova conhecer, nunca com um
    identificador de organização enviado pelo cliente.
    """

    unknown = set(values) - KEYS
    if unknown:
        raise ValueError(f"Declaração desconhecida: {', '.join(sorted(unknown))}")
    current: dict[str, str] = db.info.setdefault("tenancy", {})
    changed = {key: "" if value is None else str(value) for key, value in values.items()}
    current.update(changed)
    if db.in_transaction():
        _apply(db.connection(), changed)


def declared(db: Session, key: str) -> str | None:
    return db.info.get("tenancy", {}).get(key) or None


def act_for_institution(db: Session, institution_id: str) -> None:
    """Chame só com a instituição de quem já foi identificado, nunca com um valor do pedido."""

    declare(db, institution_id=institution_id)


@contextmanager
def acting_for(db: Session, institution_id: str) -> Iterator[None]:
    """Troca a organização por um trecho. Só para quem opera a plataforma, e sem ler prontuário."""

    previous = declared(db, "institution_id")
    db.flush()
    declare(db, institution_id=institution_id)
    try:
        yield
        db.flush()
    finally:
        declare(db, institution_id=previous)


@event.listens_for(Session, "after_begin")
def _declare_again(session: Session, _transaction: Any, connection: Connection) -> None:
    """Depois de um `commit` no meio do pedido, a transação seguinte começa sem os valores."""

    if values := session.info.get("tenancy"):
        _apply(connection, values)


@event.listens_for(Session, "before_flush")
def _own_new_records(session: Session, _context: Any, _instances: Any) -> None:
    """Estes registros pertencem à organização em nome de quem a sessão age."""

    if institution_id := declared(session, "institution_id"):
        for record in session.new:
            if getattr(record, "__tablename__", None) in OWNED_ON_WRITE:
                record.institution_id = record.institution_id or institution_id


def bypasses_row_security(connection: Connection) -> bool | None:
    """Donos de tabela e superusuários ignoram as políticas. `None` quando o banco não as tem."""

    if connection.dialect.name != "postgresql":
        return None
    return not connection.scalar(text("SELECT row_security_active('patients')"))
