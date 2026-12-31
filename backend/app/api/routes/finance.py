"""Financeiro da clínica. As regras ficam nos serviços; aqui só autorização e contrato HTTP."""

from collections.abc import Callable
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.api.pagination import PageParams
from app.core.auth import require_any_capability, require_capabilities
from app.database.models import UserModel
from app.database.session import DbSession
from app.domain.user import Capability
from app.reports.csv_exporter import export_csv_bytes
from app.schemas.clinic_schema import ScheduleDate
from app.schemas.finance_schema import (
    AppointmentChoice,
    Billable,
    BillCreate,
    BillRead,
    ChargeCreate,
    ChargeRead,
    ChargeState,
    ChargeSummary,
    ClosingCreate,
    ClosingRead,
    Explained,
    FinancePractitioner,
    FinanceProblem,
    FinanceReport,
    FinanceSettingsRead,
    FinanceSettingsWrite,
    Movement,
    PackageCreate,
    PackageRead,
    PatientMoney,
    PayoutCreate,
    PayoutPreview,
    PayoutRuleRead,
    PayoutRuleWrite,
    PriceRead,
    PriceWrite,
    ReceiptRead,
    Settlement,
    StatementImport,
    StatementImported,
    StatementLineRead,
    StatementMatch,
)
from app.services.finance_control import Control
from app.services.finance_ledger import Ledger
from app.services.finance_payables import Payables
from app.services.finance_receivables import Receivables

router = APIRouter(prefix="/finance", tags=["finance"])
_any = require_any_capability(Capability.FINANCE_RECEIVE, Capability.FINANCE_MANAGE)
_manage = require_capabilities(Capability.FINANCE_MANAGE)


def _with[T](build: Callable[[Session, UserModel], T], check: Callable[..., UserModel]):
    def dependency(db: DbSession, user: Annotated[UserModel, Depends(check)]) -> T:
        return build(db, user)

    return Depends(dependency)


Desk = Annotated[Receivables, _with(Receivables, _any)]
Manager = Annotated[Receivables, _with(Receivables, _manage)]
Bills = Annotated[Payables, _with(Payables, _manage)]
Checks = Annotated[Control, _with(Control, _manage)]
Book = Annotated[Ledger, _with(Ledger, _manage)]
# Repetir o pedido com a mesma chave devolve o que já foi feito, sem lançar de novo.
Key = Annotated[
    str | None, Header(alias="Idempotency-Key", min_length=8, max_length=160)
]
CREATED = status.HTTP_201_CREATED


def _settings(ledger: Ledger) -> FinanceSettingsRead:
    settings = ledger.settings()
    return FinanceSettingsRead(
        currency=settings.currency,
        closed_through=settings.closed_through,
        currency_locked=ledger.has_entries(),
    )


@router.get("/settings")
def read_settings(desk: Desk) -> FinanceSettingsRead:
    return _settings(desk.ledger)


@router.put("/settings")
def change_settings(payload: FinanceSettingsWrite, ledger: Book) -> FinanceSettingsRead:
    ledger.choose_currency(payload.currency)
    return _settings(ledger)


@router.get("/prices")
def list_prices(desk: Desk) -> list[PriceRead]:
    return desk.prices()


@router.post("/prices", status_code=CREATED)
def set_price(payload: PriceWrite, manager: Manager) -> PriceRead:
    return manager.set_price(payload)


@router.get("/billable")
def list_billable(desk: Desk, since: ScheduleDate, until: ScheduleDate) -> list[Billable]:
    return desk.billable(since, until)


@router.get("/charges")
def list_charges(
    desk: Desk,
    page: PageParams,
    state: ChargeState | None = None,
    patient_id: int | None = None,
    since: ScheduleDate | None = None,
    until: ScheduleDate | None = None,
    q: Annotated[str, Query(max_length=100)] = "",
) -> list[ChargeSummary]:
    statement = desk.listing(
        state=state, patient_id=patient_id, since=since, until=until, term=q.strip()
    )
    return [desk.summary(charge) for charge in page.apply(desk.db, statement)]


