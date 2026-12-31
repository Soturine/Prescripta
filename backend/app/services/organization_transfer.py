"""Receber uma organização vinda de outra instalação.

Os números dos registros são os mesmos, porque há referências guardadas em texto e na auditoria.
Por isso só entra em instalação vazia, da mesma versão, e tudo é conferido antes de gravar.
Senhas, segundo fator, conexões, convites e assinatura não vêm: cada pessoa recebe senha nova.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import zipfile
from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import IO, Any

from sqlalchemy import Integer, LargeBinary, Table, func, insert, select, text
from sqlalchemy.orm import Session

from app.core.security import hash_password, secret_fingerprint
from app.core.version import APP_VERSION
from app.database.models import Base, InstitutionModel
from app.database.tenant_tables import TABLES, owned_tables
from app.domain.organization import OrganizationError, OrganizationStatus
from app.services.organization_archive import BATCH, FILES, LEFT_BEHIND, TRANSFER_FORMAT

Row = dict[str, Any]


def _refuse(code: str, message: str) -> OrganizationError:
    return OrganizationError(code, message)


class _Archive:
    """O arquivo só vale inteiro: nome, contagem e SHA-256 de cada parte precisam conferir."""

    def __init__(self, source: IO[bytes]) -> None:
        damaged = _refuse("transfer_damaged", "O arquivo está incompleto ou foi alterado.")
        try:
            self.zip = zipfile.ZipFile(source)
            self.manifest = json.loads(self.zip.read("manifest.json"))
        except (zipfile.BadZipFile, KeyError, ValueError) as exc:
            raise damaged from exc
        if self.manifest.get("format") != TRANSFER_FORMAT:
            raise _refuse(
                "transfer_format", "Este arquivo não é de transferência. Exporte com --transfer."
            )
        if self.manifest["application_version"] != APP_VERSION:
            raise _refuse(
                "transfer_version",
                f"O arquivo é da versão {self.manifest['application_version']} e esta instalação "
                f"é a {APP_VERSION}. As duas precisam ser iguais.",
            )
        self.entries = {item["file"]: item for item in self.manifest["entries"]}
        if set(self.zip.namelist()) != {"manifest.json", *self.entries}:
            raise damaged
        for name, entry in self.entries.items():
            with self.zip.open(name) as part:
                if hashlib.file_digest(part, "sha256").hexdigest() != entry["sha256"]:
                    raise damaged

    def rows(self, table: Table) -> list[Row]:
        found = []
        for folder in ("shared", "data"):
            name = f"{folder}/{table.name}.jsonl"
            if name in self.entries:
                with self.zip.open(name) as lines:
                    found += [_typed(table, json.loads(line)) for line in lines]
        return found

    def file(self, table: str, number: int) -> bytes | None:
        name = f"files/{FILES[table]}-{number}.pdf"
        return self.zip.read(name) if name in self.entries else None


_PARSE = {
    datetime: datetime.fromisoformat,
    date: date.fromisoformat,
    time: time.fromisoformat,
    Decimal: Decimal,
}


def _typed(table: Table, row: Row) -> Row:
    if unknown := set(row) - set(table.columns.keys()):
        raise _refuse("transfer_version", f"Coluna desconhecida em {table.name}: {min(unknown)}.")
    for name, value in row.items():
        if isinstance(value, str) and (parse := _PARSE.get(table.c[name].type.python_type)):
            row[name] = parse(value)
            # O SQLite exporta sem fuso, e o PostgreSQL leria como hora local.
            if getattr(table.c[name].type, "timezone", False) and row[name].tzinfo is None:
                row[name] = row[name].replace(tzinfo=UTC)
    return row


def _ordered(table: Table, rows: list[Row]) -> Iterator[Row]:
    """Quem é citado por outro da mesma tabela entra antes."""

    itself = [
        column.name
        for column in table.columns
        if any(reference.column.table is table for reference in column.foreign_keys)
    ]
    if not itself:
        yield from rows
        return
    key = next(iter(table.primary_key.columns)).name
    waiting = {row[key]: row for row in rows}
    while waiting:
        ready = [k for k, row in waiting.items() if not any(row[c] in waiting for c in itself)]
        if not ready:
            raise _refuse("transfer_damaged", f"Referência em círculo em {table.name}.")
        for number in ready:
            yield waiting.pop(number)


def _require_empty(db: Session) -> None:
    for name in ("institutions", "identities", *(table.name for table in owned_tables())):
        # Só o catálogo comum pode já existir; ele é comparado linha a linha.
        statement = select(func.count()).select_from(TABLES[name])
        if name == "medications":
            statement = statement.where(TABLES[name].c.institution_id.is_not(None))
        if db.scalar(statement):
            raise _refuse(
                "installation_not_empty",
                "Esta instalação já tem dados. A organização só entra em uma instalação vazia.",
            )


def _advance_numbering(db: Session, table: Table) -> None:
    """No PostgreSQL, gravar com número escolhido não avança o contador."""

    key = next(iter(table.primary_key.columns))
    if db.get_bind().dialect.name != "postgresql" or not isinstance(key.type, Integer):
        return
    db.execute(
        text(
            "SELECT setval(pg_get_serial_sequence(:name, :key), "
            f"(SELECT max({key.name}) FROM {table.name}))"
        ),
        {"name": table.name, "key": key.name},
    )


def receive(db: Session, source: IO[bytes]) -> dict[str, Any]:
    """Grava a organização inteira ou nada. Quem chama confirma a transação."""

    archive = _Archive(source)
    _require_empty(db)
    home = InstitutionModel.__table__
    organization = _typed(home, dict(archive.manifest["organization"])) | {
        "status": OrganizationStatus.ACTIVE.value,
        "status_reason": None,
        "status_changed_at": datetime.now(UTC),
        "status_before_deletion": None,
        "purge_after": None,
        # A assinatura fica para trás, e o prazo dela fecharia a instalação nova.
        "subscribed_until": None,
    }
    db.execute(insert(home), [organization])
    unusable = hash_password(secrets.token_urlsafe(32))
    owned = {table.name for table in owned_tables()}
    kept: dict[str, set[Any]] = {"institutions": {organization["id"]}}
    released = 0
    counts: dict[str, int] = {}
    for table in Base.metadata.sorted_tables:
        if table.name in LEFT_BEHIND or not (rows := archive.rows(table)):
            continue
        key = next(iter(table.primary_key.columns))
        kept[table.name] = {row[key.name] for row in rows}
        links = [
            (column, reference.column.table.name)
            for column in table.columns
            for reference in column.foreign_keys
            if reference.column.table is not table
        ]
        for row in rows:
            for column, other in links:
                if row[column.name] is None or row[column.name] in kept.get(other, set()):
                    continue
                # Só pode faltar gente de quem opera a instalação antiga, por exemplo na auditoria.
                if not column.nullable or other not in {"users", "identities"}:
                    raise _refuse("transfer_damaged", f"Falta a origem de {table.name}.")
                row[column.name] = None
                released += 1
            if "hashed_password" in table.columns:
                row["hashed_password"] = unusable
            if "mfa_enabled" in table.columns:
                row["mfa_enabled"] = False
            if table.name in FILES:
                row["content"] = archive.file(table.name, row[key.name])
        if table.name not in owned or table.name == "medications":
            rows = _new_shared(db, table, rows)
        ready = list(_ordered(table, rows))
        # Linhas com as mesmas colunas: o que falta em todas fica com o valor padrão do banco.
        for start in range(0, len(ready), BATCH):
            db.execute(insert(table), ready[start : start + BATCH])
        _advance_numbering(db, table)
        counts[table.name] = len(ready)
    return {
        "organization": organization["id"],
        "records": sum(counts.values()),
        "released_references": released,
        "documents_to_type_again": (
            0
            if archive.manifest.get("secret_fingerprint") == secret_fingerprint()
            else counts.get("patient_identifiers", 0)
        ),
        "people": counts.get("identities", 0),
        "tables": counts,
    }


def _new_shared(db: Session, table: Table, rows: list[Row]) -> list[Row]:
    """O catálogo que já existe aqui precisa ser igual ao de lá; nunca é sobrescrito."""

    keys = list(table.primary_key.columns)
    missing = []
    for row in rows:
        same = [key == row[key.name] for key in keys]
        found = db.execute(select(table).where(*same)).mappings().first()
        if found is None:
            missing.append(row)
        elif any(
            not isinstance(table.c[name].type, LargeBinary) and _same(found[name]) != _same(value)
            for name, value in row.items()
        ):
            raise _refuse(
                "catalog_differs",
                f"O catálogo desta instalação difere do arquivo em {table.name} "
                f"{row[keys[0].name]}.",
            )
    return missing


def _same(value: Any) -> Any:
    """O SQLite devolve data sem fuso; o PostgreSQL, com."""

    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value
