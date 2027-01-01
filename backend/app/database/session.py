from collections.abc import Generator
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Column, Connection, DateTime, Engine, create_engine, event, inspect
from sqlalchemy.dialects.sqlite import DATETIME
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from sqlalchemy.schema import CreateColumn

from app.core.config import is_local_environment, settings
from app.database.text_search import SQLITE_FUNCTION, fold_stored


class SqliteInstant(DATETIME):
    """O SQLite guarda a hora como texto e perde o fuso: grava sempre em UTC e devolve em UTC."""

    cache_ok = True

    def bind_processor(self, dialect):
        store = super().bind_processor(dialect)

        def process(value: datetime | None) -> str | None:
            if value is not None and value.tzinfo is not None:
                value = value.astimezone(UTC)
            return store(value)

        return process

    def result_processor(self, dialect, coltype):
        load = super().result_processor(dialect, coltype)

        def process(value: str | None) -> datetime | None:
            moment = load(value)
            return moment if moment is None else moment.replace(tzinfo=UTC)

        return process if self.timezone else load


def prepare_sqlite(engine: Engine) -> Engine:
    """O mesmo relógio e a mesma busca sem acento do PostgreSQL."""

    engine.dialect.colspecs = {**engine.dialect.colspecs, DateTime: SqliteInstant}

    @event.listens_for(engine, "connect")
    def add_functions(dbapi_connection, _record) -> None:
        dbapi_connection.create_function(SQLITE_FUNCTION, 1, fold_stored, deterministic=True)

    return engine


def build_engine(url: str) -> Engine:
    """No SQLite, transações explícitas: o driver padrão confirma ao liberar um savepoint."""

    if not url.startswith("sqlite"):
        return create_engine(url)
    built = prepare_sqlite(
        create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
    )

    @event.listens_for(built, "connect")
    def manual_transactions(dbapi_connection, _record) -> None:
        dbapi_connection.isolation_level = None

    @event.listens_for(built, "begin")
    def begin(connection: Connection) -> None:
        mode = connection.get_execution_options().get("sqlite_begin", "DEFERRED")
        connection.exec_driver_sql(f"BEGIN {mode}")

    return built


engine = build_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def reserve_sqlite_writer(db: Session, method: str) -> None:
    """Enfileira pedidos que podem gravar: no SQLite, `FOR UPDATE` não trava nada.

    Sem isto, duas reservas simultâneas leem o mesmo horário livre e ambas gravam.
    """

    if db.get_bind().dialect.name == "sqlite" and method not in {"GET", "HEAD", "OPTIONS"}:
        db.connection(execution_options={"sqlite_begin": "IMMEDIATE"})


def get_db(request: Request) -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        reserve_sqlite_writer(db, request.method)
        yield db
        db.commit()
    except Exception:
        finish_denied_request(db)
        raise
    finally:
        db.close()


# `function`: confirma a gravação antes de responder. No padrão do FastAPI a resposta sai primeiro,
# e quem recebeu "deu certo" poderia nunca saber que o banco recusou.
DbSession = Annotated[Session, Depends(get_db, scope="function")]


def finish_denied_request(db: Session) -> bool:
    """Persiste somente auditorias de negação quando a UoW segue imaculada.

    A função nunca confirma objetos clínicos pendentes. Se qualquer objeto
    diferente do evento de negação estiver novo, alterado ou removido, toda a
    unidade de trabalho é revertida.
    """

    pending = list(db.new)
    only_denials = bool(pending) and all(
        getattr(item, "action", None) == "authorization.denied"
        and getattr(item, "resource_type", None)
        for item in pending
    )
    if only_denials and not db.dirty and not db.deleted:
        # Grava em outra transação: no SQLite, dois pedidos que já leram e agora vão gravar travam
        # um ao outro, e um deles responderia erro 500 no lugar da recusa.
        for item in pending:
            db.expunge(item)
        db.rollback()
        reserve_sqlite_writer(db, "POST")
        db.add_all(pending)
        db.commit()
        db.info.pop("authorization_denials", None)
        return True
    db.rollback()
    db.info.pop("authorization_denials", None)
    return False


def init_db() -> None:
    from app.database import tenant_tables  # noqa: F401  (registra todas as tabelas)

    if not is_local_environment(settings.environment):
        _verify_migration_head()
        return
    missing = _columns_to_add()
    with engine.begin() as connection:
        for column in missing:
            definition = CreateColumn(column).compile(dialect=engine.dialect)
            connection.exec_driver_sql(f"ALTER TABLE {column.table.name} ADD COLUMN {definition}")
    Base.metadata.create_all(bind=engine)


def _columns_to_add() -> list[Column]:
    """O banco local nasce dos modelos, sem migração. Só recebe o que não mexe no que já tem.

    Tabela nova e coluna nova que aceita vazio entram. Com qualquer outra diferença o arquivo é
    recusado antes da primeira alteração.
    """

    found = inspect(engine)
    missing: list[Column] = []
    differences = []
    for name in set(found.get_table_names()) - {"alembic_version"}:
        if (table := Base.metadata.tables.get(name)) is None:
            differences.append(name)
            continue
        # Também a coluna que sobra: se for obrigatória, a primeira gravação falharia.
        existing = {column["name"] for column in found.get_columns(name)}
        differences += [f"{name}.{column}" for column in existing - set(table.c.keys())]
        for column in table.c:
            if column.name in existing:
                continue
            if column.nullable:
                missing.append(column)
            else:
                differences.append(f"{name}.{column.name}")
    if differences:
        raise RuntimeError(
            f"O banco {engine.url.database} é de outra versão (difere em {min(differences)}) e "
            "não foi alterado. Para recriar os dados fictícios: "
            "python scripts/prescripta.py reset-demo."
        )
    return missing


@lru_cache
def expected_revision() -> str | None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    backend = Path(__file__).parents[2]
    config = Config(str(backend / "alembic.ini"))
    # O caminho em alembic.ini é relativo ao diretório de execução.
    config.set_main_option("script_location", str(backend / "migrations").replace("%", "%%"))
    return ScriptDirectory.from_config(config).get_current_head()


def current_revision(connection: Connection) -> str | None:
    from alembic.runtime.migration import MigrationContext

    return MigrationContext.configure(connection).get_current_revision()


def _verify_migration_head() -> None:
    expected = expected_revision()
    with engine.connect() as connection:
        current = current_revision(connection)
    if current != expected:
        raise RuntimeError(
            f"Schema não migrado: revisão atual={current!r}, revisão esperada={expected!r}."
        )
