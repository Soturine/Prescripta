"""Prepara o banco com o usuário dono: migra e cria o usuário comum que a aplicação usa.

    python -m app.cli.database

Sem `PRESCRIPTA_RUNTIME_DATABASE_PASSWORD`, ou fora do PostgreSQL, apenas migra.
"""

from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from psycopg import sql
from sqlalchemy import Engine

from app.database.session import engine

RUNTIME_ROLE = "prescripta_app"
READ_ONLY = ("alembic_version",)
# A aplicação só acrescenta. Corrigir é lançar de novo.
APPEND_ONLY = ("finance_entries", "finance_postings", "stock_movements")


def ensure_runtime_role(owner: Engine, password: str, role: str = RUNTIME_ROLE) -> None:
    """Pode ler e gravar dados; não é dono, não altera tabelas e está sujeito às políticas."""

    with owner.begin() as connection:
        raw = connection.connection.driver_connection
        name = sql.Identifier(role)
        # O servidor recebe só o verificador: a senha não aparece no log de comandos.
        verifier = raw.pgconn.encrypt_password(
            password.encode(), role.encode(), b"scram-sha-256"
        ).decode()
        known = raw.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
        raw.execute(
            sql.SQL(
                "{} ROLE {} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION "
                "PASSWORD {}"
            ).format(sql.SQL("ALTER" if known else "CREATE"), name, sql.Literal(verifier))
        )
        for statement in (
            "GRANT USAGE ON SCHEMA public TO {}",
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}",
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}",
        ):
            raw.execute(sql.SQL(statement).format(name))
        for tables, denied in (
            (READ_ONLY, "INSERT, UPDATE, DELETE"),
            (APPEND_ONLY, "UPDATE, DELETE"),
        ):
            for table in tables:
                if raw.execute("SELECT to_regclass(%s)", (table,)).fetchone()[0]:
                    raw.execute(
                        sql.SQL("REVOKE {} ON {} FROM {}").format(
                            sql.SQL(denied), sql.Identifier(table), name
                        )
                    )


def refuse_another_version(owner: Engine, config: Config) -> None:
    """Sem isto, o banco de outra versão aparece como um erro interno do Alembic."""

    with owner.connect() as connection:
        found = MigrationContext.configure(connection).get_current_revision()
    known = {item.revision for item in ScriptDirectory.from_config(config).walk_revisions()}
    if found is not None and found not in known:
        raise SystemExit(
            f"O banco {owner.url.database} é de outra versão ({found}) e não foi alterado. "
            "Use um banco vazio; no Docker local, `docker compose down --volumes` apaga o atual."
        )


def main() -> int:
    backend = Path(__file__).parents[2]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations").replace("%", "%%"))
    refuse_another_version(engine, config)
    command.upgrade(config, "head")
    password = os.getenv("PRESCRIPTA_RUNTIME_DATABASE_PASSWORD", "")
    if password and engine.dialect.name == "postgresql":
        ensure_runtime_role(engine, password)
        print(f"Usuário {RUNTIME_ROLE} pronto.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
