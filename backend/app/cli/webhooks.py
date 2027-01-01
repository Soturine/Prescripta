"""Envia aos sistemas conectados os avisos que estão na fila.

    python -m app.cli.webhooks
    python -m app.cli.webhooks --every 60

Só sai para os endereços de PRESCRIPTA_WEBHOOK_HOSTS. Use o mesmo usuário do banco que a aplicação
usa. Dois processos ao mesmo tempo não repetem envio: cada um pula o que o outro está tratando.
"""

from __future__ import annotations

import argparse
import logging
import time
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.models import InstitutionModel
from app.database.session import SessionLocal
from app.database.tenancy import act_for_institution, declare
from app.domain.organization import Access
from app.services.organization_service import access_to
from app.services.webhook_service import Notice, WebhookSender, post

logger = logging.getLogger("prescripta.webhooks")
# Uma organização com fila grande não faz as outras esperarem até o fim dela.
PER_ROUND = 200


def send_all(db: Session) -> dict[str, dict[str, int]]:
    """Cada aviso é confirmado sozinho: a resposta de um sistema não desfaz a de outro."""

    if not settings.webhook_hosts:
        return {}
    declare(db, platform="on")
    open_ones = [
        item.id
        for item in db.scalars(select(InstitutionModel).order_by(InstitutionModel.id))
        if access_to(item) is not Access.CLOSED
    ]
    declare(db, platform=None)
    db.commit()
    results = {}
    for institution_id in open_ones:
        counts: Counter[str] = Counter()
        try:
            sender = WebhookSender(db, institution_id)
            act_for_institution(db, institution_id)
            sender.forget_old()
            db.commit()
            for _ in range(PER_ROUND):
                act_for_institution(db, institution_id)
                step = sender.claim()
                db.commit()
                if step is None:
                    break
                if isinstance(step, Notice):
                    answer = _send(step)
                    act_for_institution(db, institution_id)
                    step = sender.settle(step, *answer)
                    db.commit()
                counts[step] += 1
        except Exception:
            db.rollback()
            logger.exception("Envio interrompido em %s", institution_id)
        results[institution_id] = dict(counts)
    return results


def _send(notice: Notice) -> tuple[int | None, str | None]:
    """Uma resposta que ninguém previu conta como falha deste aviso e não para os outros."""

    try:
        return post(notice)
    except Exception:
        logger.exception("Falha inesperada ao enviar %s", notice.message_id)
        return None, "unreachable"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--every", type=int, metavar="SEGUNDOS", help="Repete até ser parado.")
    options = parser.parse_args(argv)
    if options.every is not None and options.every < 10:
        parser.error("Use ao menos 10 segundos.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if not settings.webhook_hosts:
        logger.info("Nenhum endereço em PRESCRIPTA_WEBHOOK_HOSTS. Nada será enviado.")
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
