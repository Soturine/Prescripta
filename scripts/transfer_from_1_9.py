#!/usr/bin/env python3
"""Leva os dados de um banco PostgreSQL da v1.9.0 para um banco vazio da versão atual.

    export PRESCRIPTA_TRANSFER_SOURCE_URL=postgresql://...   # v1.9.0, só lido
    export PRESCRIPTA_TRANSFER_TARGET_URL=postgresql://...   # novo, dono das tabelas
    python scripts/transfer_from_1_9.py --check --report conferencia.json
    python scripts/transfer_from_1_9.py --report transferencia.json

A origem é aberta somente para leitura. No destino tudo acontece em uma transação: ou chega inteiro
e conferido, ou nada muda e dá para repetir. Nenhum dado de pessoa, senha ou conteúdo de linha
aparece na tela ou no relatório. O passo a passo está em docs/operations/upgrade-from-1-9.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import psycopg  # noqa: E402
import sqlalchemy as sa  # noqa: E402
from alembic.script import ScriptDirectory  # noqa: E402
from psycopg import sql  # noqa: E402

from app.cli.database import RUNTIME_ROLE  # noqa: E402
from app.core.version import ANALYSIS_PACKAGE, COMPARISON_PACKAGE  # noqa: E402
from app.database import tenant_tables  # noqa: E402, F401  (registra todas as tabelas)
from app.database.session import Base  # noqa: E402
from app.domain.clinical_state import clinical_states  # noqa: E402
from app.services.clinical_snapshot import clinical_snapshot_hash  # noqa: E402

SOURCE_ENV = "PRESCRIPTA_TRANSFER_SOURCE_URL"
TARGET_ENV = "PRESCRIPTA_TRANSFER_TARGET_URL"
SOURCE_VERSION = "3a4b5c6d7e8f"
VERSION_TABLE = "alembic_version"
COMMON_SETTINGS = (
    "SET client_encoding = 'UTF8'",
    "SET timezone = 'UTC'",
    "SET datestyle = 'ISO, YMD'",
    "SET intervalstyle = 'postgres'",
    "SET extra_float_digits = 1",
    "SET bytea_output = 'hex'",
    "SET statement_timeout = 0",
    "SET idle_in_transaction_session_timeout = 0",
    # Se uma política fosse esconder linhas, a leitura falha em vez de vir incompleta.
    "SET row_security = off",
)

# O que a v2 deixou de guardar e ainda consegue mostrar por outro caminho. Fora daqui, ou quando a
# condição é falsa, o valor se perderia: o comando para e só segue com --accept-dropped.
_SAME_USER = "EXISTS (SELECT 1 FROM users u WHERE u.id = t.user_id AND u.{0} = t.user_{0})"
STILL_KNOWN = {
    ("audit_events", "user_name"): _SAME_USER.format("name"),
    ("audit_events", "user_email"): _SAME_USER.format("email"),
    ("prescription_audits", "user_name"): _SAME_USER.format("name"),
    ("prescription_audits", "user_email"): _SAME_USER.format("email"),
    ("prescription_audits", "dose_mg"): "(t.dose_input->>'amount_mg')::float8 = t.dose_mg",
    ("prescription_audits", "frequency_per_day"): (
        "t.dose_input->>'frequency_per_day' = t.frequency_per_day::text"
    ),
    # Na v2 toda checagem de qualidade tem estudo e coorte: é o que "scoped" dizia.
    ("data_quality_runs", "scope_status"): "t.scope_status = 'scoped'",
}
UNCERTAIN = (
    "A conexão caiu na última confirmação, e não há como saber daqui se ela valeu. Rode de novo: "
    "se o destino for recusado por não estar vazio, a transferência tinha terminado, porque nunca "
    "entra só uma parte."
)


class Refused(Exception):
    """Nada foi copiado. Cada problema traz só tabela, coluna e contagem."""

    def __init__(self, *problems: str) -> None:
        super().__init__("\n".join(problems))
        self.problems = list(problems)


class Mismatch(Exception):
    """A cópia não confere com a origem ou com as regras do destino."""


@dataclass(frozen=True)
class Column:
    required: bool
    default: str | None
    computed: bool


@dataclass(frozen=True)
class ForeignKey:
    name: str
    table: str
    parent: str
    columns: tuple[str, ...]
    parent_columns: tuple[str, ...]
    deferrable: bool


@dataclass
class Digest:
    """Soma dos resumos das linhas: a ordem não importa, e linha repetida conta."""

    rows: int = 0
    total: int = 0

    def add(self, row: tuple[str | None, ...]) -> None:
        line = hashlib.sha256(json.dumps(row).encode()).digest()
        self.total = (self.total + int.from_bytes(line, "big")) % 2**256
        self.rows += 1

    @property
    def sha256(self) -> str:
        return f"{self.total:064x}"


@dataclass
class Plan:
    order: list[str]
    columns: dict[str, list[str]]
    fillers: dict[str, dict[str, Any]]
    deferred: list[ForeignKey]
    keys: list[ForeignKey]


Row = dict[str, str | None]


@dataclass
class Decisions:
    """O resultado de cada checagem ganha o nome que a v2 lê, e o resumo de integridade é refeito.

    O resumo antigo fica dentro do próprio registro. Quando ele já não confere na origem, a linha
    vai como está: um resumo novo esconderia a alteração.
    """

    converted: int = 0
    kept: int = 0

    def __call__(self, row: Row) -> Row:
        snapshot = json.loads(row["clinical_snapshot"] or "{}")
        if not snapshot or "result" in snapshot:
            return row
        recorded = (row["hash_algorithm"], row["snapshot_hash"])
        result = snapshot.get("legacy_result") or {}
        if recorded != clinical_snapshot_hash(snapshot) or not (
            {"status", "risk_level", "alerts"} <= set(result)
        ):
            self.kept += 1
            return row
        patient = snapshot.get("patient") or {}
        if not patient.get("clinical_states"):
            # Antes da 1.3.0, `false` aqui não distinguia "não tem" de "não informado".
            known = patient | {
                name: patient.get(name) or None for name in ("hypertension", "diabetes")
            }
            patient["clinical_states"] = clinical_states(argparse.Namespace(**known))
            snapshot["patient"] = patient
        snapshot["result"] = snapshot.pop("legacy_result")
        snapshot["converted_from"] = {"version": "1.9.0", "snapshot_hash": row["snapshot_hash"]}
        self.converted += 1
        return row | {
            "clinical_snapshot": json.dumps(snapshot),
            "snapshot_hash": clinical_snapshot_hash(snapshot)[1],
        }


@dataclass
class Transfer:
    source: psycopg.Connection
    target: psycopg.Connection
    role: str
    accept_dropped: bool
    report: dict[str, Any]
    decisions: Decisions = field(default_factory=Decisions)

    def run(self) -> None:
        self._versions()
        plan = self._plan()
        rules = constraints(self.target)
        for key in plan.deferred:
            alter_key(self.target, key, "DEFERRABLE INITIALLY DEFERRED")
        for table in plan.order:
            self._copy(table, plan)
        self._sequences(plan)
        self.target.execute("SET CONSTRAINTS ALL IMMEDIATE")
        for key in plan.deferred:
            alter_key(self.target, key, "NOT DEFERRABLE")
        if constraints(self.target) != rules:
            raise Mismatch("As regras do banco de destino mudaram durante a cópia.")
        self._broken_rules(plan)
        self._separation(plan)
        self.report["decisions"] = {
            "converted": self.decisions.converted,
            "left_as_they_were": self.decisions.kept,
        }

    def _versions(self) -> None:
        place = (
            "SELECT pg_postmaster_start_time()::text, oid FROM pg_database "
            "WHERE datname = current_database()"
        )
        if fetch(self.source, place) == fetch(self.target, place):
            raise Refused("A origem e o destino são o mesmo banco.")
        found = versions(self.source)
        self.report["source_version"] = ", ".join(found) or None
        if found != [SOURCE_VERSION]:
            raise Refused(
                f"A origem não é um banco da v1.9.0 (encontrado: {', '.join(found) or 'nada'}; "
                f"esperado: {SOURCE_VERSION}). Um banco 1.x mais antigo precisa antes chegar à "
                "v1.9.0 com as migrações dela."
            )
        head = ScriptDirectory(str(BACKEND / "migrations")).get_current_head()
        found = versions(self.target)
        self.report["target_version"] = ", ".join(found) or None
        if found != [head]:
            raise Refused(
                "O destino não está na versão deste código (encontrado: "
                f"{', '.join(found) or 'nada'}; esperado: {head}). Crie um banco vazio e rode "
                "`python -m app.cli.database` com esta mesma versão."
            )

    def _plan(self) -> Plan:
        old, new = columns(self.source), columns(self.target)
        keys = foreign_keys(self.target)
        order, deferred = dependency_order(new, keys)
        # Ninguém grava no destino entre conferir que está vazio e terminar.
        self.target.execute(
            sql.SQL("LOCK TABLE {} IN ACCESS EXCLUSIVE MODE").format(
                sql.SQL(", ").join(map(sql.Identifier, order))
            )
        )
        problems = [
            f"O destino não está vazio: a tabela {name} tem dados."
            for name in order
            if fetch(self.target, "SELECT EXISTS (SELECT 1 FROM {})", name) == [(True,)]
        ]
        problems += self._role_problems()
        shared = [name for name in order if name in old]
        fillers: dict[str, dict[str, Any]] = {name: {} for name in shared}
        self.report["new_tables"] = [name for name in order if name not in old]
        self.report["new"], self.report["empty_required"], self.report["dropped"] = [], [], []
        for table in shared:
            problems += self._new_columns(table, old[table], new[table], fillers[table])
            problems += self._tightened(table, old[table], new[table])
        problems += self._dropped(old, new)
        self._old_formats(old)
        if problems:
            raise Refused(*problems)
        common = {
            name: [
                column
                for column, item in new[name].items()
                if column in old[name] and not item.computed
            ]
            for name in shared
        }
        return Plan(
            order=[name for name in shared if common[name]],
            columns=common,
            fillers=fillers,
            deferred=deferred,
            keys=keys,
        )

    def _role_problems(self) -> list[str]:
        role = sql.Literal(self.role)
        known = sql.SQL("SELECT 1 FROM pg_roles WHERE rolname = {}").format(role)
        # O usuário é do servidor, mas o acesso é de cada banco: o da 1.x já existe e não entra.
        closed = sql.SQL(
            "SELECT 1 FROM pg_class WHERE relrowsecurity "
            "AND relnamespace = 'public'::regnamespace "
            "AND NOT has_table_privilege({}, oid, 'SELECT') LIMIT 1"
        ).format(role)
        if not fetch(self.target, known) or fetch(self.target, closed):
            return [
                f"O usuário comum {self.role} não existe ou não tem acesso ao destino. Rode "
                "`python -m app.cli.database` no destino com PRESCRIPTA_RUNTIME_DATABASE_PASSWORD "
                "definida."
            ]
        # Até o PostgreSQL 15, ser membro já permite agir como o outro usuário.
        right = "SET" if self.target.info.server_version >= 160000 else "MEMBER"
        allowed = sql.SQL("SELECT pg_has_role(current_user, {}, {})").format(
            role, sql.Literal(right)
        )
        if fetch(self.target, allowed) != [(True,)]:
            return [
                f"O usuário do destino não pode agir como {self.role}, e sem isso não há como "
                "conferir a separação entre clínicas. "
                f"Rode antes: GRANT {self.role} TO CURRENT_USER."
            ]
        return []

    def _new_columns(
        self, table: str, old: dict[str, Column], new: dict[str, Column], fillers: dict[str, Any]
    ) -> Iterator[str]:
        for name, column in new.items():
            if name in old or column.computed:
                continue
            filled_by = "database" if column.default else "empty"
            if column.required and not column.default:
                value = model_default(table, name)
                if value is not None:
                    fillers[name], filled_by = value, "model"
                elif fetch(self.source, "SELECT EXISTS (SELECT 1 FROM {})", table) == [(True,)]:
                    yield (
                        f"A coluna {table}.{name} é obrigatória, não existia na v1.9.0 e não tem "
                        "valor padrão."
                    )
                    continue
            self.report["new"].append({"table": table, "column": name, "filled_by": filled_by})

    def _tightened(
        self, table: str, old: dict[str, Column], new: dict[str, Column]
    ) -> Iterator[str]:
        for name, column in new.items():
            if not column.required or name not in old or old[name].required:
                continue
            query = sql.SQL("SELECT count(*) FROM {} WHERE {} IS NULL")
            nulls = self._count(query.format(sql.Identifier(table), sql.Identifier(name)))
            if nulls:
                self.report["empty_required"].append(
                    {"table": table, "column": name, "nulls": nulls}
                )
                yield f"Vazio na origem e obrigatório na v2, em {table}.{name}: {nulls} linha(s)."

    def _dropped(
        self, old: dict[str, dict[str, Column]], new: dict[str, dict[str, Column]]
    ) -> Iterator[str]:
        lost = []
        for table, found in old.items():
            if table == VERSION_TABLE:
                continue
            if table not in new:
                rows = self._count(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table)))
                self.report["dropped"].append(
                    {"table": table, "column": None, "rows": rows, "lost": rows}
                )
                if rows:
                    lost.append(f"{table}: {rows}")
                continue
            for name, column in found.items():
                if name in new[table]:
                    continue
                rows, gone = self._dropped_column(table, name, column)
                self.report["dropped"].append(
                    {"table": table, "column": name, "rows": rows, "lost": gone}
                )
                if gone:
                    lost.append(f"{table}.{name}: {gone}")
        if lost and not self.accept_dropped:
            yield (
                "A v2 não tem onde guardar estes valores (linhas): "
                + "; ".join(lost)
                + ". Eles continuam só na origem. "
                "Para transferir sem eles, repita com --accept-dropped."
            )

    def _dropped_column(self, table: str, name: str, column: Column) -> tuple[int, int]:
        value = sql.SQL("t.{}").format(sql.Identifier(name))
        filled = sql.SQL("{} IS NOT NULL").format(value)
        useful = filled
        if column.default and "(" not in column.default:
            useful = sql.SQL("{} AND {}::text IS DISTINCT FROM ({})::text").format(
                filled, value, sql.SQL(column.default)
            )
        gone = useful
        if known := STILL_KNOWN.get((table, name)):
            gone = sql.SQL("{} AND ({}) IS NOT TRUE").format(filled, sql.SQL(known))
        query = sql.SQL("SELECT count(*) FILTER (WHERE {}), count(*) FILTER (WHERE {}) FROM {} t")
        return fetch(self.source, query.format(useful, gone, sql.Identifier(table)))[0]

    def _old_formats(self, old: dict[str, dict[str, Column]]) -> None:
        """A v2 guarda estes registros, mas não os executa nem confere."""

        found = {"cohort_definitions": 0, "research_packages": 0}
        if "cohort_definition_versions" in old:
            found["cohort_definitions"] = self._count(
                "SELECT count(*) FROM cohort_definition_versions "
                "WHERE definition->>'schema_version' IS DISTINCT FROM '2'"
            )
        if "research_packages" in old:
            found["research_packages"] = self._count(
                sql.SQL(
                    "SELECT count(*) FROM research_packages "
                    "WHERE (manifest->>'schema_version' IN ({}, {})) IS NOT TRUE"
                ).format(sql.Literal(ANALYSIS_PACKAGE), sql.Literal(COMPARISON_PACKAGE))
            )
        self.report["old_formats"] = found

    def _copy(self, table: str, plan: Plan) -> None:
        names = plan.columns[table]
        convert = self.decisions if table == "prescription_audits" else None
        read, written = copy_table(
            self.source, self.target, table, names, plan.fillers[table], convert
        )
        arrived = Digest()
        with self.target.cursor() as cursor, cursor.copy(copy_out(table, names)) as rows:
            for row in rows.rows():
                arrived.add(row)
        if arrived != written or read.rows != written.rows:
            raise Mismatch(
                f"A tabela {table} não chegou igual: {read.rows} linha(s) lidas, {arrived.rows} no "
                "destino."
            )
        self.report["tables"].append(
            {
                "table": table,
                "rows": arrived.rows,
                "sha256": arrived.sha256,
                "source_sha256": read.sha256,
            }
        )

    def _sequences(self, plan: Plan) -> None:
        """O próximo número nunca repete um já usado, nem o de um registro apagado."""

        before = {(table, column): name for table, column, name in sequences(self.source)}
        for table, column, name in sequences(self.target):
            if table not in plan.columns:
                continue
            following = 1
            if (table, column) in before:
                found = fetch(
                    self.source, "SELECT last_value + is_called::int FROM {}", before[table, column]
                )
                following = found[0][0]
            highest = sql.SQL("SELECT coalesce(max({}), 0) + 1 FROM {}").format(
                sql.Identifier(column), sql.Identifier(table)
            )
            following = max(following, fetch(self.target, highest)[0][0])
            # Ao contrário de `setval`, isto é desfeito junto com a transação.
            self.target.execute(
                sql.SQL("ALTER SEQUENCE {} RESTART WITH {}").format(
                    sql.Identifier(name), sql.Literal(following)
                )
            )

    def _broken_rules(self, plan: Plan) -> None:
        """O banco já confere ao gravar. Isto prova que nenhuma regra estava desligada."""

        for key in plan.keys:
            pairs = list(zip(key.columns, key.parent_columns, strict=True))
            orphans = sql.SQL(
                "SELECT count(*) FROM {} c WHERE {} AND NOT EXISTS (SELECT 1 FROM {} p WHERE {})"
            )
            count = fetch(
                self.target,
                orphans.format(
                    sql.Identifier(key.table),
                    sql.SQL(" AND ").join(
                        sql.SQL("c.{} IS NOT NULL").format(sql.Identifier(child))
                        for child, _ in pairs
                    ),
                    sql.Identifier(key.parent),
                    sql.SQL(" AND ").join(
                        sql.SQL("p.{} = c.{}").format(sql.Identifier(parent), sql.Identifier(child))
                        for child, parent in pairs
                    ),
                ),
            )[0][0]
            if count:
                raise Mismatch(
                    f"{count} linha(s) de {key.table} apontam para nada em {key.parent}."
                )
        checks = fetch(
            self.target,
            "SELECT c.relname::text, k.conname::text, pg_get_expr(k.conbin, k.conrelid) "
            "FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid "
            "WHERE k.contype = 'c' AND c.relnamespace = 'public'::regnamespace",
        )
        for table, name, rule in checks:
            query = sql.SQL("SELECT count(*) FROM {} WHERE NOT ({})")
            if fetch(self.target, query.format(sql.Identifier(table), sql.SQL(rule)))[0][0]:
                raise Mismatch(f"Há linhas de {table} fora da regra {name}.")
        disabled = fetch(
            self.target,
            "SELECT conname::text FROM pg_constraint WHERE NOT convalidated "
            "AND connamespace = 'public'::regnamespace "
            "UNION ALL SELECT i.indexrelid::regclass::text FROM pg_index i "
            "JOIN pg_class c ON c.oid = i.indrelid "
            "WHERE NOT i.indisvalid AND c.relnamespace = 'public'::regnamespace "
            "UNION ALL SELECT t.tgname::text FROM pg_trigger t "
            "JOIN pg_class c ON c.oid = t.tgrelid "
            "WHERE t.tgenabled = 'D' AND c.relnamespace = 'public'::regnamespace",
        )
        if disabled:
            raise Mismatch(
                "Regras desligadas no destino: " + ", ".join(item for (item,) in disabled)
            )

    def _separation(self, plan: Plan) -> None:
        """Como o usuário comum: sem dizer a clínica não aparece nada, e com ela só o que é dela."""

        protected = (
            "SELECT relname::text FROM pg_class "
            "WHERE relrowsecurity AND relnamespace = 'public'::regnamespace"
        )
        expected = {name for (name,) in fetch(self.source, protected)} & set(plan.columns)
        found = {name for (name,) in fetch(self.target, protected)}
        if missing := sorted(expected - found):
            raise Mismatch("Sem política de linha no destino: " + ", ".join(missing))
        tables = sorted(found & set(plan.columns))
        one_clinic = (
            "SELECT institution_id, count(*) FROM {} WHERE institution_id IS NOT NULL "
            "GROUP BY 1 ORDER BY 1 LIMIT 1"
        )
        owners = {
            table: fetch(self.target, one_clinic, table)
            for table in tables
            if "institution_id" in plan.columns[table]
        }
        self.target.execute("SET LOCAL row_security = on")
        self.target.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(self.role)))
        for table in tables:
            active = sql.SQL("SELECT row_security_active({}::regclass)").format(sql.Literal(table))
            visible = "SELECT count(*) FROM {}"
            if table in owners:
                # Linha sem clínica é do catálogo comum, ou evento sem dono conhecido.
                visible += " WHERE institution_id IS NOT NULL"
            declare(self.target, "")
            leak = fetch(self.target, active) != [(True,)]
            leak = leak or fetch(self.target, visible, table) != [(0,)]
            for clinic, rows in owners.get(table, []):
                declare(self.target, clinic)
                query = sql.SQL(
                    "SELECT count(*) FILTER (WHERE institution_id = {0}), "
                    "count(*) FILTER (WHERE institution_id <> {0}) FROM {1}"
                ).format(sql.Literal(clinic), sql.Identifier(table))
                leak = leak or fetch(self.target, query) != [(rows, 0)]
            if leak:
                raise Mismatch(f"A separação entre clínicas não funciona na tabela {table}.")
        declare(self.target, "")
        self.target.execute("RESET ROLE")
        self.target.execute("SET LOCAL row_security = off")
        self.report["row_security"] = {"role": self.role, "tables": len(tables)}

    def _count(self, query: str | sql.Composable) -> int:
        return fetch(self.source, query)[0][0]


def fetch(
    connection: psycopg.Connection, query: str | sql.Composable, *names: str
) -> list[tuple[Any, ...]]:
    if names:
        query = sql.SQL(query).format(*map(sql.Identifier, names))
    return connection.execute(query).fetchall()


def declare(connection: psycopg.Connection, institution_id: str) -> None:
    connection.execute(
        "SELECT set_config('prescripta.institution_id', %s, true)", (institution_id,)
    )


def versions(connection: psycopg.Connection) -> list[str]:
    if fetch(connection, f"SELECT to_regclass('public.{VERSION_TABLE}')::text") == [(None,)]:
        return []
    return sorted(name for (name,) in fetch(connection, f"SELECT version_num FROM {VERSION_TABLE}"))


def columns(connection: psycopg.Connection) -> dict[str, dict[str, Column]]:
    found: dict[str, dict[str, Column]] = {}
    for table, name, required, default, computed, identity in fetch(
        connection,
        "SELECT c.relname::text, a.attname::text, a.attnotnull, pg_get_expr(d.adbin, d.adrelid), "
        "a.attgenerated <> '', a.attidentity <> '' FROM pg_attribute a "
        "JOIN pg_class c ON c.oid = a.attrelid "
        "LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum "
        "WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p') "
        "AND NOT c.relispartition AND a.attnum > 0 AND NOT a.attisdropped "
        "ORDER BY c.relname, a.attnum",
    ):
        found.setdefault(table, {})[name] = Column(
            required, "identity" if identity else default, computed
        )
    return found


def foreign_keys(connection: psycopg.Connection) -> list[ForeignKey]:
    def names(key: str, owner: str) -> str:
        return (
            f"ARRAY(SELECT a.attname::text FROM unnest(k.{key}) WITH ORDINALITY u(n, i) "
            f"JOIN pg_attribute a ON a.attrelid = k.{owner} AND a.attnum = u.n ORDER BY u.i)"
        )

    return [
        ForeignKey(name, table, parent, tuple(children), tuple(parents), deferrable)
        for name, table, parent, children, parents, deferrable in fetch(
            connection,
            "SELECT k.conname::text, c.relname::text, p.relname::text, "
            f"{names('conkey', 'conrelid')}, {names('confkey', 'confrelid')}, k.condeferrable "
            "FROM pg_constraint k "
            "JOIN pg_class c ON c.oid = k.conrelid JOIN pg_class p ON p.oid = k.confrelid "
            "WHERE k.contype = 'f' AND c.relnamespace = 'public'::regnamespace ORDER BY k.conname",
        )
    ]


def constraints(connection: psycopg.Connection) -> list[tuple[Any, ...]]:
    return fetch(
        connection,
        "SELECT conrelid::regclass::text, conname::text, pg_get_constraintdef(oid), "
        "condeferrable, condeferred FROM pg_constraint "
        "WHERE connamespace = 'public'::regnamespace ORDER BY 1, 2",
    )


def sequences(connection: psycopg.Connection) -> list[tuple[str, str, str]]:
    return fetch(
        connection,
        "SELECT c.relname::text, a.attname::text, s.relname::text FROM pg_class s "
        "JOIN pg_depend d ON d.objid = s.oid AND d.classid = 'pg_class'::regclass "
        "AND d.refclassid = 'pg_class'::regclass AND d.deptype IN ('a', 'i') "
        "JOIN pg_class c ON c.oid = d.refobjid "
        "JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = d.refobjsubid "
        "WHERE s.relkind = 'S' AND s.relnamespace = 'public'::regnamespace ORDER BY 1, 2",
    )


def dependency_order(
    tables: dict[str, Any], keys: list[ForeignKey]
) -> tuple[list[str], list[ForeignKey]]:
    """Quem é apontado vai antes. Em um círculo, uma das chaves só é conferida no fim.

    A tabela que aponta para si mesma não precisa disso: a conferência vem depois da última linha.
    """

    waiting = [key for key in keys if key.table != key.parent]
    deferred: list[ForeignKey] = []
    while True:
        graph: dict[str, set[str]] = {
            name: set() for name in sorted(tables) if name != VERSION_TABLE
        }
        for key in waiting:
            graph[key.table].add(key.parent)
        try:
            order = list(TopologicalSorter(graph).static_order())
        except CycleError as error:
            parent, child = error.args[1][:2]
            broken = [key for key in waiting if (key.table, key.parent) == (child, parent)]
            waiting = [key for key in waiting if key not in broken]
            deferred += [key for key in broken if not key.deferrable]
            continue
        return order, deferred


def alter_key(connection: psycopg.Connection, key: ForeignKey, mode: str) -> None:
    connection.execute(
        sql.SQL("ALTER TABLE {} ALTER CONSTRAINT {} {}").format(
            sql.Identifier(key.table), sql.Identifier(key.name), sql.SQL(mode)
        )
    )


def model_default(table: str, column: str) -> Any:
    """Valor fixo do modelo. Hora ou código gerado agora seria inventar para linha antiga."""

    known = Base.metadata.tables.get(table)
    default = (
        known.columns[column].default if known is not None and column in known.columns else None
    )
    if default is None:
        return None
    if default.is_scalar:
        return getattr(default.arg, "value", default.arg)
    value = default.arg(None) if default.is_callable else None
    return json.dumps(value) if value in ([], {}) else None


def copy_out(table: str, names: list[str]) -> sql.Composed:
    return sql.SQL("COPY (SELECT {} FROM {}) TO STDOUT").format(
        sql.SQL(", ").join(map(sql.Identifier, names)), sql.Identifier(table)
    )


def copy_table(
    source: psycopg.Connection,
    target: psycopg.Connection,
    table: str,
    names: list[str],
    fillers: dict[str, Any],
    convert: Callable[[Row], Row] | None,
) -> tuple[Digest, Digest]:
    """Copia no formato de texto do próprio PostgreSQL, sem interpretar os valores."""

    into = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, [*names, *fillers]))
    )
    read, written, extra = Digest(), Digest(), tuple(fillers.values())
    with (
        source.cursor() as reader,
        target.cursor() as writer,
        reader.copy(copy_out(table, names)) as rows,
        writer.copy(into) as sink,
    ):
        for row in rows.rows():
            read.add(row)
            if convert:
                row = tuple(convert(dict(zip(names, row, strict=True))).values())
            written.add(row)
            sink.write_row(row + extra)
    return read, written


def connect(variable: str, name: str, *, read_only: bool) -> psycopg.Connection:
    text = os.getenv(variable, "")
    try:
        url = sa.make_url(text)
    except sa.exc.ArgumentError:
        raise Refused(
            f"Defina {variable} com o endereço postgresql:// do banco de {name}."
        ) from None
    if url.get_backend_name() != "postgresql":
        raise Refused(f"{variable} precisa ser um banco PostgreSQL.")
    options = url.translate_connect_args(username="user", database="dbname") | dict(url.query)
    if read_only:
        options["options"] = "-c default_transaction_read_only=on"
    try:
        connection = psycopg.connect(**options, autocommit=True)
    except (psycopg.Error, UnicodeError) as error:
        reason = type(error).__name__
        raise Refused(
            f"Não foi possível entrar no banco de {name} ({url.host}/{url.database}, {reason}). "
            "Confira endereço, usuário e senha."
        ) from None
    for setting in COMMON_SETTINGS:
        connection.execute(setting)
    return connection


def explain(error: psycopg.Error) -> str:
    """A mensagem do PostgreSQL pode trazer a linha inteira; só os nomes saem daqui."""

    details = error.diag
    place = ".".join(filter(None, (details.table_name, details.column_name)))
    parts = [type(error).__name__, details.sqlstate, place, details.constraint_name]
    return "O banco recusou a operação: " + ", ".join(filter(None, parts)) + "."


def transfer(options: argparse.Namespace, report: dict[str, Any]) -> None:
    with (
        connect(SOURCE_ENV, "origem", read_only=True) as source,
        connect(TARGET_ENV, "destino", read_only=False) as target,
    ):
        source.execute("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
        target.execute("SET lock_timeout = '10s'")
        target.execute("BEGIN")
        Transfer(source, target, options.runtime_role, options.accept_dropped, report).run()
        if options.check:
            target.execute("ROLLBACK")
        else:
            try:
                target.execute("COMMIT")
            except psycopg.OperationalError:
                raise Mismatch(UNCERTAIN) from None
        source.execute("ROLLBACK")


def summary(report: dict[str, Any]) -> Iterator[str]:
    yield f"Origem {report['source_version']} (v1.9.0), destino {report['target_version']}."
    for item in report["tables"]:
        if item["rows"]:
            yield f"  {item['table']}: {item['rows']}"
    filled = [item for item in report["tables"] if item["rows"]]
    yield (
        f"{sum(item['rows'] for item in filled)} linhas em {len(filled)} tabelas, conferidas por "
        "contagem, conteúdo, chaves, regras e separação entre clínicas."
    )
    for item in report["dropped"]:
        if item["rows"] or item["lost"]:
            place = ".".join(filter(None, (item["table"], item["column"])))
            if item["lost"]:
                yield f"Sem lugar na v2, só na origem. {place}: {item['lost']} linha(s)."
            else:
                yield f"Sem coluna na v2, mas visível nela. {place}: {item['rows']} linha(s)."
    decisions, formats = report["decisions"], report["old_formats"]
    if decisions["converted"]:
        yield f"Checagens de prescrição passadas para o formato da v2: {decisions['converted']}."
    if decisions["left_as_they_were"]:
        yield (
            f"Atenção: {decisions['left_as_they_were']} checagem(ns) já não passava(m) na "
            "conferência de integridade da origem. Foram copiadas sem alteração, e a v2 se recusa "
            "a abrir o relatório delas."
        )
    if formats["cohort_definitions"]:
        yield (
            f"Coortes no formato anterior à 0.9.0: {formats['cohort_definitions']}. Ficam "
            "guardadas; para executar, crie outra versão."
        )
    if formats["research_packages"]:
        yield (
            f"Pacotes de pesquisa emitidos pela 1.x: {formats['research_packages']}. Ficam "
            "guardados; a verificação da v2 não reconhece o formato. Gere outro se precisar "
            "verificar."
        )


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--check", action="store_true", help="faz e confere tudo, e desfaz no fim")
    parser.add_argument("--report", type=Path, metavar="ARQUIVO", help="relatório em JSON")
    parser.add_argument(
        "--accept-dropped", action="store_true", help="segue sem os valores que a v2 não guarda"
    )
    parser.add_argument("--runtime-role", default=RUNTIME_ROLE, help="usuário comum da aplicação")
    options = parser.parse_args(argv)
    if options.report and not options.report.resolve().parent.is_dir():
        parser.error("a pasta do relatório não existe")
    report: dict[str, Any] = {"status": "failed", "check": options.check, "problems": []}
    report |= {"source_version": None, "target_version": None, "tables": []}
    problems: list[str] = []
    try:
        transfer(options, report)
        report["status"] = "checked" if options.check else "transferred"
    except Refused as error:
        report["status"], problems = "refused", error.problems
    except Mismatch as error:
        problems = [str(error)]
    except psycopg.Error as error:
        problems = [explain(error)]
    except KeyboardInterrupt:
        problems = ["Interrompido."]
    report["problems"] = problems
    if options.report:
        options.report.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    if problems:
        print(*problems, sep="\n", file=sys.stderr)
        if problems != [UNCERTAIN]:
            print("Nada foi gravado no destino. A origem não foi alterada.", file=sys.stderr)
        return 1
    print(*summary(report), sep="\n")
    print(
        "Conferência concluída. Nada foi gravado." if options.check else "Transferência concluída."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
