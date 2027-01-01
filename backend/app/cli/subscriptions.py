"""Confere com o fornecedor as assinaturas de todas as organizações.

    python -m app.cli.subscriptions
    python -m app.cli.subscriptions --every 3600

Cobre o aviso que se perdeu e o que chegou com o fornecedor fora do ar. Repetir não muda nada.
"""

from __future__ import annotations

import argparse
import logging
import time

from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.database.tenancy import declare
from app.schemas.billing_schema import ReconciliationRead
from app.services.billing_providers import provider_name
from app.services.subscription_service import SubscriptionPlatform

logger = logging.getLogger("prescripta.subscriptions")


def check_all(db: Session) -> ReconciliationRead | None:
    if provider_name() == "off":
        return None
    declare(db, platform="on")
    result = SubscriptionPlatform(db, None).reconcile(db.commit)
    db.commit()
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--every", type=int, metavar="SEGUNDOS", help="Repete até ser parado.")
    options = parser.parse_args(argv)
    if options.every is not None and options.every < 60:
        parser.error("Use ao menos 60 segundos.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    while True:
        try:
            with SessionLocal() as db:
                result = check_all(db)
            if result is None:
                logger.info("A contratação pelo sistema não está ligada aqui.")
                return 0
            logger.info(
                "%s conferidas, %s mudaram, %s sem resposta",
                result.checked, result.changed, result.unavailable,
            )  # fmt: skip
        except Exception:
            if options.every is None:
                raise
            logger.exception("Conferência interrompida")
        if options.every is None:
            return 0
        time.sleep(options.every)


if __name__ == "__main__":
    raise SystemExit(main())
