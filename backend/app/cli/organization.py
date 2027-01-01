"""Cria, exporta, recebe e apaga organizações com o usuário dono do banco.

    python -m app.cli.organization create central --name "Clínica Central" \\
        --admin-name "Nome" --admin-email pessoa@exemplo.org
    python -m app.cli.organization export central --output central.zip
    python -m app.cli.organization export central --transfer --output - | gpg -c -o central.gpg
    gpg -d central.gpg | python -m app.cli.organization import -
    python -m app.cli.organization purge central --confirm central
    python -m app.cli.organization reset-mfa pessoa@exemplo.org --confirm pessoa@exemplo.org
    python -m app.cli.organization new-password pessoa@exemplo.org --confirm pessoa@exemplo.org

`create` imprime o código do convite uma única vez: é assim que nasce a primeira conta de uma
instalação nova. `purge` só funciona depois do pedido de exclusão e do prazo de espera.
`reset-mfa` atende quem perdeu o aparelho e os códigos e trabalha em mais de uma organização:
confirme antes, por outro canal, que é a própria pessoa. `new-password` serve a quem a perdeu ou
chegou em uma transferência, e pede uma senha provisória. A pessoa troca depois. A
transferência leva o prontuário inteiro, com o texto restrito: ela só sai para outro comando, nunca
para um arquivo aberto.
"""

from __future__ import annotations

import argparse
import getpass
import io
import os
import stat
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.database.models import UserModel
from app.database.session import SessionLocal
from app.database.tenancy import acting_for
from app.domain.country import Country
from app.domain.organization import PLANS, OrganizationError, OrganizationKind
from app.repositories.user_repository import UserRepository
from app.services.account_security import AccountSecurityService
from app.services.audit_service import AuditService
from app.services.identity_provider import LinkedLogins
from app.services.organization_archive import purge, write_export
from app.services.organization_service import OrganizationService, create_organization
from app.services.organization_transfer import receive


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
    export.add_argument("--transfer", action="store_true", help="Para outra instalação.")
    arrive = commands.add_parser("import")
    arrive.add_argument("source", type=Path, help="Arquivo de transferência, ou - para a entrada.")
    remove = commands.add_parser("purge")
    remove.add_argument("id")
    remove.add_argument("--confirm", required=True, help="Repita o identificador.")
    reset = commands.add_parser("reset-mfa")
    reset.add_argument("email")
    reset.add_argument("--confirm", required=True, help="Repita o e-mail.")
    password = commands.add_parser("new-password")
    password.add_argument("email")
    password.add_argument("--confirm", required=True, help="Repita o e-mail.")
    return parser


def _is_open(output: TextIO) -> bool:
    """Tela ou arquivo comum. Só um outro programa, que cifra, pode receber."""

    return output.isatty() or stat.S_ISREG(os.fstat(output.fileno()).st_mode)


def _one_moment(db: Session) -> None:
    """A clínica continua trabalhando: sem isto, um registro novo citaria um paciente que já ficou
    de fora do arquivo."""

    if db.get_bind().dialect.name == "postgresql" and not db.in_transaction():
        db.connection(execution_options={"isolation_level": "REPEATABLE READ"})


def _reset_second_factor(db: Session, person: UserModel) -> None:
    AccountSecurityService(db).remove_second_factor(person)


def _for_person(
    db: Session, email: str, action: str, change: Callable[[Session, UserModel], None]
) -> int:
    """Vale para a pessoa e fica na auditoria de cada organização dela."""

    users = UserRepository(db)
    identity = users.identity(email)
    members = users.memberships(identity) if identity else []
    if not members:
        raise OrganizationError("identity_not_found", "Não há conta com este e-mail.")
    change(db, members[0])
    for member in members:
        with acting_for(db, member.institution_id):
            AuditService(db).record_action(
                user=None,
                action=action,
                resource_type="user",
                resource_id=str(member.id),
                details={"origin": "server"},
            )
    return len(members)


def _typed_password() -> str:
    """Sem eco e sem argumento: não fica na tela, no histórico nem no registro do terminal."""

    if not sys.stdin.isatty():
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Senha provisória, de 8 a 128 caracteres: ")
        if getpass.getpass("Repita: ") != password:
            raise OrganizationError("password_mismatch", "As senhas não são iguais.")
    if not 8 <= len(password) <= 128:
        raise OrganizationError("password_length", "Use de 8 a 128 caracteres.")
    return password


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
            _invitation, token = organization.invite_administrator(name=args.name, email=args.email)
        db.commit()
        print(f"Convite da administração de {args.id}, válido por 7 dias:")
        print(token)
    elif args.command == "export":
        _one_moment(db)
        if args.transfer:
            if str(args.output) != "-" or _is_open(sys.stdout):
                raise OrganizationError(
                    "transfer_open",
                    "A transferência leva o prontuário inteiro. Use `--output -` e passe a saída "
                    "direto para um programa que cifra.",
                )
            manifest = write_export(db, args.id, sys.stdout.buffer, transfer=True)
        else:
            # `x` não sobrescreve um arquivo existente.
            with args.output.open("xb") as target:
                manifest = write_export(db, args.id, target)
        total = sum(entry["records"] for entry in manifest["entries"])
        print(f"{total} registros exportados.", file=sys.stderr if args.transfer else sys.stdout)
    elif args.command == "import":
        # Da entrada padrão fica em memória: não sobra cópia aberta no disco.
        opened = str(args.source) == "-"
        content = sys.stdin.buffer.read() if opened else args.source.read_bytes()
        result = receive(db, io.BytesIO(content))
        db.commit()
        print(f"{result['records']} registros recebidos em {result['organization']}.")
        print(f"{result['released_references']} referências a pessoas de fora ficaram sem autoria.")
        if result["documents_to_type_again"]:
            print(
                "Os documentos dos pacientes não serão reconhecidos, porque a chave desta "
                "instalação é outra. Digite cada um de novo no cadastro."
            )
        print(f"{result['people']} pessoas sem senha. Para cada uma: new-password E-MAIL.")
    elif args.command in {"reset-mfa", "new-password"}:
        if args.confirm != args.email:
            raise OrganizationError("confirmation", "O e-mail repetido não confere.")
        if args.command == "reset-mfa":
            count = _for_person(db, args.email, "user.mfa_reset", _reset_second_factor)
            done = "Segundo fator removido e sessões encerradas"
        else:
            password = _typed_password()

            def change(session: Session, person: UserModel) -> None:
                person.identity.hashed_password = hash_password(password)
                person.identity.password_set_by_other = True
                AccountSecurityService(session).end_sessions(person)
                LinkedLogins(session).remove(person)

            count = _for_person(db, args.email, "user.password_reset", change)
            done = "Senha provisória gravada e sessões encerradas"
        db.commit()
        print(f"{done} em {count} organização(ões).")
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
