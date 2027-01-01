"""Envia o que está nas caixas de saída: e-mails de conta e avisos do portal, de todas as clínicas.

    python -m app.cli.messages
    python -m app.cli.messages --every 60

Use o mesmo usuário do banco que a aplicação usa. Dois processos ao mesmo tempo não repetem envio:
cada um pula o que o outro está tratando. Sem `PRESCRIPTA_MAIL_URL`, nada sai da máquina.
"""

from __future__ import annotations

import argparse
import logging
import time
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import InstitutionModel
from app.database.session import SessionLocal
from app.database.tenancy import act_for_institution, declare
from app.domain.organization import Access
from app.services.account_mail import send_account_mail
from app.services.message_channels import mail_is_on
from app.services.message_outbox import MessageOutbox
from app.services.organization_service import access_to

logger = logging.getLogger("prescripta.messages")
# Uma organização com fila grande não faz as outras esperarem até o fim dela.
PER_ROUND = 200


def send_all(db: Session) -> dict[str, dict[str, int]]:
    """Uma organização por vez: a falha de uma não segura as outras."""

    declare(db, platform="on")
    access = {
        item.id: access_to(item)
        for item in db.scalars(select(InstitutionModel).order_by(InstitutionModel.id))
    }
    declare(db, platform=None)
    db.commit()
    results = {}
    for institution_id, allowed in access.items():
        if allowed is Access.CLOSED:
            continue
        act_for_institution(db, institution_id)
        counts: Counter[str] = Counter()
        try:
            # Conta primeiro: quem pediu uma senha nova está esperando agora.
            counts.update(send_account_mail(db, institution_id, db.commit, PER_ROUND))
            if allowed is Access.FULL:
                counts.update(MessageOutbox(db, institution_id).dispatch(db.commit))
                db.commit()
        except Exception:
            db.rollback()
            logger.exception("Envio interrompido em %s", institution_id)
        results[institution_id] = {name: count for name, count in counts.items() if count}
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--every", type=int, metavar="SEGUNDOS", help="Repete até ser parado.")
    options = parser.parse_args(argv)
    if options.every is not None and options.every < 10:
        parser.error("Use ao menos 10 segundos.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if not mail_is_on():
        logger.info("Sem PRESCRIPTA_MAIL_URL: nenhum e-mail sai desta máquina.")
    while True:
        with SessionLocal() as db:
            for institution_id, counts in send_all(db).items():
                if counts:
                    logger.info("%s %s", institution_id, counts)
        if options.every is None:
            return 0
        time.sleep(options.every)


if __name__ == "__main__":
    raise SystemExit(main())