@router.post("/charges", status_code=CREATED)
def create_charge(payload: ChargeCreate, desk: Desk, key: Key = None) -> ChargeRead:
    return desk.read(desk.create(payload, key))


@router.get("/charges/{charge_id}")
def read_charge(charge_id: int, desk: Desk) -> ChargeRead:
    return desk.read(desk.ledger.charge(charge_id))


@router.post("/charges/{charge_id}/receipts", status_code=CREATED)
def receive_payment(
    charge_id: int, payload: Settlement, desk: Desk, key: Key = None
) -> ChargeRead:
    return desk.read(desk.receive(charge_id, payload, key))


@router.post("/charges/{charge_id}/credit", status_code=CREATED)
def use_credit(charge_id: int, payload: Movement, desk: Desk, key: Key = None) -> ChargeRead:
    return desk.read(desk.use_credit(charge_id, payload, key))


@router.post("/charges/{charge_id}/adjustments", status_code=CREATED)
def adjust_charge(
    charge_id: int, payload: Movement, manager: Manager, key: Key = None
) -> ChargeRead:
    return manager.read(manager.adjust(charge_id, payload, key))


@router.post("/charges/{charge_id}/cancel")
def cancel_charge(charge_id: int, payload: Explained, manager: Manager) -> ChargeRead:
    return manager.read(manager.cancel(charge_id, payload.reason))


@router.post("/entries/{entry_id}/refunds", status_code=CREATED)
def refund_payment(
    entry_id: int, payload: Movement, manager: Manager, key: Key = None
) -> ChargeRead:
    return manager.read(manager.refund(entry_id, payload, key))


@router.post("/entries/{entry_id}/undo", status_code=status.HTTP_204_NO_CONTENT)
def undo_entry(entry_id: int, payload: Explained, ledger: Book) -> None:
    ledger.undo(entry_id, payload.reason)


@router.get("/entries/{entry_id}/receipt")
def read_receipt(entry_id: int, desk: Desk) -> ReceiptRead:
    return desk.receipt(entry_id)


@router.get("/patients/{patient_id}")
def read_patient_money(patient_id: int, desk: Desk) -> PatientMoney:
    return desk.money_of(patient_id)


@router.post("/patients/{patient_id}/credit", status_code=CREATED)
def deposit_credit(
    patient_id: int, payload: Settlement, desk: Desk, key: Key = None
) -> PatientMoney:
    desk.deposit(patient_id, payload, key)
    return desk.money_of(patient_id)


@router.post("/patients/{patient_id}/credit/returns", status_code=CREATED)
def return_credit(
    patient_id: int, payload: Settlement, manager: Manager, key: Key = None
) -> PatientMoney:
    manager.give_back(patient_id, payload, key)
    return manager.money_of(patient_id)


@router.get("/packages")
def list_packages(
    desk: Desk, page: PageParams, patient_id: int | None = None
) -> list[PackageRead]:
    return desk.read_packages(page.apply(desk.db, desk.packages(patient_id)))


@router.post("/packages", status_code=CREATED)
def sell_package(payload: PackageCreate, desk: Desk, key: Key = None) -> PackageRead:
    return desk.read_packages([desk.sell(payload, key)])[0]


@router.post("/packages/{package_id}/uses", status_code=CREATED)
def use_package(package_id: int, payload: AppointmentChoice, desk: Desk) -> PackageRead:
    return desk.read_packages([desk.use_session(package_id, payload.appointment_id)])[0]


@router.delete("/packages/{package_id}/uses/{use_id}")
def return_package_session(package_id: int, use_id: int, manager: Manager) -> PackageRead:
    return manager.read_packages([manager.return_session(package_id, use_id)])[0]


@router.post("/packages/{package_id}/close")
def close_package(package_id: int, manager: Manager) -> PackageRead:
    return manager.read_packages([manager.close_package(package_id)])[0]


@router.get("/bills")
def list_bills(
    bills: Bills,
    page: PageParams,
    kind: Literal["expense", "payout"] | None = None,
    state: ChargeState | None = None,
) -> list[BillRead]:
    return [bills.summary(b) for b in page.apply(bills.db, bills.listing(kind=kind, state=state))]


