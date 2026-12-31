"""Importação da lista DCB pelo operador: python -m app.cli.dcb --help

Fica na linha de comando de propósito: a lista vale para todas as instituições da instalação, e quem
já administra o servidor é quem deve trocá-la.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.database.models import DcbReleaseModel
from app.database.session import SessionLocal
from app.services.dcb_registry import DcbError, DcbRegistry, read_dcb


def _show(title: str, items: tuple[str, ...] | list[str], limit: int = 10) -> None:
    print(f"{title}: {len(items)}")
    for item in items[:limit]:
        print(f"  {item}")
    if len(items) > limit:
        print(f"  … e mais {len(items) - limit}")


def _import(registry: DcbRegistry, args: argparse.Namespace) -> bool:
    raw = args.file.read_bytes()
    reading = read_dcb(raw)
    release = registry.stage(
        raw,
        version=args.version,
        reference=args.reference,
        artifact_name=args.file.name,
    )
    diff = registry.diff(release)
    print(f"{release.id}  {release.version}  {release.entry_count} substâncias  {release.status}")
    print(f"sha256 {release.sha256}")
    _show("CAS recuperados", reading.repaired_cas)
    _show("CAS em branco", reading.blank_cas, limit=len(reading.blank_cas))
    _show("Novas", diff.added)
    _show("Removidas", diff.removed)
    _show("Com outro nome", diff.renamed)
    _show("Com outro CAS", diff.cas_changed)
    if args.dry_run:
        print("Simulação: nada foi gravado.")
        return False
    print(f"Em conferência. Para usar: python -m app.cli.dcb activate {release.id}")
    return True


def _activate(registry: DcbRegistry, args: argparse.Namespace) -> bool:
    release = registry.activate(args.release, accept_removals=args.accept_removals)
    print(f"Em uso: {release.version} ({release.entry_count} substâncias).")
    _show("Princípios ativos do catálogo fora da lista", registry.catalog_without_dcb())
    return True


def _status(registry: DcbRegistry, _args: argparse.Namespace) -> bool:
    for release in registry.releases():
        print(f"{release.id}  {release.status:<10}  {release.version}  {release.entry_count}")
    return False


def main(argv: list[str] | None = None, db: Session | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli.dcb")
    commands = parser.add_subparsers(dest="command", required=True)
    load = commands.add_parser("import", help="lê a planilha, compara e deixa em conferência")
    load.add_argument("file", type=Path)
    load.add_argument("--version", required=True, help="ex.: IN 473/2026")
    load.add_argument("--reference", required=True, help="endereço ou ato oficial")
    load.add_argument("--dry-run", action="store_true")
    load.set_defaults(run=_import)
    use = commands.add_parser("activate", help="passa a usar uma versão, nova ou anterior")
    use.add_argument("release")
    use.add_argument("--accept-removals", action="store_true")
    use.set_defaults(run=_activate)
    commands.add_parser("status", help="lista as versões").set_defaults(run=_status)
    args = parser.parse_args(argv)
    session = db or SessionLocal()
    try:
        if not inspect(session.connection()).has_table(DcbReleaseModel.__tablename__):
            raise DcbError(
                "O banco ainda não foi criado. Abra o Prescripta uma vez, ou rode a migração, "
                "e repita o comando."
            )
        keep = args.run(DcbRegistry(session), args)
        session.commit() if keep else session.rollback()
        return 0
    except (DcbError, OSError) as exc:
        session.rollback()
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    finally:
        if db is None:
            session.close()


if __name__ == "__main__":
    raise SystemExit(main())
