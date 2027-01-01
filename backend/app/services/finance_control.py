"""Conferência do dinheiro: extrato, fechamento, indicadores e exportação para a contabilidade."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import case, exists, func, select
from sqlalchemy.orm import Session, joinedload

from app.database.clinic_models import ClinicServiceModel
from app.database.finance_models import (
    FinanceBillModel,
    FinanceChargeLineModel,
    FinanceChargeModel,
    FinanceClosingModel,
    FinanceEntryModel,
    FinancePostingModel,
    FinanceStatementLineModel,
)
from app.database.models import UserModel
from app.domain.bank_statement import parse_statement
from app.domain.finance import (
    Account,
    EntryKind,
    FinanceError,
    Method,
    check_card_data,
)
from app.schemas.finance_schema import (
    ClosingRead,
    FinanceProblem,
    FinanceReport,
    ReportPart,
    StatementCandidate,
    StatementImported,
    StatementLineRead,
)
from app.services.finance_ledger import EXPONENTS, Ledger, now

# Dias entre o lançamento e o banco em que ainda vale sugerir. A pessoa decide.
NEAR = 3
MAX_PERIOD_DAYS = 800


class Control:
    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.ledger = Ledger(db, user)
        self.institution_id = user.institution_id

    # Extrato ------------------------------------------------------------------------------

    def bring(self, content: str, account: str) -> StatementImported:
        settings = self.ledger.lock()
        check_card_data(account)
        lines = parse_statement(content, EXPONENTS.get(settings.currency, 2), account=account)
        known = set(
            self.db.scalars(
                select(FinanceStatementLineModel.line_sha256).where(
                    FinanceStatementLineModel.institution_id == self.institution_id
                )
            )
        )
        fresh = [line for line in lines if line.sha256 not in known]
        self.db.add_all(
            FinanceStatementLineModel(
                institution_id=self.institution_id, line_sha256=line.sha256,
                occurred_on=line.occurred_on, amount=line.amount, description=line.description,
                account=account,
            )
            for line in fresh
        )  # fmt: skip
        self.db.flush()
        self.ledger.audit("finance.statement.imported", "finance_statement", self.institution_id)
        return StatementImported(added=len(fresh), repeated=len(lines) - len(fresh))

    def statement(self, status: str | None):
        model = FinanceStatementLineModel
        statement = select(model).where(model.institution_id == self.institution_id)
        if status == "waiting":
            statement = statement.where(model.entry_id.is_(None), model.ignored_reason.is_(None))
        elif status == "matched":
            statement = statement.where(model.entry_id.is_not(None))
        elif status == "ignored":
            statement = statement.where(model.ignored_reason.is_not(None))
        return statement.order_by(model.occurred_on.desc(), model.id.desc())

    def read_lines(self, lines: list[FinanceStatementLineModel]) -> list[StatementLineRead]:
        waiting = [line for line in lines if line.entry_id is None and not line.ignored_reason]
        options = self._unmatched(waiting)
        views = []
        for line in lines:
            candidates = []
            if line in waiting:
                for entry, amount in options:
                    apart = abs((entry.occurred_on - line.occurred_on).days)
                    if amount == line.amount and apart <= NEAR:
                        candidates.append(self._candidate(entry, apart))
            views.append(
                StatementLineRead(
                    id=line.id, occurred_on=line.occurred_on, amount=line.amount,
                    description=line.description, account=line.account, entry_id=line.entry_id,
                    ignored_reason=line.ignored_reason,
                    status="matched" if line.entry_id
                    else "ignored" if line.ignored_reason else "waiting",
                    candidates=sorted(candidates, key=lambda item: item.days_apart)[:10],
                )
            )  # fmt: skip
        return views

    def _candidate(self, entry: FinanceEntryModel, apart: int) -> StatementCandidate:
        party = ""
        if entry.charge_id:
            party = self.db.get(FinanceChargeModel, entry.charge_id).payer_name
        elif entry.bill_id:
            party = self.db.get(FinanceBillModel, entry.bill_id).payee_name
        elif entry.patient_id:
            party = self.ledger.patient(entry.patient_id).name
        return StatementCandidate(
            entry_id=entry.id, occurred_on=entry.occurred_on, kind=EntryKind(entry.kind),
            method=Method(entry.method) if entry.method else None, party=party, days_apart=apart,
        )  # fmt: skip

    def _bank_entries(self):
        """Dinheiro vivo não passa pelo extrato."""

        return (
            select(FinanceEntryModel, FinancePostingModel.amount)
            .join(FinanceEntryModel.postings)
            .where(
                FinanceEntryModel.institution_id == self.institution_id,
                FinancePostingModel.account == Account.MONEY,
                FinanceEntryModel.method != Method.CASH,
                ~exists().where(FinanceStatementLineModel.entry_id == FinanceEntryModel.id),
            )
        )

    def _unmatched(
        self, lines: list[FinanceStatementLineModel]
    ) -> list[tuple[FinanceEntryModel, int]]:
        if not lines:
            return []
        near = timedelta(days=NEAR)
        days = [line.occurred_on for line in lines]
        found = self.db.execute(
            self._bank_entries().where(
                FinanceEntryModel.occurred_on.between(min(days) - near, max(days) + near),
                FinancePostingModel.amount.in_({line.amount for line in lines}),
            )
        )
        return [(entry, amount) for entry, amount in found]

    def _line(self, line_id: int, *, waiting: bool) -> FinanceStatementLineModel:
        self.ledger.lock()
        line = self.ledger.fresh(FinanceStatementLineModel, line_id)
        if waiting is not (line.entry_id is None and line.ignored_reason is None):
            raise FinanceError("already_decided", "Esta linha já mudou. Atualize a lista.")
        return line

    def match(self, line_id: int, entry_id: int) -> StatementLineRead:
        line = self._line(line_id, waiting=True)
        found = self.db.execute(
            self._bank_entries().where(FinanceEntryModel.id == entry_id)
        ).one_or_none()
        if found is None:
            raise FinanceError("entry_unavailable", "Este lançamento não pode ser ligado.")
        if found[1] != line.amount:
            raise FinanceError("amount_differs", "Os valores são diferentes.")
        line.entry_id = entry_id
        return self._decided(line, "matched")

    def ignore(self, line_id: int, reason: str) -> StatementLineRead:
        line = self._line(line_id, waiting=True)
        check_card_data(reason)
        line.ignored_reason = reason
        return self._decided(line, "ignored")

    def reopen_line(self, line_id: int) -> StatementLineRead:
        line = self._line(line_id, waiting=False)
        line.entry_id = line.ignored_reason = None
        return self._decided(line, "reopened")

    def _decided(self, line: FinanceStatementLineModel, how: str) -> StatementLineRead:
        line.decided_by_user_id, line.decided_at = self.user.id, now()
        self.db.flush()
        self.ledger.audit(f"finance.statement.{how}", "finance_statement_line", line.id)
        return self.read_lines([line])[0]

    # Fechamento ---------------------------------------------------------------------------

    def closings(self) -> list[ClosingRead]:
        return [
            self._closing(item)
            for item in self.db.scalars(
                select(FinanceClosingModel)
                .where(FinanceClosingModel.institution_id == self.institution_id)
                .order_by(FinanceClosingModel.id.desc())
            )
        ]

    def close(self, through: date) -> ClosingRead:
        settings = self.ledger.lock()
        if through >= self.ledger.today():
            raise FinanceError("day_not_over", "Só dá para fechar dias que já terminaram.")
        if settings.closed_through is not None and through <= settings.closed_through:
            raise FinanceError("period_closed", "Este período já foi fechado.")
        problems = [item for item in self.problems() if item.kind != "closing_differs"]
        if problems:
            raise FinanceError("ledger_differs", "O livro não confere. Veja a conferência.")
        entries, digest = self.ledger.fingerprint(through)
        closing = FinanceClosingModel(
            institution_id=self.institution_id,
            through=through,
            previous_through=settings.closed_through,
            entries=entries,
            ledger_sha256=digest,
            closed_by_user_id=self.user.id,
        )
        settings.closed_through = through
        self.db.add(closing)
        self.db.flush()
        self.ledger.audit("finance.period.closed", "finance_closing", closing.id)
        return self._closing(closing)

    def reopen(self, reason: str) -> ClosingRead:
        """Só o último fechamento reabre, e o retrato dele continua guardado."""

        check_card_data(reason)
        settings = self.ledger.lock()
        closing = self.db.scalar(
            select(FinanceClosingModel)
            .where(
                FinanceClosingModel.institution_id == self.institution_id,
                FinanceClosingModel.reopened_at.is_(None),
            )
            .order_by(FinanceClosingModel.through.desc())
            .limit(1)
        )
        if closing is None:
            raise FinanceError("nothing_closed", "Não há período fechado.")
        closing.reopened_at, closing.reopened_by_user_id = now(), self.user.id
        closing.reopen_reason = reason
        settings.closed_through = closing.previous_through
        self.db.flush()
        self.ledger.audit("finance.period.reopened", "finance_closing", closing.id)
        return self._closing(closing)

    def _closing(self, item: FinanceClosingModel) -> ClosingRead:
        return ClosingRead(
            id=item.id, through=item.through, entries=item.entries,
            ledger_sha256=item.ledger_sha256, closed_by_name=item.closed_by.name,
            created_at=item.created_at, reopened_at=item.reopened_at,
            reopen_reason=item.reopen_reason,
        )  # fmt: skip

    def problems(self) -> list[FinanceProblem]:
        found = [FinanceProblem(kind=kind, id=item) for kind, item in self.ledger.problems()]
        for closing in self.db.scalars(
            select(FinanceClosingModel).where(
                FinanceClosingModel.institution_id == self.institution_id,
                FinanceClosingModel.reopened_at.is_(None),
            )
        ):
            if self.ledger.fingerprint(closing.through)[1] != closing.ledger_sha256:
                found.append(FinanceProblem(kind="closing_differs", id=closing.id))
        return found

    # Indicadores --------------------------------------------------------------------------

    def _within(self, since: date, until: date):
        if until < since or (until - since).days > MAX_PERIOD_DAYS:
            raise FinanceError("invalid_period", "Escolha um período de até dois anos.")
        return (
            FinanceEntryModel.institution_id == self.institution_id,
            FinanceEntryModel.occurred_on.between(since, until),
        )

    def report(self, since: date, until: date) -> FinanceReport:
        """Tudo sai do livro. Lançamento desfeito no período já aparece descontado."""

        period = self._within(since, until)
        entry, posting = FinanceEntryModel, FinancePostingModel
        # Cada tipo aumenta uma conta: somar essa conta dá o valor com o sinal certo.
        totals: dict[str, int] = defaultdict(int)
        by_method: dict[str, int] = defaultdict(int)
        by_month: dict[str, int] = defaultdict(int)
        rows = self.db.execute(
            select(
                entry.kind, entry.method, entry.occurred_on, posting.account,
                FinanceBillModel.kind, func.sum(posting.amount),
            )
            .join(entry.postings)
            .outerjoin(FinanceBillModel, FinanceBillModel.id == entry.bill_id)
            .where(*period)
            .group_by(
                entry.kind, entry.method, entry.occurred_on, posting.account, FinanceBillModel.kind
            )
        )  # fmt: skip
        for kind, method, day, account, bill_kind, amount in rows:
            if kind == EntryKind.PAYMENT:
                totals[f"{bill_kind}:{account}"] += amount
                continue
            totals[f"{kind}:{account}"] += amount
            if account == Account.MONEY:
                by_method[method] += amount
                by_month[f"{day:%Y-%m}"] += amount
        charges, bills, today = FinanceChargeModel, FinanceBillModel, self.ledger.today()
        owing = select(func.coalesce(func.sum(charges.total - charges.settled), 0)).where(
            charges.institution_id == self.institution_id, charges.cancelled_at.is_(None)
        )
        return FinanceReport(
            currency=self.ledger.settings().currency,
            since=since,
            until=until,
            charged=totals["charge:receivable"],
            adjusted=totals["adjustment:revenue"],
            received=totals["receipt:money"] + totals["credit_deposit:money"],
            refunded=-totals["refund:money"] - totals["credit_return:money"],
            spent=-totals["expense:money"],
            paid_out=-totals["payout:money"],
            credit_held=-self.db.scalar(
                select(func.coalesce(func.sum(posting.amount), 0))
                .join(posting.entry)
                .where(
                    entry.institution_id == self.institution_id,
                    posting.account == Account.PATIENT_CREDIT,
                )
            ),
            open=self.db.scalar(owing),
            overdue=self.db.scalar(owing.where(charges.due_on < today)),
            owed=self.db.scalar(
                select(func.coalesce(func.sum(bills.total - bills.settled), 0)).where(
                    bills.institution_id == self.institution_id, bills.cancelled_at.is_(None)
                )
            ),
            by_method=_parts(by_method),
            by_service=self._by_service(period),
            by_month=_parts(by_month),
        )

    def _by_service(self, period: tuple) -> list[ReportPart]:
        line, entry, service = FinanceChargeLineModel, FinanceEntryModel, ClinicServiceModel
        signed = case((entry.reverses_id.is_(None), line.total), else_=-line.total)
        rows = self.db.execute(
            select(line.service_id, service.name, func.sum(signed))
            .join(entry, entry.charge_id == line.charge_id)
            .outerjoin(service, service.id == line.service_id)
            .where(*period, entry.kind == EntryKind.CHARGE)
            .group_by(line.service_id, service.name)
        ).all()
        keys = [str(item or "other") for item, _name, _amount in rows]
        return _parts(
            dict(zip(keys, (int(row[2]) for row in rows), strict=True)),
            dict(zip(keys, (row[1] for row in rows), strict=True)),
        )

    # Exportação ---------------------------------------------------------------------------

    def export(self, since: date, until: date) -> list[dict[str, Any]]:
        """Livro do período para a contabilidade. Sem serviço nem motivo: diriam algo de saúde."""

        period = self._within(since, until)
        settings = self.ledger.settings()
        unit = Decimal(1).scaleb(-EXPONENTS.get(settings.currency, 2))
        rows = []
        for entry, charge, bill in self.db.execute(
            select(FinanceEntryModel, FinanceChargeModel, FinanceBillModel)
            .outerjoin(FinanceChargeModel, FinanceChargeModel.id == FinanceEntryModel.charge_id)
            .outerjoin(FinanceBillModel, FinanceBillModel.id == FinanceEntryModel.bill_id)
            .where(*period)
            .options(joinedload(FinanceEntryModel.author))
            .order_by(FinanceEntryModel.occurred_on, FinanceEntryModel.id)
        ):
            debit, credit = sorted(entry.postings, key=lambda item: -item.amount)
            rows.append(
                {
                    "entry": entry.id,
                    "date": entry.occurred_on.isoformat(),
                    "kind": entry.kind,
                    "reverses": entry.reverses_id,
                    "debit_account": debit.account,
                    "credit_account": credit.account,
                    "amount": entry.amount * unit,
                    "currency": settings.currency,
                    "method": entry.method,
                    "charge_number": charge.number if charge else None,
                    "bill": bill.id if bill else None,
                    "bill_category": bill.category if bill else None,
                    "party": charge.payer_name if charge else bill.payee_name if bill else None,
                    "internal_receipt": entry.receipt_number,
                    "recorded_by": entry.author.name,
                }
            )
        self.ledger.audit("finance.exported", "finance_export", f"{since}..{until}")
        return rows


def _parts(amounts: dict[str, int], labels: dict | None = None) -> list[ReportPart]:
    return [
        ReportPart(key=key, label=(labels or {}).get(key), amount=amounts[key])
        for key in sorted(amounts)
    ]