@router.post("/bills", status_code=CREATED)
def create_bill(payload: BillCreate, bills: Bills, key: Key = None) -> BillRead:
    return bills.read(bills.create(payload, key))


@router.get("/bills/{bill_id}")
def read_bill(bill_id: int, bills: Bills) -> BillRead:
    return bills.read(bills.ledger.bill(bill_id))


@router.post("/bills/{bill_id}/payments", status_code=CREATED)
def pay_bill(bill_id: int, payload: Settlement, bills: Bills, key: Key = None) -> BillRead:
    return bills.read(bills.pay(bill_id, payload, key))


@router.post("/bills/{bill_id}/cancel")
def cancel_bill(bill_id: int, payload: Explained, bills: Bills) -> BillRead:
    return bills.read(bills.cancel(bill_id, payload.reason))


@router.get("/practitioners")
def list_practitioners(bills: Bills) -> list[FinancePractitioner]:
    """Inclui quem já saiu e ainda pode ter repasse a receber."""

    return bills.practitioners()


@router.get("/payout-rules")
def list_payout_rules(bills: Bills) -> list[PayoutRuleRead]:
    return bills.rules()


@router.post("/payout-rules", status_code=CREATED)
def set_payout_rule(payload: PayoutRuleWrite, bills: Bills) -> PayoutRuleRead:
    return bills.set_rule(payload)


@router.get("/payouts/preview")
def preview_payout(bills: Bills, practitioner_id: int, through: ScheduleDate) -> PayoutPreview:
    return bills.preview(practitioner_id, through)


@router.post("/payouts", status_code=CREATED)
def create_payout(payload: PayoutCreate, bills: Bills, key: Key = None) -> BillRead:
    return bills.read(bills.pay_out(payload, key))


@router.post("/statement", status_code=CREATED)
def import_statement(payload: StatementImport, checks: Checks) -> StatementImported:
    return checks.bring(payload.content, payload.account)


@router.get("/statement")
def list_statement(
    checks: Checks,
    page: PageParams,
    status: Literal["waiting", "matched", "ignored"] | None = None,
) -> list[StatementLineRead]:
    return checks.read_lines(page.apply(checks.db, checks.statement(status)))


@router.post("/statement/{line_id}/match")
def match_statement(line_id: int, payload: StatementMatch, checks: Checks) -> StatementLineRead:
    return checks.match(line_id, payload.entry_id)


@router.post("/statement/{line_id}/ignore")
def ignore_statement(line_id: int, payload: Explained, checks: Checks) -> StatementLineRead:
    return checks.ignore(line_id, payload.reason)


@router.post("/statement/{line_id}/reopen")
def reopen_statement(line_id: int, checks: Checks) -> StatementLineRead:
    return checks.reopen_line(line_id)


@router.get("/closings")
def list_closings(checks: Checks) -> list[ClosingRead]:
    return checks.closings()


@router.post("/closings", status_code=CREATED)
def close_period(payload: ClosingCreate, checks: Checks) -> ClosingRead:
    return checks.close(payload.through)


@router.post("/closings/reopen")
def reopen_period(payload: Explained, checks: Checks) -> ClosingRead:
    return checks.reopen(payload.reason)


@router.get("/problems")
def check_ledger(checks: Checks) -> list[FinanceProblem]:
    return checks.problems()


@router.get("/report")
def read_report(checks: Checks, since: ScheduleDate, until: ScheduleDate) -> FinanceReport:
    return checks.report(since, until)


@router.post("/exports")
def export_ledger(checks: Checks, since: ScheduleDate, until: ScheduleDate) -> Response:
    """POST porque deixa registro de quem levou os dados."""

    name = f"financeiro-{_plain(since)}-{_plain(until)}.csv"
    return Response(
        export_csv_bytes(checks.export(since, until), keep_order=True),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _plain(day: date) -> str:
    return day.strftime("%Y%m%d")
