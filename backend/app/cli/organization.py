"""Cria, exporta e apaga organizações com o usuário dono do banco.

    python -m app.cli.organization create central --name "Clínica Central" \\
        --admin-name "Nome" --admin-email pessoa@exemplo.org
    python -m app.cli.organization export central --output central.zip
    python -m app.cli.organization purge central --confirm central
    python -m app.cli.organization reset-mfa pessoa@exemplo.org --confirm pessoa@exemplo.org

`create` imprime o código do convite uma única vez: é assim que nasce a primeira conta de uma
instalação nova. `purge` só funciona depois do pedido de exclusão e do prazo de espera.
`reset-mfa` atende quem perdeu o aparelho e os códigos e trabalha em mais de uma organização:
confirme antes, por outro canal, que é a própria pessoa.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.database.tenancy import acting_for
from app.domain.country import Country
from app.domain.organization import PLANS, OrganizationError, OrganizationKind
from app.repositories.user_repository import UserRepository
from app.services.account_security import AccountSecurityService
from app.services.audit_service import AuditService
from app.services.organization_archive import purge, write_export
from app.services.organization_service import OrganizationService, create_organization


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("id")
    create.add_argument("--name", required=True)
    create.add_argument("--kind", default="multiprofessional", choices=list(OrganizationKind))
    create.add_argument("--plan", default="complete", choices=list(PLANS))
    create.add_argument("--country", default="BR", choices=[item.value for item in Country])
    create.add_argument("--admin-name", required=True)
    create.add_argument("--admin-email", required=True)
    invite = commands.add_parser("invite-admin")
    invite.add_argument("id")
    invite.add_argument("--name", required=True)
    invite.add_argument("--email", required=True)
    invite.add_argument("--confirm", required=True, help="Repita o identificador.")
    export = commands.add_parser("export")
    export.add_argument("id")
    export.add_argument("--output", type=Path, required=True)
    remove = commands.add_parser("purge")
    remove.add_argument("id")
    remove.add_argument("--confirm", required=True, help="Repita o identificador.")
    reset = commands.add_parser("reset-mfa")
    reset.add_argument("email")
    reset.add_argument("--confirm", required=True, help="Repita o e-mail.")
    return parser


def _reset_second_factor(db: Session, email: str) -> int:
    users = UserRepository(db)
    identity = users.identity(email)
    members = users.memberships(identity) if identity else []
    if not members:
        raise OrganizationError("identity_not_found", "Não há conta com este e-mail.")
    AccountSecurityService(db).remove_second_factor(members[0])
    for member in members:
        with acting_for(db, member.institution_id):
            AuditService(db).record_action(
                user=None,
                action="user.mfa_reset",
                resource_type="user",
                resource_id=str(member.id),
                details={"origin": "server"},
            )
    return len(members)


def run(args: argparse.Namespace, db: Session) -> int:
    if args.command == "create":
        _institution, _invitation, token = create_organization(
            db,
            id=args.id,
            name=args.name,
            kind=args.kind,
            plan=args.plan,
            country=args.country,
            admin_name=args.admin_name,
            admin_email=args.admin_email,
            actor=None,
        )
        db.commit()
        print(f"Organização {args.id} criada. Convite da administração, válido por 7 dias:")
        print(token)
        print("Abra na interface o endereço /invite# seguido desse código.")
    elif args.command == "invite-admin":
        if args.confirm != args.id:
            raise OrganizationError("confirmation", "O identificador repetido não confere.")
        organization = OrganizationService(db, args.id)
        organization.get()
        with acting_for(db, args.id):
            _invitation, token = organization.invite_administrator(
                name=args.name, email=args.email
            )
        db.commit()
        print(f"Convite da administração de {args.id}, válido por 7 dias:")
        print(token)
    elif args.command == "export":
        # `x` não sobrescreve um arquivo existente.
        with args.output.open("xb") as target:
            manifest = write_export(db, args.id, target)
        print(f"{sum(entry['records'] for entry in manifest['entries'])} registros exportados.")
    elif args.command == "reset-mfa":
        if args.confirm != args.email:
            raise OrganizationError("confirmation", "O e-mail repetido não confere.")
        count = _reset_second_factor(db, args.email)
        db.commit()
        print(f"Segundo fator removido e sessões encerradas em {count} organização(ões).")
    else:
        if args.confirm != args.id:
            raise OrganizationError("confirmation", "O identificador repetido não confere.")
        removed = purge(db, args.id)
        db.commit()
        print(f"{sum(removed.values())} registros apagados.")
    return 0


def main(argv: list[str] | None = None, db: Session | None = None) -> int:
    args = _parser().parse_args(argv)
    session = db or SessionLocal()
    try:
        return run(args, session)
    except (OrganizationError, FileExistsError) as exc:
        session.rollback()
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    finally:
        if db is None:
            session.close()


if __name__ == "__main__":
    raise SystemExit(main())
