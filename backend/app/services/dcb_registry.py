"""Lista oficial de Denominações Comuns Brasileiras, importada de um arquivo baixado pelo operador.

A Anvisa publica a lista consolidada em planilha, sem API. O arquivo entra em conferência, é
comparado com a lista em uso e só passa a valer quando alguém o ativa. Voltar à lista anterior é
ativá-la de novo. A DCB confirma a identidade de uma substância; não traz regra, dose nem classe.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, insert, or_, select
from sqlalchemy.orm import Session

from app.database.models import (
    ActiveIngredientModel,
    DcbEntryModel,
    DcbReleaseModel,
)
from app.services.audit_service import AuditService
from app.services.dcb_spreadsheet import Cell, SpreadsheetError, read_sheets
from app.services.normalizer import normalize_text, without_salt

MAX_BYTES = 10_000_000
MAX_ROWS = 60_000
# Uma lista muito menor que a atual costuma ser arquivo cortado, não revisão da Anvisa.
MAX_REMOVED_SHARE = 0.05
# A lista da IN 473/2026 tem 26 números CAS inválidos em 12.760. Muito mais é arquivo estragado.
MAX_BLANK_CAS = 10
MAX_BLANK_CAS_SHARE = 0.01
_COLUMNS = {
    "number": {"numero", "numero dcb", "n dcb", "no dcb", "dcb", "codigo dcb"},
    "name": {"nome", "denominacao", "denominacao comum brasileira", "nome dcb"},
    "cas": {"cas", "n cas", "no cas", "numero cas", "registro cas"},
}
# Sem número CAS, a publicação traz vazio, traço ou uma referência, quase sempre entre colchetes.
_NO_CAS = re.compile(r"^(?:|-+|\*+|\[.{1,60}\]|ref\. ?\d+|n/?a)$", re.I)
_EXCEL_EPOCH = date(1899, 12, 30)


class DcbError(ValueError):
    pass


@dataclass(frozen=True)
class DcbEntry:
    number: str
    name: str
    cas: str | None


@dataclass(frozen=True)
class DcbReading:
    """Substâncias lidas e o que foi preciso consertar ou deixar em branco no CAS."""

    entries: list[DcbEntry]
    repaired_cas: tuple[str, ...] = ()
    blank_cas: tuple[str, ...] = ()


@dataclass(frozen=True)
class DcbDiff:
    added: tuple[str, ...]
    removed: tuple[str, ...]
    renamed: tuple[str, ...]
    cas_changed: tuple[str, ...]
    current_total: int

    @property
    def suspicious_removal(self) -> bool:
        return len(self.removed) > self.current_total * MAX_REMOVED_SHARE


def valid_cas(value: str) -> bool:
    """Formato e dígito verificador do CAS."""

    if not re.fullmatch(r"\d{2,7}-\d{2}-\d", value):
        return False
    digits = value.replace("-", "")
    total = sum(int(digit) * weight for weight, digit in enumerate(reversed(digits[:-1]), 1))
    return total % 10 == int(digits[-1])


def read_dcb(raw: bytes) -> DcbReading:
    """Lê a planilha da Anvisa como foi publicada, ou um CSV já conferido pelo operador."""

    if not raw or len(raw) > MAX_BYTES:
        raise DcbError("Arquivo vazio ou acima do limite de 10 MB.")
    if raw.startswith(b"PK\x03\x04"):
        return _read_spreadsheet(raw)
    return DcbReading(parse_dcb(raw))


def _positions(titles: Iterable[tuple[int, str]]) -> dict[str, int] | None:
    found = {
        field: index
        for index, title in reversed(list(titles))
        for field, names in _COLUMNS.items()
        if normalize_text(title) in names
    }
    return found if len(found) == len(_COLUMNS) else None


def _restored_cas(value: Cell) -> str:
    """Desfaz o que o Excel e a digitação fizeram com o CAS. Quem decide é o dígito verificador."""

    if isinstance(value, str):
        return value.replace("\u2011", "-").rstrip(".")
    try:
        day = _EXCEL_EPOCH + timedelta(days=value)
    except OverflowError:
        return str(value)
    return f"{day.year}-{day.month:02d}-{day.day}"


def _read_spreadsheet(raw: bytes) -> DcbReading:
    try:
        sheets = read_sheets(raw)
    except SpreadsheetError as exc:
        raise DcbError(str(exc)) from exc
    lists = []
    for sheet in sheets:
        # O título da publicação vem antes do cabeçalho.
        for index, (_, cells) in enumerate(sheet[:10]):
            position = _positions((column, str(value)) for column, value in cells.items())
            if position:
                lists.append((position, sheet[index + 1 :]))
                break
    if not lists:
        raise DcbError("A planilha precisa das colunas numero, nome e cas.")
    if len(lists) > 1:
        raise DcbError("A lista está em mais de uma aba. Nada foi importado.")
    [(position, body)] = lists
    rows: list[tuple[int, str, str, str]] = []
    repaired: list[str] = []
    blank: list[str] = []
    for line, cells in body:
        number, name, cas = (
            " ".join(str(cells.get(position[field], "")).split())
            for field in ("number", "name", "cas")
        )
        # Substância alterada ocupa duas linhas mescladas; a segunda só traz o histórico.
        if not number and not name and not cas:
            continue
        if not _NO_CAS.match(cas) and not valid_cas(cas):
            restored = _restored_cas(cells[position["cas"]])
            label = f"{number.zfill(5)} {name}"
            if valid_cas(restored):
                repaired.append(f"{label}: {cas} → {restored}")
                cas = restored
            else:
                blank.append(f"{label}: {restored}")
                cas = ""
        rows.append((line, number, name, cas))
    entries = _checked(rows, [])
    if len(blank) > max(MAX_BLANK_CAS, len(entries) * MAX_BLANK_CAS_SHARE):
        raise DcbError(
            f"{len(blank)} números CAS ilegíveis em {len(entries)} substâncias. "
            "O arquivo parece estragado. Nada foi importado."
        )
    return DcbReading(entries, tuple(repaired), tuple(blank))


def parse_dcb(raw: bytes) -> list[DcbEntry]:
    """Lê o CSV inteiro ou recusa tudo, com as linhas a corrigir."""

    if b"\x00" in raw:
        raise DcbError("O arquivo não é um CSV de texto.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    header = text.split("\n", 1)[0]
    delimiter = max(";\t,", key=header.count)
    rows = csv.reader(io.StringIO(text), delimiter=delimiter)
    titles = next(rows, [])
    position = _positions(enumerate(titles))
    if position is None:
        raise DcbError("O CSV precisa das colunas numero, nome e cas.")
    found: list[tuple[int, str, str, str]] = []
    errors: list[str] = []
    for line, row in enumerate(rows, start=2):
        if not any(cell.strip() for cell in row):
            continue
        if len(row) != len(titles):
            errors.append(f"linha {line}: {len(row)} colunas em vez de {len(titles)}")
            continue
        number, name, cas = (
            " ".join(row[position[field]].split()) for field in ("number", "name", "cas")
        )
        found.append((line, number, name, cas))
    return _checked(found, errors)


def _checked(rows: list[tuple[int, str, str, str]], errors: list[str]) -> list[DcbEntry]:
    if len(rows) > MAX_ROWS:
        raise DcbError(f"Mais de {MAX_ROWS} linhas.")
    entries: list[DcbEntry] = []
    seen: dict[str, int] = {}
    for line, number, name, cas in rows:
        if not re.fullmatch(r"\d{1,5}", number):
            errors.append(f"linha {line}: número DCB inválido")
            continue
        number = number.zfill(5)
        if number in seen:
            errors.append(f"linha {line}: DCB {number} repetida (linha {seen[number]})")
        elif not normalize_text(name) or len(name) > 300 or "\ufffd" in name:
            errors.append(f"linha {line}: nome ausente, longo demais ou ilegível")
        elif not _NO_CAS.match(cas) and not valid_cas(cas):
            errors.append(f"linha {line}: CAS inválido")
        seen.setdefault(number, line)
        entries.append(DcbEntry(number, name, None if _NO_CAS.match(cas) else cas))
    if errors:
        shown = "; ".join(errors[:20])
        raise DcbError(f"{len(errors)} linha(s) com problema. Nada foi importado. {shown}")
    if not entries:
        raise DcbError("O arquivo não tem nenhuma substância.")
    return entries


class DcbRegistry:
    def __init__(self, db: Session) -> None:
        self.db = db

    def active(self) -> DcbReleaseModel | None:
        return self.db.scalar(select(DcbReleaseModel).where(DcbReleaseModel.status == "active"))

    def releases(self) -> list[DcbReleaseModel]:
        return list(self.db.scalars(select(DcbReleaseModel).order_by(DcbReleaseModel.staged_at)))

    def stage(
        self, raw: bytes, *, version: str, reference: str, artifact_name: str
    ) -> DcbReleaseModel:
        """Coloca o arquivo em conferência. Repetir o mesmo arquivo devolve o que já existe."""

        checksum = hashlib.sha256(raw).hexdigest()
        existing = self.db.scalar(
            select(DcbReleaseModel).where(DcbReleaseModel.sha256 == checksum)
        )
        if existing is not None:
            return existing
        if not version.strip() or not reference.strip():
            raise DcbError("Informe a versão e a referência oficial da lista.")
        reading = read_dcb(raw)
        entries = reading.entries
        release = DcbReleaseModel(
            version=version.strip()[:120],
            reference=reference.strip()[:500],
            artifact_name=artifact_name[:240],
            sha256=checksum,
            entry_count=len(entries),
            status="staged",
        )
        self.db.add(release)
        self.db.flush()
        self.db.execute(
            insert(DcbEntryModel),
            [
                {
                    "release_id": release.id,
                    "number": entry.number,
                    "name": entry.name,
                    "normalized_name": normalize_text(entry.name),
                    "base_name": without_salt(normalize_text(entry.name)),
                    "cas": entry.cas,
                }
                for entry in entries
            ],
        )
        self._audit(
            "dcb.staged",
            release,
            {
                "entries": len(entries),
                "cas_repaired": len(reading.repaired_cas),
                "cas_blank": len(reading.blank_cas),
            },
        )
        return release

    def diff(self, release: DcbReleaseModel) -> DcbDiff:
        current = self.active()
        old = self._entries(current.id) if current else {}
        new = self._entries(release.id)
        both = sorted(old.keys() & new.keys())
        return DcbDiff(
            added=tuple(f"{key} {new[key][0]}" for key in sorted(new.keys() - old.keys())),
            removed=tuple(f"{key} {old[key][0]}" for key in sorted(old.keys() - new.keys())),
            renamed=tuple(
                f"{key} {old[key][0]} → {new[key][0]}" for key in both if old[key][0] != new[key][0]
            ),
            cas_changed=tuple(
                f"{key} {old[key][1] or '-'} → {new[key][1] or '-'}"
                for key in both
                if old[key][1] != new[key][1]
            ),
            current_total=len(old),
        )

    def activate(self, release_id: str, *, accept_removals: bool = False) -> DcbReleaseModel:
        """Troca a lista em uso. Serve também para voltar a uma versão anterior."""

        release = self.db.get(DcbReleaseModel, release_id)
        if release is None:
            raise DcbError("Versão da lista não encontrada.")
        current = self.active()
        if current is not None and current.id == release.id:
            return release
        diff = self.diff(release)
        if diff.suspicious_removal and not accept_removals:
            raise DcbError(
                f"Esta lista remove {len(diff.removed)} de {diff.current_total} substâncias. "
                "Confira se o arquivo está completo antes de aceitar as remoções."
            )
        if current is not None:
            current.status = "superseded"
            # O índice único admite uma só lista ativa; a antiga sai antes de a nova entrar.
            self.db.flush()
        release.status = "active"
        release.activated_at = datetime.now(UTC)
        self.db.flush()
        self._audit(
            "dcb.activated",
            release,
            {
                "previous": current.id if current else None,
                "added": len(diff.added),
                "removed": len(diff.removed),
                "renamed": len(diff.renamed),
            },
        )
        return release

    def catalog_without_dcb(self) -> list[str]:
        """Princípios ativos do catálogo cujo nome não está na lista em uso."""

        current = self.active()
        if current is None:
            return []
        listed = select(DcbEntryModel.normalized_name).where(
            DcbEntryModel.release_id == current.id
        )
        return list(
            self.db.scalars(
                select(ActiveIngredientModel.dcb_name)
                .where(ActiveIngredientModel.normalized_name.not_in(listed))
                .order_by(ActiveIngredientModel.dcb_name)
            )
        )

    def _entries(self, release_id: str) -> dict[str, tuple[str, str | None]]:
        rows = self.db.execute(
            select(DcbEntryModel.number, DcbEntryModel.name, DcbEntryModel.cas).where(
                DcbEntryModel.release_id == release_id
            )
        )
        return {row.number: (row.name, row.cas) for row in rows}

    def _audit(self, action: str, release: DcbReleaseModel, details: dict) -> None:
        AuditService(self.db, auto_commit=False).record_action(
            user=None,
            action=action,
            resource_type="dcb_release",
            resource_id=release.id,
            details={"version": release.version, "sha256": release.sha256, **details},
        )


def find_dcb(db: Session, names: set[str]) -> str | None:
    """Número DCB, na lista em uso, de um destes nomes já normalizados."""

    return db.scalar(
        select(func.min(DcbEntryModel.number))
        .join(DcbReleaseModel, DcbReleaseModel.id == DcbEntryModel.release_id)
        .where(
            DcbReleaseModel.status == "active",
            or_(DcbEntryModel.normalized_name.in_(names), DcbEntryModel.base_name.in_(names)),
        )
    )
