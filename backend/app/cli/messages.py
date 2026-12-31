"""Envia o que está na caixa de saída de todas as organizações com portal.

    python -m app.cli.messages
    python -m app.cli.messages --every 60

Use o mesmo usuário do banco que a aplicação usa. Dois processos ao mesmo tempo não repetem envio:
cada um pula o que o outro está tratando. Hoje o único canal é o simulador, e nada sai da máquina.
"""

from __future__ import annotations

import argparse
import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import InstitutionModel
from app.database.session import SessionLocal
from app.database.tenancy import act_for_institution, declare
from app.domain.organization import Access, Module
from app.services.message_outbox import MessageOutbox
from app.services.organization_service import access_to, modules_of

logger = logging.getLogger("prescripta.messages")


def dispatch_all(db: Session) -> dict[str, dict[str, int]]:
    """Uma organização por transação: a falha de uma não segura as outras."""

    declare(db, platform="on")
    open_ones = [
        item.id
        for item in db.scalars(select(InstitutionModel).order_by(InstitutionModel.id))
        if access_to(item) is Access.FULL and Module.PORTAL in modules_of(item)
    ]
    declare(db, platform=None)
    results = {}
    for institution_id in open_ones:
        act_for_institution(db, institution_id)
        try:
            results[institution_id] = MessageOutbox(db, institution_id).dispatch()
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Envio interrompido em %s", institution_id)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--every", type=int, metavar="SEGUNDOS", help="Repete até ser parado.")
    options = parser.parse_args(argv)
    if options.every is not None and options.every < 10:
        parser.error("Use ao menos 10 segundos.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    while True:
        with SessionLocal() as db:
            for institution_id, counts in dispatch_all(db).items():
                if any(counts.values()):
                    logger.info("%s %s", institution_id, counts)
        if options.every is None:
            return 0
        time.sleep(options.every)


if __name__ == "__main__":
    raise SystemExit(main())
