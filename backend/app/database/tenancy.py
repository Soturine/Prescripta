"""Segunda barreira entre instituições no PostgreSQL (ADR 023).

As políticas de linha comparam cada registro com a instituição declarada na transação. A autorização
da aplicação continua sendo a primeira barreira e a única no SQLite. Sem instituição declarada, as
tabelas protegidas aparecem vazias e recusam gravação.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, event, text
from sqlalchemy.orm import Session

SETTING = "prescripta.institution_id"


def _declare(connection: Connection, institution_id: str) -> None:
    if connection.dialect.name == "postgresql":
        # `true` limita o valor à transação: a conexão volta limpa para o próximo usuário do pool.
        connection.execute(
            text("SELECT set_config(:name, :value, true)"),
            {"name": SETTING, "value": institution_id},
        )


def act_for_institution(db: Session, institution_id: str) -> None:
    """Chame só com a instituição de quem já foi identificado, nunca com um valor do pedido."""

    db.info["institution_id"] = institution_id
    if db.in_transaction():
        _declare(db.connection(), institution_id)


@event.listens_for(Session, "after_begin")
def _declare_again(session: Session, _transaction: Any, connection: Connection) -> None:
    """Depois de um `commit` no meio do pedido, a transação seguinte começa sem o valor."""

    if institution_id := session.info.get("institution_id"):
        _declare(connection, institution_id)


def bypasses_row_security(connection: Connection) -> bool | None:
    """Donos de tabela e superusuários ignoram as políticas. `None` quando o banco não as tem."""

    if connection.dialect.name != "postgresql":
        return None
    return not connection.scalar(text("SELECT row_security_active('patients')"))
