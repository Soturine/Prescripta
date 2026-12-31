"""O que a clínica deve: despesas e o repasse de quem atendeu."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.clinic_models import ClinicAppointmentModel
from app.database.finance_models import (
    FinanceBillModel,
    FinanceChargeLineModel,
    FinanceChargeModel,
    FinanceEntryModel,
    FinancePackageModel,
    FinancePackageUseModel,
    FinancePayoutItemModel,
    FinancePayoutRuleModel,
)
from app.database.models import UserModel
from app.domain.clinic import AppointmentStatus
from app.domain.finance import (
    EntryKind,
    FinanceError,
    check_amount,
    check_card_data,
    share_of,
    split,
    state_of,
)
from app.domain.user import Capability
from app.schemas.finance_schema import (
    BillCreate,
    BillRead,
    FinancePractitioner,
    PayoutCreate,
    PayoutItemRead,
    PayoutPreview,
    PayoutRuleRead,
    PayoutRuleWrite,
    Settlement,
)
from app.services.finance_ledger import Ledger, now
from app.services.finance_receivables import Receivables, local_day, read_entries


@dataclass(frozen=True)
class Attended:
    """Uma sessão atendida e o que a clínica recebeu por ela."""

    line: FinanceChargeLineModel
    use_id: int | None
    appointment: ClinicAppointmentModel
    base: int


class Payables:
    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.ledger = Ledger(db, user)
        self.institution_id = user.institution_id

    # Despesas -----------------------------------------------------------------------------

    def create(self, payload: BillCreate, key: str | None) -> FinanceBillModel:
        self.ledger.lock()
        digest, previous = self.ledger.replay(key, f"bill {payload.model_dump_json()}")
        if previous is not None:
            return self.ledger.bill(previous.bill_id)
        for text in (payload.payee_name, payload.description):
            check_card_data(text)
        bill = self._issue(
            kind="expense", payee_name=payload.payee_name, category=payload.category,
            description=payload.description, total=payload.amount, due_on=payload.due_on,
            issued_on=self.ledger.day(payload.issued_on),
        )  # fmt: skip
        self._enter(bill, key, digest)
        return bill

    def _issue(self, **values: object) -> FinanceBillModel:
        bill = FinanceBillModel(
            institution_id=self.institution_id,
            settled=0,
            created_by_user_id=self.user.id,
            **values,
        )
        if bill.due_on < bill.issued_on:
            raise FinanceError("due_before_issue", "O vencimento não pode ser antes da emissão.")
        self.db.add(bill)
        self.db.flush()
        return bill

    def _enter(self, bill: FinanceBillModel, key: str | None, digest: str) -> None:
        self.ledger.post(
            EntryKind.BILL, bill.total, bill.issued_on, bill=bill, key=key, digest=digest
        )

    def pay(self, bill_id: int, payload: Settlement, key: str | None) -> FinanceBillModel:
        self.ledger.lock()
        request = f"payment {bill_id} {payload.model_dump_json()}"
        digest, previous = self.ledger.replay(key, request)
        bill = self.ledger.bill(bill_id)
        if previous is None:
            day = self.ledger.day(payload.occurred_on)
            self.ledger.settle(bill, payload.amount)
            self.ledger.post(
                EntryKind.PAYMENT, payload.amount, day, bill=bill, method=payload.method,
                reference=payload.reference, key=key, digest=digest,
            )  # fmt: skip
        return bill

    def cancel(self, bill_id: int, reason: str) -> FinanceBillModel:
        """Repasse cancelado devolve os atendimentos para o próximo repasse."""

        self.ledger.lock()
        bill = self.ledger.bill(bill_id)
        if bill.cancelled_at is not None:
            raise FinanceError("cancelled", "Isto já foi cancelado.")
        if bill.settled:
            raise FinanceError(
                "has_settlements", "Estorne ou desfaça o que já foi baixado antes de cancelar."
            )
        day = self.ledger.day(None)
        issue = self.db.scalars(
            select(FinanceEntryModel).where(
                FinanceEntryModel.bill_id == bill.id, FinanceEntryModel.kind == EntryKind.BILL
            )
        ).one()
        bill.cancelled_at = now()
        self.ledger.post(
            EntryKind.BILL, bill.total, day, bill=bill, undo=True, reverses=issue, reason=reason
        )
        return bill

    def listing(self, *, kind: str | None, state: str | None):
        model, today = FinanceBillModel, self.ledger.today()
        statement = select(model).where(model.institution_id == self.institution_id)
        if kind:
            statement = statement.where(model.kind == kind)
        live, owing = model.cancelled_at.is_(None), model.settled < model.total
        if state:
            statement = statement.where(
                *{
                    "cancelled": (model.cancelled_at.is_not(None),),
                    "paid": (live, model.settled == model.total),
                    "overdue": (live, owing, model.due_on < today),
                    "partial": (live, owing, model.due_on >= today, model.settled > 0),
                    "open": (live, owing, model.due_on >= today, model.settled == 0),
                }[state]
            )
        return statement.order_by(model.due_on.desc(), model.id.desc())

    def summary(self, bill: FinanceBillModel) -> BillRead:
        return BillRead(
            id=bill.id,
            kind=bill.kind,
            payee_name=bill.payee_name,
            category=bill.category,
            description=bill.description,
            total=bill.total,
            left=0 if bill.cancelled_at else bill.total - bill.settled,
            state=state_of(
                bill.total, bill.settled, bill.due_on,
                cancelled=bill.cancelled_at is not None, today=self.ledger.today(),
            ),
            issued_on=bill.issued_on,
            due_on=bill.due_on,
        )  # fmt: skip

    def read(self, bill: FinanceBillModel) -> BillRead:
        view = self.summary(bill)
        view.entries = read_entries(self.db, FinanceEntryModel.bill_id == bill.id)
        if bill.kind == "payout":
            items = self.db.scalars(
                select(FinancePayoutItemModel)
                .where(FinancePayoutItemModel.bill_id == bill.id)
                .order_by(FinancePayoutItemModel.id)
            ).all()
            uses = {
                use.id: use.appointment
                for use in self.db.scalars(
                    select(FinancePackageUseModel).where(
                        FinancePackageUseModel.id.in_([item.use_id for item in items])
                    )
                )
            }
            view.items = [
                self._item(item, uses.get(item.use_id) or item.line.appointment) for item in items
            ]
        return view

    @staticmethod
    def _item(
        item: FinancePayoutItemModel, appointment: ClinicAppointmentModel
    ) -> PayoutItemRead:
        return PayoutItemRead(
            line_id=item.line_id,
            use_id=item.use_id,
            starts_at=appointment.starts_at,
            service_name=appointment.service.name,
            patient_name=appointment.patient.name,
            base_amount=item.base_amount,
            percent=item.percent,
            amount=item.amount,
        )

    # Repasse ------------------------------------------------------------------------------

    def practitioner(self, user_id: int) -> UserModel:
        found = self.db.scalar(
            select(UserModel).where(
                UserModel.id == user_id, UserModel.institution_id == self.institution_id
            )
        )
        if found is None:
            raise FinanceError("practitioner_not_found", "Profissional não encontrado.")
        return found

    def practitioners(self) -> list[FinancePractitioner]:
        attended = select(ClinicAppointmentModel.practitioner_id).where(
            ClinicAppointmentModel.institution_id == self.institution_id
        )
        served = set(self.db.scalars(attended.distinct()))
        return [
            FinancePractitioner(id=person.id, name=person.name, active=person.is_active)
            for person in self.db.scalars(
                select(UserModel)
                .where(UserModel.institution_id == self.institution_id)
                .order_by(UserModel.is_active.desc(), UserModel.name)
            )
            if person.id in served
            or (person.is_active and Capability.ENCOUNTER_CONDUCT in (person.capabilities or []))
        ]

    def rules(self) -> list[PayoutRuleRead]:
        return [
            self._rule(rule)
            for rule in self.db.scalars(
                select(FinancePayoutRuleModel)
                .where(FinancePayoutRuleModel.institution_id == self.institution_id)
                .order_by(FinancePayoutRuleModel.id.desc())
            )
        ]

    def set_rule(self, payload: PayoutRuleWrite) -> PayoutRuleRead:
        self.ledger.lock()
        self.practitioner(payload.practitioner_id)
        if payload.service_id is not None:
            Receivables(self.db, self.user).service(payload.service_id)
        rule = FinancePayoutRuleModel(
            institution_id=self.institution_id,
            created_by_user_id=self.user.id,
            **payload.model_dump(),
        )
        self.db.add(rule)
        self.db.flush()
        self.ledger.audit("finance.payout_rule.set", "finance_payout_rule", rule.id)
        return self._rule(rule)

    def _rule(self, rule: FinancePayoutRuleModel) -> PayoutRuleRead:
        return PayoutRuleRead(
            id=rule.id,
            practitioner_id=rule.practitioner_id,
            practitioner_name=rule.practitioner.name,
            service_id=rule.service_id,
            service_name=rule.service.name if rule.service else None,
            percent=rule.percent,
            valid_from=rule.valid_from,
        )

    def preview(self, practitioner_id: int, through: date) -> PayoutPreview:
        person = self.practitioner(practitioner_id)
        items, without_rule = self._due(practitioner_id, through)
        return PayoutPreview(
            practitioner_id=person.id,
            practitioner_name=person.name,
            through=through,
            total=sum(item.amount for item, _ in items),
            items=[self._item(item, appointment) for item, appointment in items],
            without_rule=without_rule,
        )

    def pay_out(self, payload: PayoutCreate, key: str | None) -> FinanceBillModel:
        self.ledger.lock()
        digest, previous = self.ledger.replay(key, f"payout {payload.model_dump_json()}")
        if previous is not None:
            return self.ledger.bill(previous.bill_id)
        person = self.practitioner(payload.practitioner_id)
        items, _ = self._due(person.id, payload.through)
        total = sum(item.amount for item, _ in items)
        if total != payload.expected_total:
            raise FinanceError(
                "payout_changed", "O repasse mudou desde a prévia. Confira os valores de novo."
            )
        check_amount(total)
        bill = self._issue(
            kind="payout", payee_name=person.name, practitioner_id=person.id, category="payout",
            description=None, total=total, due_on=payload.due_on,
            issued_on=self.ledger.day(payload.issued_on),
        )  # fmt: skip
        for item, _ in items:
            item.bill_id = bill.id
            self.db.add(item)
        self._enter(bill, key, digest)
        return bill

    def _due(
        self, practitioner_id: int, through: date
    ) -> tuple[list[tuple[FinancePayoutItemModel, ClinicAppointmentModel]], int]:
        """O devido menos o já repassado, por sessão. Dinheiro que voltou aparece negativo."""

        already: dict[tuple[int, int | None], int] = defaultdict(int)
        percents: dict[tuple[int, int | None], Decimal] = {}
        for item in self.db.scalars(
            select(FinancePayoutItemModel)
            .join(FinanceBillModel, FinanceBillModel.id == FinancePayoutItemModel.bill_id)
            .where(
                FinanceBillModel.institution_id == self.institution_id,
                FinanceBillModel.practitioner_id == practitioner_id,
                FinanceBillModel.cancelled_at.is_(None),
            )
            .order_by(FinancePayoutItemModel.id)
        ):
            already[item.line_id, item.use_id] += item.amount
            percents.setdefault((item.line_id, item.use_id), item.percent)
        due, without_rule = [], 0
        rules = self.db.scalars(
            select(FinancePayoutRuleModel).where(
                FinancePayoutRuleModel.practitioner_id == practitioner_id,
                FinancePayoutRuleModel.institution_id == self.institution_id,
            )
        ).all()
        for session in self._sessions(practitioner_id):
            where = (session.line.id, session.use_id)
            paid = already.get(where, 0)
            day = local_day(session.appointment)
            if where not in already and (day > through or not session.base):
                continue
            percent = percents.get(where)
            if percent is None:
                percent = _percent(rules, session.appointment.service_id, day)
            if percent is None:
                without_rule += 1
                continue
            amount = share_of(session.base, percent) - paid
            if amount:
                item = FinancePayoutItemModel(
                    line_id=session.line.id, use_id=session.use_id,
                    base_amount=session.base, percent=percent, amount=amount,
                )  # fmt: skip
                due.append((item, session.appointment))
        return due, without_rule

    def _sessions(self, practitioner_id: int) -> list[Attended]:
        """Só entra o que foi atendido e pago por inteiro. O que foi abatido não vira repasse."""

        line, appointment = FinanceChargeLineModel, ClinicAppointmentModel
        mine = (
            appointment.institution_id == self.institution_id,
            appointment.practitioner_id == practitioner_id,
            appointment.status == AppointmentStatus.COMPLETED,
        )
        direct = self.db.scalars(
            select(line).join(appointment, appointment.id == line.appointment_id).where(*mine)
        ).all()
        # Sessão devolvida também aparece: se já tinha repasse, ele precisa ser descontado.
        used = self.db.execute(
            select(FinancePackageUseModel, FinancePackageModel, line)
            .join(FinancePackageModel, FinancePackageModel.id == FinancePackageUseModel.package_id)
            .join(line, line.charge_id == FinancePackageModel.charge_id)
            .join(appointment, appointment.id == FinancePackageUseModel.appointment_id)
            .where(*mine)
        ).all()
        kept = self._kept({item.charge_id for item in (*direct, *(row[2] for row in used))})
        sessions = [
            Attended(item, None, item.appointment, kept.get(item.id, 0)) for item in direct
        ]
        for use, package, item in used:
            # O resto da divisão fica na clínica: a soma das sessões nunca passa do pacote.
            base = 0 if use.returned_at else kept.get(item.id, 0) // package.sessions
            sessions.append(Attended(item, use.id, use.appointment, base))
        return sorted(sessions, key=lambda item: (item.appointment.starts_at, item.line.id))

    def _kept(self, charge_ids: set[int]) -> dict[int, int]:
        """Dinheiro que ficou na clínica por linha, só de cobrança quitada."""

        entry = FinanceEntryModel
        adjusted = defaultdict(int)
        for charge_id, undone, amount in self.db.execute(
            select(entry.charge_id, entry.reverses_id.is_not(None), func.sum(entry.amount))
            .where(entry.charge_id.in_(charge_ids), entry.kind == EntryKind.ADJUSTMENT)
            .group_by(entry.charge_id, entry.reverses_id.is_not(None))
        ):
            adjusted[charge_id] += -amount if undone else amount
        kept: dict[int, int] = {}
        for charge in self.db.scalars(
            select(FinanceChargeModel).where(FinanceChargeModel.id.in_(charge_ids))
        ):
            if charge.cancelled_at is None and charge.settled == charge.total:
                parts = split(
                    charge.total - adjusted[charge.id], [line.total for line in charge.lines]
                )
                kept |= dict(zip((line.id for line in charge.lines), parts, strict=True))
        return kept


def _percent(
    rules: list[FinancePayoutRuleModel], service_id: int, day: date
) -> Decimal | None:
    """Regra do serviço ganha da geral. Entre iguais, vale a mais recente já em vigor."""

    valid = [
        rule for rule in rules if rule.valid_from <= day and rule.service_id in (None, service_id)
    ]
    if not valid:
        return None
    best = max(valid, key=lambda rule: (rule.service_id is not None, rule.valid_from, rule.id))
    return best.percent
