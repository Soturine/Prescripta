"""Exportar e apagar os dados de uma organização.

A exportação leva tudo o que é da organização, com módulo ligado ou não, inclusive prontuário; por
isso exige capacidade própria e confirmação de senha. O texto do registro restrito da psicologia não
sai: quem administra não pode lê-lo, e a exportação não pode ser o atalho. A exclusão definitiva só
roda pela linha de comando de quem opera o banco, depois do prazo de espera.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from collections.abc import Iterable, Iterator, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import IO, Any

from sqlalchemy import Select, Table, delete, func, select, update
from sqlalchemy.orm import Session

from app.core.security import secret_fingerprint
from app.core.version import APP_VERSION
from app.database.models import InstitutionModel
from app.database.tenant_tables import (
    CATALOG,
    TABLES,
    belongs_to,
    owned_by_identity,
    owned_tables,
)
from app.domain.instant import as_utc
from app.domain.organization import OrganizationError, OrganizationStatus
from app.services.organization_service import refuse_with_subscription

# Bem abaixo do limite de parâmetros de um comando no PostgreSQL e no SQLite.
BATCH = 10_000
FORMAT = "prescripta-organization-export-v1"
# Só servem para o sistema reconhecer um código; fora dele não dizem nada e não devem circular.
OMITTED = {
    "token_sha256",
    "key_hash",
    "request_hash",
    "hashed_password",
    "login_sha256",
    "provider_ref_sha256",
    "event_sha256",
    "secret_encrypted",
    "link_encrypted",
}
# Arquivos saem à parte, como PDF. O enviado pelo paciente só existe enquanto espera conferência.
FILES = {"patient_document_files": "document-file", "portal_uploads": "portal-upload"}
# Colunas com o que foi escrito. Em registro restrito, a linha sai sem elas.
WRITTEN = {
    "clinical_records": ("answers", "absences"),
    "clinical_record_addenda": ("text", "reason"),
}


# Do outro lado não valem: a conta com quem opera, os códigos e as sessões ficam para trás.
LEFT_BEHIND = frozenset(
    {
        "account_mails",
        "api_connections",
        "billing_checkouts",
        "billing_invoices",
        "billing_subscriptions",
        "calendar_feeds",
        "cds_idempotency",
        "clinic_booking_invites",
        "clinic_idempotency",
        "institution_invitations",
        "portal_invitations",
        "portal_password_resets",
        "portal_sessions",
        "webhook_deliveries",
        "webhooks",
    }
)
TRANSFER_FORMAT = "prescripta-organization-transfer-v1"
# Senha não vai. `login_sha256` é só o e-mail do paciente resumido, e sem ele o portal não o acha.
# Quem confirmou o e-mail foi a outra instalação: aqui ele é confirmado de novo.
TRANSFER_OMITTED = {
    "hashed_password",
    "mfa_secret_encrypted",
    "mfa_last_counter",
    "email_confirmed_at",
}


def _plain(value: Any) -> Any:
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if hasattr(value, "isoformat"):  # time
        return value.isoformat()
    raise TypeError(type(value).__name__)


def _restricted(institution_id: str) -> Select[tuple[int]]:
    records = TABLES["clinical_records"]
    return select(records.c.id).where(
        records.c.institution_id == institution_id, records.c.record_class == "restricted"
    )


def _rows(
    db: Session, table: Table, institution_id: str, *, transfer: bool
) -> Iterator[dict[str, Any]]:
    omitted = TRANSFER_OMITTED if transfer else OMITTED
    columns = [column for column in table.columns if column.name not in omitted]
    if table.name in FILES:
        columns = [column for column in columns if column.name != "content"]
    key = list(table.primary_key.columns)
    statement = select(*columns).where(belongs_to(table, institution_id)).order_by(*key)
    hidden = () if transfer else WRITTEN.get(table.name, ())
    owner = "id" if table.name == "clinical_records" else "record_id"
    restricted = set(db.scalars(_restricted(institution_id))) if hidden else set()
    for row in db.execute(statement.execution_options(yield_per=500)).mappings():
        content = dict(row)
        if hidden and content[owner] in restricted:
            content |= dict.fromkeys(hidden)
        yield content


def _shared_rows(
    db: Session, cited: dict[str, set[Any]]
) -> Iterator[tuple[Table, list[dict[str, Any]]]]:
    """O catálogo inteiro e o mais que esta organização cita, como as contas das pessoas."""

    # O catálogo primeiro: ele também cita.
    for name in [*sorted(CATALOG), *sorted(set(cited) - CATALOG - {"institutions"})]:
        table = TABLES[name]
        columns = [column for column in table.columns if column.name not in TRANSFER_OMITTED]
        key = next(iter(table.primary_key.columns))
        statement = select(*columns).order_by(key)
        if name not in CATALOG:
            statement = statement.where(key.in_(cited[name]))
        if name == "medications":
            statement = statement.where(table.c.institution_id.is_(None))
        rows = [dict(row) for row in db.execute(statement).mappings()]
        for row in rows:
            _note_references(table, row, cited)
        yield table, rows


def _note_references(table: Table, row: dict[str, Any], cited: dict[str, set[Any]]) -> None:
    """Guarda as citações a tabelas comuns. O medicamento pode ser comum ou da organização."""

    owned = {item.name for item in owned_tables()} - {"medications"}
    for column in table.columns:
        for reference in column.foreign_keys:
            other = reference.column.table.name
            if other not in owned and row.get(column.name) is not None:
                cited.setdefault(other, set()).add(row[column.name])


def write_export(
    db: Session, institution_id: str, target: IO[bytes], *, transfer: bool = False
) -> dict[str, Any]:
    """`transfer` leva também o texto restrito e o catálogo comum, para outra instalação.

    Só a linha de comando oferece essa forma, e só para uma saída que segue direto para a cifra.
    """

    institution = db.get(InstitutionModel, institution_id)
    if institution is None:
        raise OrganizationError("organization_not_found", "Organização não encontrada.")
    entries: list[dict[str, Any]] = []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:

        def add(name: str, lines: Iterator[bytes], **extra: Any) -> None:
            seen = hashlib.sha256()
            records = 0
            with archive.open(name, "w") as stream:
                for line in lines:
                    seen.update(line)
                    stream.write(line)
                    records += 1
            entries.append({"file": name, "sha256": seen.hexdigest(), "records": records} | extra)

        cited: dict[str, set[Any]] = {}

        def lines(table: Table, rows: Iterable[dict[str, Any]]) -> Iterator[bytes]:
            for row in rows:
                if transfer:
                    _note_references(table, row, cited)
                yield (json.dumps(row, ensure_ascii=False, default=_plain) + "\n").encode()

        for table in owned_tables():
            if transfer and table.name in LEFT_BEHIND:
                continue
            rows = _rows(db, table, institution_id, transfer=transfer)
            add(f"data/{table.name}.jsonl", lines(table, rows))
        if transfer:
            for table, shared in _shared_rows(db, cited):
                add(f"shared/{table.name}.jsonl", lines(table, shared))
        for table_name, label in FILES.items():
            files = TABLES[table_name]
            for file_id in db.scalars(
                select(files.c.id)
                .where(belongs_to(files, institution_id), files.c.content.is_not(None))
                .order_by(files.c.id)
            ).all():
                content = db.scalar(select(files.c.content).where(files.c.id == file_id))
                add(f"files/{label}-{file_id}.pdf", iter((content,)))
        manifest = {
            "format": TRANSFER_FORMAT if transfer else FORMAT,
            "application_version": APP_VERSION,
            "exported_at": datetime.now(UTC).isoformat(),
            "organization": {
                column.name: getattr(institution, column.name)
                for column in InstitutionModel.__table__.columns
            },
            "entries": entries,
            # Os documentos são reconhecidos por um resumo feito com a chave da instalação.
            **({"secret_fingerprint": secret_fingerprint()} if transfer else {}),
            "withheld": {
                "restricted_records": (
                    0 if transfer else len(db.scalars(_restricted(institution_id)).all())
                )
            },
        }
        archive.writestr(
            "manifest.json",
            json.dumps(manifest, ensure_ascii=False, indent=2, default=_plain),
        )
    return manifest


def export_bytes(db: Session, institution_id: str) -> tuple[bytes, dict[str, Any]]:
    buffer = io.BytesIO()
    manifest = write_export(db, institution_id, buffer)
    return buffer.getvalue(), manifest


def _batches(keys: Sequence[Any]) -> Iterator[Sequence[Any]]:
    """O banco limita os parâmetros de um comando; a auditoria de anos passa desse limite."""

    return (keys[start : start + BATCH] for start in range(0, len(keys), BATCH))


def _release_outside_references(db: Session, keys: dict[str, Any]) -> None:
    """Registros da instalação que citam alguém desta organização continuam, sem a autoria."""

    for table in TABLES.values():
        if table.name in keys:
            continue
        for column in table.columns:
            for reference in column.foreign_keys:
                if gone := keys.get(reference.column.table.name):
                    statement = (
                        update(table).values({column.name: None})
                        if column.nullable
                        else delete(table)
                    )
                    for batch in _batches(gone):
                        db.execute(statement.where(column.in_(batch)))


def purge(db: Session, institution_id: str, *, now: datetime | None = None) -> dict[str, int]:
    """Apaga tudo o que é da organização, com a conexão do dono do banco. Sobra o cadastro vazio."""

    institution = db.scalar(
        select(InstitutionModel).where(InstitutionModel.id == institution_id).with_for_update()
    )
    if institution is None:
        raise OrganizationError("organization_not_found", "Organização não encontrada.")
    limit = institution.purge_after and as_utc(institution.purge_after)
    if institution.status != OrganizationStatus.DELETION_REQUESTED or limit is None:
        raise OrganizationError(
            "deletion_not_requested", "A exclusão precisa ser pedida pela organização antes."
        )
    if (now or datetime.now(UTC)) < limit:
        raise OrganizationError(
            "deletion_waiting", f"O prazo de espera termina em {limit.isoformat()}."
        )
    refuse_with_subscription(db, institution_id)
    db.flush()
    removed: dict[str, int] = {}
    tables = owned_tables()
    users, identities = TABLES["users"], TABLES["identities"]
    # Chaves são resolvidas antes: apagar o registro de origem primeiro esconderia os dependentes.
    keys = {
        table.name: db.scalars(
            select(next(iter(table.primary_key.columns))).where(belongs_to(table, institution_id))
        ).all()
        for table in tables
    }
    people = db.scalars(
        select(users.c.identity_id).where(users.c.institution_id == institution_id)
    ).all()
    _release_outside_references(db, keys)
    for table in reversed(tables):
        key = next(iter(table.primary_key.columns))
        # Registro que aponta para outro da mesma tabela pode ficar em outro lote.
        itself = {
            column.name: None
            for column in table.columns
            if any(reference.column.table is table for reference in column.foreign_keys)
        }
        if itself:
            for batch in _batches(keys[table.name]):
                db.execute(update(table).values(itself).where(key.in_(batch)))
        for batch in _batches(keys[table.name]):
            result = db.execute(delete(table).where(key.in_(batch)))
            removed[table.name] = removed.get(table.name, 0) + result.rowcount
    # A conta de quem também entra em outra organização continua.
    alone = [
        identity
        for identity in people
        if not db.scalar(
            select(func.count()).select_from(users).where(users.c.identity_id == identity)
        )
    ]
    for batch in _batches(alone):
        for table in owned_by_identity():
            db.execute(delete(table).where(table.c.identity_id.in_(batch)))
        result = db.execute(delete(identities).where(identities.c.id.in_(batch)))
        removed["identities"] = removed.get("identities", 0) + result.rowcount
    institution.name = "Organização excluída"
    institution.status = OrganizationStatus.PURGED.value
    institution.status_reason = None
    institution.purge_after = None
    institution.status_before_deletion = None
    institution.status_changed_at = now or datetime.now(UTC)
    db.flush()
    return removed
