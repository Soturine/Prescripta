"""O que as pessoas devem à clínica: preço, cobrança, recebimento, crédito e pacote."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, joinedload

from app.database.clinic_models import ClinicAppointmentModel, ClinicServiceModel
from app.database.finance_models import (
    FinanceChargeLineModel,
    FinanceChargeModel,
    FinanceEntryModel,
    FinancePackageModel,
    FinancePackageUseModel,
    FinancePostingModel,
    FinancePriceModel,
)
from app.database.models import UserModel
from app.domain.clinic import AppointmentStatus
from app.domain.finance import (
    Account,
    EntryKind,
    FinanceError,
    Method,
    check_amount,
    check_card_data,
    check_part,
    line_total,
    price_on,
    state_of,
)
from app.domain.instant import as_utc
from app.domain.user import Capability
from app.schemas.finance_schema import (
    Billable,
    ChargeCreate,
    ChargeLineRead,
    ChargeLineWrite,
    ChargeRead,
    ChargeSummary,
    EntryRead,
    Movement,
    PackageCreate,
    PackageRead,
    PackageUseRead,
    PatientMoney,
    PriceRead,
    PriceWrite,
    ReceiptRead,
    Settlement,
)
from app.services.finance_ledger import UNDOABLE, Ledger, not_found, now

RECEIVED = frozenset({EntryKind.RECEIPT, EntryKind.CREDIT_DEPOSIT})
# Pedido ainda não aceito e reserva cancelada não geram cobrança.
MAX_BILLABLE = 500
_NOT_CHARGEABLE = frozenset({AppointmentStatus.REQUESTED, AppointmentStatus.CANCELLED})


def local_day(appointment: ClinicAppointmentModel) -> date:
    return as_utc(appointment.starts_at).astimezone(ZoneInfo(appointment.location.timezone)).date()


class Receivables:
    def __init__(self, db: Session, user: UserModel) -> None:
        self.db = db
        self.user = user
        self.ledger = Ledger(db, user)
        self.institution_id = user.institution_id
        self.manages = Capability.FINANCE_MANAGE.value in (user.capabilities or [])

    # Preços -------------------------------------------------------------------------------

    def prices(self) -> list[PriceRead]:
        return [
            self._price(item)
            for item in self.db.scalars(
                select(FinancePriceModel)
                .join(FinancePriceModel.service)
                .where(FinancePriceModel.institution_id == self.institution_id)
                .order_by(ClinicServiceModel.name, FinancePriceModel.valid_from.desc())
            )
        ]

    def set_price(self, payload: PriceWrite) -> PriceRead:
        """Preço novo vale dali em diante. O que já foi cobrado guarda o próprio valor."""

        self.ledger.lock()
        self.service(payload.service_id)
        price = self.db.scalar(
            select(FinancePriceModel).where(
                FinancePriceModel.service_id == payload.service_id,
                FinancePriceModel.valid_from == payload.valid_from,
            )
        )
        if price is None:
            price = FinancePriceModel(
                institution_id=self.institution_id,
                service_id=payload.service_id,
                valid_from=payload.valid_from,
            )
            self.db.add(price)
        price.amount = payload.amount
        price.created_by_user_id = self.user.id
        self.db.flush()
        self.ledger.audit("finance.price.set", "finance_price", price.id)
        return self._price(price)

    def _price(self, item: FinancePriceModel) -> PriceRead:
        return PriceRead(
            id=item.id, service_id=item.service_id, service_name=item.service.name,
            amount=item.amount, valid_from=item.valid_from,
        )  # fmt: skip

    def service(self, service_id: int | None) -> ClinicServiceModel:
        found = self.db.scalar(
            select(ClinicServiceModel).where(
                ClinicServiceModel.id == service_id,
                ClinicServiceModel.institution_id == self.institution_id,
            )
        )
        if found is None:
            raise FinanceError("service_not_found", "Serviço não encontrado.")
        return found

    def _table(self) -> dict[int, list[tuple[date, int]]]:
        table: dict[int, list[tuple[date, int]]] = {}
        for service_id, valid_from, amount in self.db.execute(
            select(
                FinancePriceModel.service_id, FinancePriceModel.valid_from, FinancePriceModel.amount
            ).where(FinancePriceModel.institution_id == self.institution_id)
        ):
            table.setdefault(service_id, []).append((valid_from, amount))
        return table

    def _unit(self, service_id: int, day: date, asked: int | None, discount: int) -> int:
        """Quem recebe cobra pela tabela. Outro valor ou desconto é de quem administra."""

        listed = price_on(self._table().get(service_id, []), day)
        if not self.manages and (discount or asked not in (None, listed)):
            raise FinanceError(
                "price_change_forbidden", "Só quem administra o financeiro muda preço ou desconto."
            )
        unit = listed if asked is None else asked
        if unit is None:
            raise FinanceError("price_missing", "Este serviço ainda não tem preço nesta data.")
        return unit

    # Cobranças ----------------------------------------------------------------------------

    def billable(self, since: date, until: date) -> list[Billable]:
        appointments = ClinicAppointmentModel
        found = self.db.scalars(
            select(appointments)
            .where(
                appointments.institution_id == self.institution_id,
                appointments.status == AppointmentStatus.COMPLETED,
                # Folga de um dia: o corte exato usa o fuso de cada unidade.
                appointments.starts_at >= _midnight(since) - timedelta(days=1),
                appointments.starts_at < _midnight(until) + timedelta(days=2),
                ~exists().where(
                    FinanceChargeLineModel.appointment_id == appointments.id,
                    FinanceChargeLineModel.released_at.is_(None),
                ),
                ~exists().where(
                    FinancePackageUseModel.appointment_id == appointments.id,
                    FinancePackageUseModel.returned_at.is_(None),
                ),
            )
            .order_by(appointments.starts_at, appointments.id)
            .limit(MAX_BILLABLE + 1)
        ).all()
        if len(found) > MAX_BILLABLE:
            raise FinanceError("too_many", "São atendimentos demais. Escolha um período menor.")
        table = self._table()
        packages = self.db.scalars(
            select(FinancePackageModel)
            .where(
                FinancePackageModel.institution_id == self.institution_id,
                FinancePackageModel.cancelled_at.is_(None),
                FinancePackageModel.used < FinancePackageModel.sessions,
            )
            .order_by(FinancePackageModel.id)
        ).all()

        def package_for(item: ClinicAppointmentModel, day: date) -> int | None:
            wanted = (item.patient_id, item.service_id)
            return next(
                (
                    package.id
                    for package in packages
                    if (package.patient_id, package.service_id) == wanted
                    and (package.expires_on is None or day <= package.expires_on)
                ),
                None,
            )

        views = []
        for item in found:
            day = local_day(item)
            price = price_on(table.get(item.service_id, []), day)
            # Serviço gratuito não vira cobrança.
            if not since <= day <= until or price == 0:
                continue
            views.append(
                Billable(
                    appointment_id=item.id,
                    patient_id=item.patient_id,
                    patient_name=item.patient.name,
                    service_id=item.service_id,
                    service_name=item.service.name,
                    practitioner_name=item.practitioner.name,
                    starts_at=item.starts_at,
                    timezone=item.location.timezone,
                    price=price,
                    package_id=package_for(item, day),
                )
            )
        return views

    def create(
        self, payload: ChargeCreate, key: str | None = None, *, context: str = ""
    ) -> FinanceChargeModel:
        settings = self.ledger.lock()
        digest, previous = self.ledger.replay(key, f"charge {context}{payload.model_dump_json()}")
        if previous is not None:
            return self.ledger.charge(previous.charge_id)
        issued_on = self.ledger.day(payload.issued_on)
        if payload.due_on < issued_on:
            raise FinanceError("due_before_issue", "O vencimento não pode ser antes da emissão.")
        patient_id = payload.patient_id
        appointments: dict[int, ClinicAppointmentModel] = {}
        for item in payload.lines:
            if item.appointment_id is None:
                continue
            if item.appointment_id in appointments:
                raise FinanceError("already_charged", "Este atendimento aparece duas vezes.")
            appointment = self.chargeable(item.appointment_id)
            appointments[appointment.id] = appointment
            patient_id = patient_id or appointment.patient_id
            if appointment.patient_id != patient_id:
                raise FinanceError(
                    "another_patient", "Uma cobrança só junta atendimentos do mesmo paciente."
                )
        lines = [self._line(item, appointments, issued_on) for item in payload.lines]
        payer = payload.payer_name
        if patient_id is not None:
            payer = payer or self.ledger.patient(patient_id).name
        if not payer:
            raise FinanceError("payer_required", "Informe quem vai pagar.")
        for text in (payer, *(line.description for line in lines)):
            check_card_data(text)
        total = sum(line.total for line in lines)
        check_amount(total)
        charge = FinanceChargeModel(
            institution_id=self.institution_id,
            number=self.ledger.next_number(settings),
            patient_id=patient_id,
            payer_name=payer,
            total=total,
            settled=0,
            issued_on=issued_on,
            due_on=payload.due_on,
            created_by_user_id=self.user.id,
            lines=lines,
        )
        self.db.add(charge)
        self.db.flush()
        self.ledger.post(
            EntryKind.CHARGE, total, issued_on,
            charge=charge, patient_id=patient_id, key=key, digest=digest,
        )  # fmt: skip
        return charge

    def chargeable(self, appointment_id: int) -> ClinicAppointmentModel:
        """O atendimento é daqui, vale cobrar e ninguém cobrou ainda."""

        found = self.db.scalar(
            select(ClinicAppointmentModel).where(
                ClinicAppointmentModel.id == appointment_id,
                ClinicAppointmentModel.institution_id == self.institution_id,
            )
        )
        if found is None:
            raise FinanceError("appointment_not_found", "Atendimento não encontrado.")
        if found.status in _NOT_CHARGEABLE:
            raise FinanceError("not_chargeable", "Pedido ou reserva cancelada não se cobra.")
        line, use = FinanceChargeLineModel, FinancePackageUseModel
        if self.db.scalar(
            select(line.id).where(line.appointment_id == found.id, line.released_at.is_(None))
        ) or self.db.scalar(
            select(use.id).where(use.appointment_id == found.id, use.returned_at.is_(None))
        ):
            raise FinanceError("already_charged", "Este atendimento já foi cobrado.")
        return found

    def _line(
        self,
        item: ChargeLineWrite,
        appointments: dict[int, ClinicAppointmentModel],
        issued_on: date,
    ) -> FinanceChargeLineModel:
        appointment = appointments.get(item.appointment_id or 0)
        if appointment is not None and (
            item.quantity != 1 or item.service_id not in (None, appointment.service_id)
        ):
            raise FinanceError("line_differs", "Serviço e quantidade vêm do atendimento.")
        service_id = appointment.service_id if appointment else item.service_id
        description = (item.description or "").strip()
        if service_id is not None:
            service = self.service(service_id)
            # Só quem administra escolhe a data, e com ela o preço antigo.
            listed_on = issued_on if self.manages else self.ledger.today()
            day = local_day(appointment) if appointment else listed_on
            unit = self._unit(service.id, day, item.unit_amount, item.discount)
            description = description or service.name
        else:
            if not self.manages:
                raise FinanceError(
                    "price_change_forbidden", "Só quem administra cobra algo fora da tabela."
                )
            if not description or item.unit_amount is None:
                raise FinanceError("line_incomplete", "Descreva o item e informe o valor.")
            unit = item.unit_amount
        return FinanceChargeLineModel(
            service_id=service_id,
            appointment_id=item.appointment_id,
            description=description,
            quantity=item.quantity,
            unit_amount=unit,
            discount=item.discount,
            total=line_total(item.quantity, unit, item.discount),
        )

    def receive(self, charge_id: int, payload: Settlement, key: str | None) -> FinanceChargeModel:
        settings = self.ledger.lock()
        digest, previous = self.ledger.replay(key, f"receipt {charge_id} {_json(payload)}")
        charge = self.ledger.charge(charge_id)
        if previous is None:
            day = self.ledger.day(payload.occurred_on)
            self.ledger.settle(charge, payload.amount)
            self.ledger.post(
                EntryKind.RECEIPT, payload.amount, day, charge=charge,
                patient_id=charge.patient_id, method=payload.method, reference=payload.reference,
                receipt_number=self.ledger.next_number(settings), key=key, digest=digest,
            )  # fmt: skip
        return charge

    def use_credit(self, charge_id: int, payload: Movement, key: str | None) -> FinanceChargeModel:
        self.ledger.lock()
        digest, previous = self.ledger.replay(key, f"credit {charge_id} {_json(payload)}")
        charge = self.ledger.charge(charge_id)
        if previous is None:
            day = self.ledger.day(payload.occurred_on)
            if charge.patient_id is None:
                raise FinanceError("no_credit", "Esta cobrança não é de um paciente.")
            self.ledger.spend_credit(charge.patient_id, payload.amount, day)
            self.ledger.settle(charge, payload.amount)
            self.ledger.post(
                EntryKind.CREDIT_USE, payload.amount, day, charge=charge,
                patient_id=charge.patient_id, key=key, digest=digest,
            )  # fmt: skip
        return charge

    def adjust(self, charge_id: int, payload: Movement, key: str | None) -> FinanceChargeModel:
        self.ledger.lock()
        digest, previous = self.ledger.replay(key, f"adjustment {charge_id} {_json(payload)}")
        charge = self.ledger.charge(charge_id)
        if previous is None:
            day = self.ledger.day(payload.occurred_on)
            reason = _reason(payload)
            self.ledger.settle(charge, payload.amount)
            self.ledger.post(
                EntryKind.ADJUSTMENT, payload.amount, day, charge=charge,
                patient_id=charge.patient_id, reason=reason, key=key, digest=digest,
            )  # fmt: skip
        return charge

    def refund(self, entry_id: int, payload: Movement, key: str | None) -> FinanceChargeModel:
        """Devolve pelo mesmo meio. A cobrança volta a ficar em aberto no valor devolvido."""

        self.ledger.lock()
        digest, previous = self.ledger.replay(key, f"refund {entry_id} {_json(payload)}")
        entry = self.ledger.entry(entry_id)
        if entry.kind != EntryKind.RECEIPT:
            raise FinanceError("cannot_refund", "Só um recebimento pode ser estornado.")
        charge = self.ledger.charge(entry.charge_id)
        if previous is None:
            day = self.ledger.day(payload.occurred_on)
            if day < entry.occurred_on:
                raise FinanceError("before_original", "O estorno não pode ser antes do pagamento.")
            reason = _reason(payload)
            check_part(payload.amount, left=entry.amount - self.ledger.returned(entry))
            charge.settled -= payload.amount
            self.ledger.post(
                EntryKind.REFUND, payload.amount, day, charge=charge, reverses=entry,
                patient_id=entry.patient_id, method=entry.method, reason=reason,
                key=key, digest=digest,
            )  # fmt: skip
        return charge

    def cancel(self, charge_id: int, reason: str) -> FinanceChargeModel:
        self.ledger.lock()
        charge = self.ledger.charge(charge_id)
        if charge.cancelled_at is not None:
            raise FinanceError("cancelled", "Isto já foi cancelado.")
        if charge.settled:
            raise FinanceError(
                "has_settlements", "Estorne ou desfaça o que já foi baixado antes de cancelar."
            )
        packages = self.db.scalars(
            select(FinancePackageModel).where(FinancePackageModel.charge_id == charge.id)
        ).all()
        if any(package.used for package in packages):
            raise FinanceError("package_used", "Devolva as sessões usadas antes de cancelar.")
        day = self.ledger.day(None)
        issue = self.db.scalars(
            select(FinanceEntryModel).where(
                FinanceEntryModel.charge_id == charge.id,
                FinanceEntryModel.kind == EntryKind.CHARGE,
            )
        ).one()
        charge.cancelled_at = now()
        for line in charge.lines:
            line.released_at = charge.cancelled_at
        for package in packages:
            package.cancelled_at = charge.cancelled_at
        self.ledger.post(
            EntryKind.CHARGE, charge.total, day, charge=charge, undo=True, reverses=issue,
            patient_id=charge.patient_id, reason=reason,
        )  # fmt: skip
        return charge

    # Leitura ------------------------------------------------------------------------------

    def listing(
        self,
        *,
        state: str | None,
        patient_id: int | None,
        since: date | None,
        until: date | None,
        term: str,
    ):
        model, today = FinanceChargeModel, self.ledger.today()
        statement = select(model).where(model.institution_id == self.institution_id)
        if state:
            live, owing = model.cancelled_at.is_(None), model.settled < model.total
            statement = statement.where(
                *{
                    "cancelled": (model.cancelled_at.is_not(None),),
                    "paid": (live, model.settled == model.total),
                    "overdue": (live, owing, model.due_on < today),
                    "partial": (live, owing, model.due_on >= today, model.settled > 0),
                    "open": (live, owing, model.due_on >= today, model.settled == 0),
                }[state]
            )
        if patient_id is not None:
            statement = statement.where(model.patient_id == patient_id)
        if since:
            statement = statement.where(model.issued_on >= since)
        if until:
            statement = statement.where(model.issued_on <= until)
        if term.isdigit() and len(term) < 10:
            statement = statement.where(model.number == int(term))
        elif term:
            statement = statement.where(model.payer_name.icontains(term, autoescape=True))
        return statement.order_by(model.number.desc())

    def summary(self, charge: FinanceChargeModel) -> ChargeSummary:
        return ChargeSummary(
            id=charge.id,
            number=charge.number,
            patient_id=charge.patient_id,
            payer_name=charge.payer_name,
            total=charge.total,
            left=0 if charge.cancelled_at else charge.total - charge.settled,
            state=state_of(
                charge.total, charge.settled, charge.due_on,
                cancelled=charge.cancelled_at is not None, today=self.ledger.today(),
            ),
            issued_on=charge.issued_on,
            due_on=charge.due_on,
        )  # fmt: skip

    def read(self, charge: FinanceChargeModel) -> ChargeRead:
        return ChargeRead(
            **self.summary(charge).model_dump(),
            lines=[read_line(line) for line in charge.lines],
            entries=read_entries(self.db, FinanceEntryModel.charge_id == charge.id),
            package_id=self.db.scalar(
                select(FinancePackageModel.id).where(FinancePackageModel.charge_id == charge.id)
            ),
            credit=self.ledger.credit_of(charge.patient_id) if charge.patient_id else 0,
        )

    def receipt(self, entry_id: int) -> ReceiptRead:
        entry = self.ledger.entry(entry_id)
        if entry.kind not in RECEIVED or entry.receipt_number is None:
            raise not_found()
        charge = self.ledger.charge(entry.charge_id) if entry.charge_id else None
        refunded = self.ledger.returned(entry)
        return ReceiptRead(
            number=entry.receipt_number,
            institution_name=self.user.institution.name,
            currency=self.ledger.settings().currency,
            payer_name=(
                charge.payer_name if charge else self.ledger.patient(entry.patient_id).name
            ),
            amount=entry.amount,
            refunded=refunded,
            method=Method(entry.method),
            occurred_on=entry.occurred_on,
            charge_number=charge.number if charge else None,
            lines=[read_line(line) for line in charge.lines] if charge else [],
            issued_by=entry.author.name,
        )

    # Crédito do paciente ------------------------------------------------------------------

    def money_of(self, patient_id: int) -> PatientMoney:
        patient = self.ledger.patient(patient_id)
        model = FinanceChargeModel
        return PatientMoney(
            patient_id=patient.id,
            patient_name=patient.name,
            credit=self.ledger.credit_of(patient.id),
            open=self.db.scalar(
                select(func.coalesce(func.sum(model.total - model.settled), 0)).where(
                    model.patient_id == patient.id,
                    model.institution_id == self.institution_id,
                    model.cancelled_at.is_(None),
                )
            ),
            entries=read_entries(
                self.db,
                FinanceEntryModel.patient_id == patient.id,
                FinanceEntryModel.institution_id == self.institution_id,
                FinanceEntryModel.postings.any(
                    FinancePostingModel.account == Account.PATIENT_CREDIT
                ),
                account=Account.PATIENT_CREDIT,
            ),
        )

    def deposit(self, patient_id: int, payload: Settlement, key: str | None) -> None:
        settings = self.ledger.lock()
        digest, previous = self.ledger.replay(key, f"deposit {patient_id} {_json(payload)}")
        patient = self.ledger.patient(patient_id)
        if previous is None:
            self.ledger.post(
                EntryKind.CREDIT_DEPOSIT, payload.amount, self.ledger.day(payload.occurred_on),
                patient_id=patient.id, method=payload.method, reference=payload.reference,
                receipt_number=self.ledger.next_number(settings), key=key, digest=digest,
            )  # fmt: skip

    def give_back(self, patient_id: int, payload: Settlement, key: str | None) -> None:
        self.ledger.lock()
        digest, previous = self.ledger.replay(key, f"return {patient_id} {_json(payload)}")
        patient = self.ledger.patient(patient_id)
        if previous is None:
            day = self.ledger.day(payload.occurred_on)
            self.ledger.spend_credit(patient.id, payload.amount, day)
            self.ledger.post(
                EntryKind.CREDIT_RETURN, payload.amount, day, patient_id=patient.id,
                method=payload.method, reference=payload.reference, key=key, digest=digest,
            )  # fmt: skip

    # Pacotes ------------------------------------------------------------------------------

    def sell(self, payload: PackageCreate, key: str | None) -> FinancePackageModel:
        """O dinheiro do pacote é uma cobrança comum. O pacote só conta sessões."""

        self.ledger.lock()
        line = ChargeLineWrite(
            service_id=payload.service_id, quantity=payload.sessions,
            unit_amount=payload.unit_amount, discount=payload.discount,
        )  # fmt: skip
        if payload.expires_on is not None and payload.expires_on < self.ledger.today():
            raise FinanceError("already_expired", "A validade não pode estar no passado.")
        charge = self.create(
            ChargeCreate(patient_id=payload.patient_id, due_on=payload.due_on, lines=[line]),
            key,
            context=f"package {payload.expires_on} ",
        )
        package = self.db.scalar(
            select(FinancePackageModel).where(FinancePackageModel.charge_id == charge.id)
        )
        if package is None:
            package = FinancePackageModel(
                institution_id=self.institution_id,
                patient_id=payload.patient_id,
                service_id=payload.service_id,
                charge_id=charge.id,
                sessions=payload.sessions,
                used=0,
                expires_on=payload.expires_on,
            )
            self.db.add(package)
            self.db.flush()
            self.ledger.audit("finance.package.sold", "finance_package", package.id)
        return package

    def package(self, package_id: int) -> FinancePackageModel:
        return self.ledger.fresh(FinancePackageModel, package_id)

    def use_session(self, package_id: int, appointment_id: int) -> FinancePackageModel:
        self.ledger.lock()
        package = self.package(package_id)
        appointment = self.chargeable(appointment_id)
        if package.cancelled_at is not None:
            raise FinanceError("cancelled", "Isto já foi cancelado.")
        if (appointment.patient_id, appointment.service_id) != (
            package.patient_id, package.service_id,
        ):  # fmt: skip
            raise FinanceError("package_differs", "O pacote é de outro paciente ou serviço.")
        if package.expires_on is not None and local_day(appointment) > package.expires_on:
            raise FinanceError("package_expired", "O pacote venceu antes deste atendimento.")
        if package.used >= package.sessions:
            raise FinanceError("package_finished", "Todas as sessões já foram usadas.")
        package.used += 1
        use = FinancePackageUseModel(
            package_id=package.id, appointment_id=appointment.id, created_by_user_id=self.user.id
        )
        self.db.add(use)
        self.db.flush()
        self.ledger.audit("finance.package.used", "finance_package", package.id)
        return package

    def return_session(self, package_id: int, use_id: int) -> FinancePackageModel:
        self.ledger.lock()
        package = self.package(package_id)
        use = self.db.scalar(
            select(FinancePackageUseModel).where(
                FinancePackageUseModel.id == use_id,
                FinancePackageUseModel.package_id == package.id,
                FinancePackageUseModel.returned_at.is_(None),
            )
        )
        if use is None:
            raise not_found()
        use.returned_at = now()
        package.used -= 1
        self.db.flush()
        self.ledger.audit("finance.package.returned", "finance_package", package.id)
        return package

    def close_package(self, package_id: int) -> FinancePackageModel:
        """Para de aceitar sessões. Dinheiro a devolver é estorno e abatimento, à parte."""

        self.ledger.lock()
        package = self.package(package_id)
        if package.cancelled_at is not None:
            raise FinanceError("cancelled", "Isto já foi cancelado.")
        package.cancelled_at = now()
        self.ledger.audit("finance.package.closed", "finance_package", package.id)
        return package

    def packages(self, patient_id: int | None):
        statement = select(FinancePackageModel).where(
            FinancePackageModel.institution_id == self.institution_id
        )
        if patient_id is not None:
            statement = statement.where(FinancePackageModel.patient_id == patient_id)
        return statement.order_by(FinancePackageModel.id.desc())

    def read_packages(self, packages: list[FinancePackageModel]) -> list[PackageRead]:
        uses: dict[int, list[PackageUseRead]] = {}
        for use in self.db.scalars(
            select(FinancePackageUseModel)
            .where(
                FinancePackageUseModel.package_id.in_([package.id for package in packages]),
                FinancePackageUseModel.returned_at.is_(None),
            )
            .order_by(FinancePackageUseModel.id)
        ):
            uses.setdefault(use.package_id, []).append(
                PackageUseRead(
                    id=use.id, appointment_id=use.appointment_id,
                    starts_at=use.appointment.starts_at,
                    practitioner_name=use.appointment.practitioner.name,
                )
            )  # fmt: skip
        return [
            PackageRead(
                id=item.id,
                patient_id=item.patient_id,
                patient_name=item.patient.name,
                service_id=item.service_id,
                service_name=item.service.name,
                charge_id=item.charge_id,
                charge_state=self.summary(item.charge).state,
                sessions=item.sessions,
                used=item.used,
                expires_on=item.expires_on,
                closed=item.cancelled_at is not None,
                uses=uses.get(item.id, []),
            )
            for item in packages
        ]


def _json(payload: Settlement | Movement) -> str:
    return payload.model_dump_json()


def _reason(payload: Movement) -> str:
    if not payload.reason:
        raise FinanceError("reason_required", "Diga o motivo.")
    return payload.reason


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time(), tzinfo=UTC)


def read_line(line: FinanceChargeLineModel) -> ChargeLineRead:
    return ChargeLineRead.model_validate(line, from_attributes=True)


def read_entries(db: Session, *where, account: Account | None = None) -> list[EntryRead]:
    """`effect` tem o sinal de quem olha: o que baixa a dívida, ou o que muda no crédito."""

    entries = db.scalars(
        select(FinanceEntryModel)
        .where(*where)
        .options(joinedload(FinanceEntryModel.author))
        .order_by(FinanceEntryModel.id)
    ).all()
    returned = dict(
        db.execute(
            select(FinanceEntryModel.reverses_id, func.sum(FinanceEntryModel.amount))
            .where(FinanceEntryModel.reverses_id.in_([entry.id for entry in entries]))
            .group_by(FinanceEntryModel.reverses_id)
        ).all()
    )
    views = []
    for entry in entries:
        moves = {posting.account: posting.amount for posting in entry.postings}
        if account is not None:
            effect = -moves[account]
        else:
            effect = moves.get(Account.RECEIVABLE, moves.get(Account.PAYABLE, 0))
            effect = effect if Account.PAYABLE in moves else -effect
        refundable = entry.amount - returned.get(entry.id, 0)
        views.append(
            EntryRead(
                id=entry.id,
                kind=EntryKind(entry.kind),
                effect=effect,
                method=Method(entry.method) if entry.method else None,
                reference=entry.reference,
                reason=entry.reason,
                occurred_on=entry.occurred_on,
                receipt_number=entry.receipt_number,
                reverses_id=entry.reverses_id,
                refundable=refundable if entry.kind == EntryKind.RECEIPT else 0,
                undoable=entry.kind in UNDOABLE and not (entry.reverses_id or entry.id in returned),
                author_name=entry.author.name,
                created_at=entry.created_at,
            )
        )
    return views
