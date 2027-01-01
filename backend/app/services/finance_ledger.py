"""O livro da organização: única porta de entrada de lançamento.

Toda gravação começa travando a linha de configuração. Isso põe as gravações financeiras da mesma
organização em fila: saldo, numeração e fechamento são sempre conferidos com o dado mais novo.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.finance_models import (
    FinanceBillModel,
    FinanceChargeModel,
    FinanceEntryModel,
    FinancePostingModel,
    FinancePriceModel,
    FinanceSettingsModel,
    FinanceStatementLineModel,
)
from app.database.models import PatientModel, UserModel
from app.domain.country import profile_of
from app.domain.finance import (
    Account,
    EntryKind,
    FinanceError,
    Method,
    check_card_data,
    check_open,
    check_part,
    postings_for,
    reverse,
)
from app.services.audit_service import AuditService

EXPONENTS = {"CLP": 0, "PYG": 0}
# Tipos que se desfazem inteiros. Recebimento usa estorno, que pode ser parcial.
UNDOABLE = frozenset({EntryKind.ADJUSTMENT, EntryKind.CREDIT_USE, EntryKind.PAYMENT})


def not_found() -> FinanceError:
    return FinanceError("not_found", "Item financeiro não encontrado.")


class Ledger:
    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.institution_id = user.institution_id

    # Configuração -------------------------------------------------------------------------

    def settings(self) -> FinanceSettingsModel:
        return self.db.get(FinanceSettingsModel, self.institution_id) or FinanceSettingsModel(
            institution_id=self.institution_id,
            currency=profile_of(self.user.institution.country).currency,
            last_number=0,
            closed_through=None,
        )

    def lock(self) -> FinanceSettingsModel:
        statement = (
            select(FinanceSettingsModel)
            .where(FinanceSettingsModel.institution_id == self.institution_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        settings = self.db.scalar(statement)
        if settings is None:
            try:
                with self.db.begin_nested():
                    self.db.add(self.settings())
                    self.db.flush()
            except IntegrityError:
                pass  # Outro pedido criou primeiro.
            settings = self.db.scalars(statement).one()
        return settings

    def has_entries(self) -> bool:
        return (
            self.db.scalar(
                select(FinanceEntryModel.id)
                .where(FinanceEntryModel.institution_id == self.institution_id)
                .limit(1)
            )
            is not None
        )

    def choose_currency(self, currency: str) -> FinanceSettingsModel:
        settings = self.lock()
        if currency == settings.currency:
            return settings
        if self.has_entries():
            raise FinanceError("currency_locked", "Já há lançamentos. A moeda não muda mais.")
        # Um valor guardado não sabe a própria moeda: 150,00 reais virariam 150,00 euros.
        for model in (FinancePriceModel, FinanceStatementLineModel):
            self.db.execute(delete(model).where(model.institution_id == self.institution_id))
        settings.currency = currency
        self.audit("finance.settings.changed", "finance_settings", self.institution_id)
        return settings

    def next_number(self, settings: FinanceSettingsModel) -> int:
        settings.last_number += 1
        return settings.last_number

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.user.institution.timezone)).date()

    def day(self, value: date | None) -> date:
        """A data do fato, conferida contra o fechamento. Chame depois de `lock`."""

        today = self.today()
        value = value or today
        check_open(value, self.settings().closed_through, today=today)
        return value

    # Lançamentos --------------------------------------------------------------------------

    def replay(self, key: str | None, request: str) -> tuple[str, FinanceEntryModel | None]:
        """Pedido repetido devolve o primeiro resultado. A chave não serve para outro pedido."""

        digest = hashlib.sha256(request.encode()).hexdigest()
        if not key:
            return digest, None
        previous = self.db.scalar(
            select(FinanceEntryModel).where(
                FinanceEntryModel.institution_id == self.institution_id,
                FinanceEntryModel.idempotency_key == key,
            )
        )
        if previous is not None and previous.request_sha256 != digest:
            raise FinanceError(
                "idempotency_key_reused", "Esta chave já foi usada em outro pedido."
            )
        return digest, previous

    def post(
        self,
        kind: EntryKind,
        amount: int,
        occurred_on: date,
        *,
        charge: FinanceChargeModel | None = None,
        bill: FinanceBillModel | None = None,
        patient_id: int | None = None,
        reverses: FinanceEntryModel | None = None,
        undo: bool = False,
        method: Method | str | None = None,
        reference: str | None = None,
        reason: str | None = None,
        receipt_number: int | None = None,
        key: str | None = None,
        digest: str | None = None,
    ) -> FinanceEntryModel:
        for text in (reference, reason):
            check_card_data(text)
        postings = postings_for(kind, amount)
        entry = FinanceEntryModel(
            institution_id=self.institution_id,
            kind=kind.value,
            amount=amount,
            occurred_on=occurred_on,
            charge_id=charge.id if charge else None,
            bill_id=bill.id if bill else None,
            patient_id=patient_id,
            reverses_id=reverses.id if reverses else None,
            method=str(method) if method else None,
            reference=reference or None,
            reason=reason,
            receipt_number=receipt_number,
            idempotency_key=key,
            request_sha256=digest if key else None,
            created_by_user_id=self.user.id,
            postings=[
                FinancePostingModel(account=account.value, amount=value)
                for account, value in (reverse(postings) if undo else postings).items()
            ],
        )
        self.db.add(entry)
        self.db.flush()
        self.audit(f"finance.{kind}.{'undone' if undo else 'posted'}", "finance_entry", entry.id)
        return entry

    def entry(self, entry_id: int) -> FinanceEntryModel:
        found = self.db.scalar(
            select(FinanceEntryModel).where(
                FinanceEntryModel.id == entry_id,
                FinanceEntryModel.institution_id == self.institution_id,
            )
        )
        if found is None:
            raise not_found()
        return found

    def returned(self, entry: FinanceEntryModel) -> int:
        """Quanto deste lançamento já voltou."""

        return self.db.scalar(
            select(func.coalesce(func.sum(FinanceEntryModel.amount), 0)).where(
                FinanceEntryModel.reverses_id == entry.id
            )
        )

    def undo(self, entry_id: int, reason: str) -> FinanceEntryModel:
        self.lock()
        entry = self.entry(entry_id)
        kind = EntryKind(entry.kind)
        if kind not in UNDOABLE or entry.reverses_id is not None:
            raise FinanceError("cannot_undo", "Este lançamento não se desfaz por aqui.")
        if self.returned(entry):
            raise FinanceError("already_undone", "Este lançamento já foi desfeito.")
        day = self.day(None)
        owner = self.bill(entry.bill_id) if entry.bill_id else self.charge(entry.charge_id)
        owner.settled -= entry.amount
        return self.post(
            kind, entry.amount, day, undo=True, reverses=entry, reason=reason,
            charge=owner if entry.charge_id else None, bill=owner if entry.bill_id else None,
            patient_id=entry.patient_id, method=entry.method,
        )  # fmt: skip

    # Donos do saldo -----------------------------------------------------------------------

    def charge(self, charge_id: int | None) -> FinanceChargeModel:
        return self.fresh(FinanceChargeModel, charge_id)

    def bill(self, bill_id: int | None) -> FinanceBillModel:
        return self.fresh(FinanceBillModel, bill_id)

    def fresh(self, model, item_id: int | None):
        """Relido depois da trava: o que estava na sessão pode ser de antes dela."""

        found = self.db.scalar(
            select(model)
            .where(model.id == item_id, model.institution_id == self.institution_id)
            .execution_options(populate_existing=True)
        )
        if found is None:
            raise not_found()
        return found

    def settle(self, owner: FinanceChargeModel | FinanceBillModel, amount: int) -> None:
        if owner.cancelled_at is not None:
            raise FinanceError("cancelled", "Isto já foi cancelado.")
        check_part(amount, left=owner.total - owner.settled)
        owner.settled += amount

    def patient(self, patient_id: int) -> PatientModel:
        found = self.db.scalar(
            select(PatientModel).where(
                PatientModel.id == patient_id,
                PatientModel.institution_id == self.institution_id,
            )
        )
        if found is None:
            raise FinanceError("patient_not_found", "Paciente não encontrado.")
        return found

    def credit_of(self, patient_id: int) -> int:
        """O crédito não fica guardado em lugar nenhum além do livro."""

        return -self.db.scalar(
            select(func.coalesce(func.sum(FinancePostingModel.amount), 0))
            .join(FinancePostingModel.entry)
            .where(
                FinanceEntryModel.institution_id == self.institution_id,
                FinanceEntryModel.patient_id == patient_id,
                FinancePostingModel.account == Account.PATIENT_CREDIT,
            )
        )

    def spend_credit(self, patient_id: int, amount: int, day: date) -> None:
        """O crédito precisa existir naquele dia e continuar cobrindo o que veio depois."""

        moved = self.db.execute(
            select(FinanceEntryModel.occurred_on, -func.sum(FinancePostingModel.amount))
            .join(FinancePostingModel.entry)
            .where(
                FinanceEntryModel.institution_id == self.institution_id,
                FinanceEntryModel.patient_id == patient_id,
                FinancePostingModel.account == Account.PATIENT_CREDIT,
            )
            .group_by(FinanceEntryModel.occurred_on)
            .order_by(FinanceEntryModel.occurred_on)
        ).all()
        held = sum(value for when, value in moved if when <= day)
        lowest = held
        for when, value in moved:
            if when > day:
                held += value
                lowest = min(lowest, held)
        if amount > lowest:
            raise FinanceError("no_credit", "O paciente não tinha esse crédito nesta data.")

    # Conferência --------------------------------------------------------------------------

    def fingerprint(self, through: date) -> tuple[int, str]:
        """Resumo do livro até a data. Qualquer linha mudada ou apagada muda o resultado."""

        digest, count = hashlib.sha256(), 0
        for entry in self.db.scalars(
            select(FinanceEntryModel)
            .where(
                FinanceEntryModel.institution_id == self.institution_id,
                FinanceEntryModel.occurred_on <= through,
            )
            .order_by(FinanceEntryModel.id)
            .execution_options(yield_per=500)
        ):
            count += 1
            digest.update(json.dumps(_facts(entry), separators=(",", ":")).encode() + b"\n")
        return count, digest.hexdigest()

    def problems(self) -> Iterable[tuple[str, int]]:
        """O saldo guardado em cada cobrança e conta é igual ao que o livro diz?"""

        mine = FinanceEntryModel.institution_id == self.institution_id
        total = func.sum(FinancePostingModel.amount)
        for (entry_id,) in self.db.execute(
            select(FinanceEntryModel.id)
            .outerjoin(FinanceEntryModel.postings)
            .where(mine)
            .group_by(FinanceEntryModel.id)
            .having(
                (func.coalesce(total, 0) != 0)
                | (func.count(FinancePostingModel.id) != 2)
                | (func.max(FinancePostingModel.amount) != FinanceEntryModel.amount)
            )
        ):
            yield "unbalanced_entry", entry_id
        for name, model, column, account, sign in (
            ("charge_differs", FinanceChargeModel, FinanceEntryModel.charge_id,
             Account.RECEIVABLE, 1),
            ("bill_differs", FinanceBillModel, FinanceEntryModel.bill_id, Account.PAYABLE, -1),
        ):  # fmt: skip
            left = (
                select(column.label("owner"), total.label("left"))
                .join(FinanceEntryModel.postings)
                .where(mine, FinancePostingModel.account == account)
                .group_by(column)
                .subquery()
            )
            for item in self.db.execute(
                select(model.id, model.total, model.settled, model.cancelled_at, left.c.left)
                .outerjoin(left, left.c.owner == model.id)
                .where(model.institution_id == self.institution_id)
            ):
                expected = 0 if item.cancelled_at else item.total - item.settled
                if sign * (item.left or 0) != expected:
                    yield name, item.id

    def audit(self, action: str, resource: str, resource_id: object) -> None:
        """A auditoria diz quem fez o quê. Valor, nome e referência ficam só no financeiro."""

        AuditService(self.db).record_action(
            user=self.user,
            action=action,
            resource_type=resource,
            resource_id=str(resource_id),
            details={},
        )


def _facts(entry: FinanceEntryModel) -> list[object]:
    return [
        entry.id, entry.kind, entry.amount, entry.occurred_on.isoformat(), entry.charge_id,
        entry.bill_id, entry.patient_id, entry.reverses_id, entry.method, entry.reference,
        entry.reason, entry.receipt_number, entry.created_by_user_id,
        [[posting.account, posting.amount] for posting in entry.postings],
    ]  # fmt: skip


def now() -> datetime:
    return datetime.now(UTC)
