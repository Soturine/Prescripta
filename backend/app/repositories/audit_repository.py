from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import Select, String, cast, func, or_, select, true
from sqlalchemy.orm import Session, selectinload

from app.database.models import (
    AuditEventModel,
    PatientModel,
    PrescriptionAuditModel,
    UserModel,
)
from app.domain.clinic import zone
from app.services.canonical_json import json_compatible


class AuditRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list(self) -> list[AuditEventModel]:
        return list(
            self.db.scalars(self._visible().order_by(AuditEventModel.created_at.desc()))
        )

    def get_event(self, event_id: int) -> AuditEventModel | None:
        return self.db.scalar(self._visible().where(AuditEventModel.id == event_id))

    def _visible(self) -> Select[tuple[AuditEventModel]]:
        """Eventos da instituição de quem consulta.

        Sem instituição (login negado de e-mail que não existe) ele só tem um identificador em hash.
        """

        statement = select(AuditEventModel)
        user = self.db.info.get("current_user")
        if user is None:
            return statement
        return statement.where(
            or_(
                AuditEventModel.institution_id == user.institution_id,
                AuditEventModel.institution_id.is_(None),
            )
        )

    def _people(self, name: str) -> Select[tuple[int]]:
        """O evento guarda só o número de quem fez; o nome é procurado no cadastro."""

        found = select(UserModel.id).where(
            or_(_icontains(UserModel.name, name), _icontains(UserModel.email, name))
        )
        user = self.db.info.get("current_user")
        return found.where(UserModel.institution_id == user.institution_id) if user else found

    def _instant(self, moment: date) -> datetime:
        """Dia, ou hora sem fuso, segue o relógio da organização de quem pergunta."""

        if not isinstance(moment, datetime):
            moment = datetime.combine(moment, time.min)
        if moment.tzinfo is None:
            user = self.db.info.get("current_user")
            moment = moment.replace(tzinfo=zone(user.institution.timezone) if user else UTC)
        return moment.astimezone(UTC)

    def _checks(self) -> Select[tuple[PrescriptionAuditModel]]:
        statement = select(PrescriptionAuditModel)
        user = self.db.info.get("current_user")
        if user is None:
            return statement
        return statement.join(
            PatientModel, PatientModel.id == PrescriptionAuditModel.patient_id
        ).where(PatientModel.institution_id == user.institution_id)

    def list_filtered(
        self,
        *,
        user: str | None = None,
        user_role: str | None = None,
        patient: str | None = None,
        medication: str | None = None,
        active_ingredient: str | None = None,
        protocol: str | None = None,
        protocol_category: str | None = None,
        protocol_severity: str | None = None,
        protocol_version: str | None = None,
        execution: str | None = None,
        report_type: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        risk_level: str | None = None,
        status: str | None = None,
        severity: str | None = None,
        ai_provider: str | None = None,
        ai_model: str | None = None,
        fallback_used: bool | None = None,
        source: str | None = None,
        jurisdiction: str | None = None,
        specialty: str | None = None,
        policy_type: str | None = None,
        policy_strength: str | None = None,
        dose_rule_id: str | None = None,
        psychotropic_signal_code: str | None = None,
        prescriber_policy_status: str | None = None,
        credential_verification_status: str | None = None,
        high_alert_category: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        text: str | None = None,
        sort: str = "desc",
        page: int = 1,
        page_size: int = 100,
        include_total: bool = False,
    ) -> list[AuditEventModel] | tuple[list[AuditEventModel], int]:
        statement = self._visible()
        direct_filters = {
            AuditEventModel.user_role: user_role,
            AuditEventModel.action: action,
            AuditEventModel.resource_type: resource_type,
            AuditEventModel.risk_level: risk_level,
            AuditEventModel.status: status,
        }
        for column, expected in direct_filters.items():
            if expected:
                statement = statement.where(_icontains(column, expected))
        if user:
            statement = statement.where(
                or_(
                    AuditEventModel.user_id.in_(self._people(user)),
                    _icontains(cast(AuditEventModel.user_id, String), user),
                )
            )
        if date_from:
            statement = statement.where(AuditEventModel.created_at >= self._instant(date_from))
        if date_to and not isinstance(date_to, datetime):
            after = self._instant(date_to + timedelta(days=1))
            statement = statement.where(AuditEventModel.created_at < after)
        elif date_to:
            statement = statement.where(AuditEventModel.created_at <= self._instant(date_to))

        details_text = cast(AuditEventModel.details, String)
        detail_values = (
            patient,
            medication,
            active_ingredient,
            protocol,
            protocol_category,
            protocol_severity,
            protocol_version,
            execution,
            report_type,
            severity,
            ai_provider,
            ai_model,
            source,
            jurisdiction,
            specialty,
            policy_type,
            policy_strength,
            dose_rule_id,
            psychotropic_signal_code,
            prescriber_policy_status,
            credential_verification_status,
            high_alert_category,
        )
        for expected in detail_values:
            if expected:
                statement = statement.where(_icontains(details_text, expected))
        if fallback_used is not None:
            statement = statement.where(
                AuditEventModel.details["fallback_used"].as_boolean() == fallback_used
            )
        if text:
            statement = statement.where(
                or_(
                    _icontains(AuditEventModel.action, text),
                    _icontains(AuditEventModel.resource_type, text),
                    _icontains(AuditEventModel.resource_id, text),
                    AuditEventModel.user_id.in_(self._people(text)),
                    _icontains(details_text, text),
                )
            )
        # O id desempata eventos do mesmo instante; sem ele a paginação repete ou pula linhas.
        order = (
            (AuditEventModel.created_at.asc(), AuditEventModel.id.asc())
            if sort.lower() == "asc"
            else (AuditEventModel.created_at.desc(), AuditEventModel.id.desc())
        )
        total = self._total(statement)
        statement = statement.order_by(*order).offset((page - 1) * page_size).limit(page_size)
        items = list(self.db.scalars(statement.options(selectinload(AuditEventModel.author))))
        return (items, total) if include_total else items

    def _total(self, statement: Select[tuple[AuditEventModel]]) -> int:
        """Conta em duas partes: com `OR`, o banco percorre os eventos de todas as organizações."""

        user = self.db.info.get("current_user")
        owner = AuditEventModel.institution_id
        parts = [statement] if user is None else [
            statement.where(owner == user.institution_id), statement.where(owner.is_(None))
        ]  # fmt: skip
        counts = (
            select(func.count()).select_from(part.subquery()).scalar_subquery() for part in parts
        )
        return sum(self.db.execute(select(*counts)).one())

    def list_all_filtered(
        self,
        *,
        max_items: int = 10_000,
        **filters: Any,
    ) -> tuple[list[AuditEventModel], dict[str, int | bool]]:
        # Uma única leitura: páginas sucessivas repetiriam linhas quando chegam eventos novos.
        events, total = self.list_filtered(
            **filters, page=1, page_size=max_items, include_total=True
        )
        return events, {
            "total_available": total,
            "returned": len(events),
            "truncated": len(events) < total,
            "maximum_export_items": max_items,
        }

    def count(self) -> int:
        return self.db.scalar(select(func.count()).select_from(self._checks().subquery())) or 0

    def create_prescription_check(self, **values: object) -> PrescriptionAuditModel:
        """Stage a prescription audit in the caller-owned transaction."""

        for field in (
            "alerts",
            "dose_intelligence",
            "psychotropic_safety",
            "prescribing_policy",
            "dose_input",
            "clinical_decision",
            "clinical_snapshot",
        ):
            if field in values:
                values[field] = json_compatible(values[field])
        audit = PrescriptionAuditModel(**values)
        self.db.add(audit)
        self.db.flush()
        return audit

    def create_event(self, **values: object) -> AuditEventModel:
        """Stage an event without crossing the caller's transaction boundary."""
        event = AuditEventModel(**values)
        self.db.add(event)
        self.db.flush()
        return event

    def alerts_by_severity(self) -> dict[str, int]:
        counters = {"baixo": 0, "moderado": 0, "alto": 0, "critico": 0}
        # Contado no banco: o painel abre a cada entrada, e o histórico só cresce.
        spread = (
            func.json_array_elements
            if self.db.get_bind().dialect.name == "postgresql"
            else func.json_each
        )
        alert = spread(PrescriptionAuditModel.alerts).table_valued("value")
        severity = alert.c.value.op("->>")("severity")
        found = (
            self._checks()
            .join(alert, true())
            .with_only_columns(severity, func.count())
            .group_by(severity)
        )
        counters |= {name: count for name, count in self.db.execute(found) if name in counters}
        return counters


LIKE_ESCAPE = "\\"


def _icontains(column: Any, value: str) -> Any:
    """Busca por substring tratando `%`, `_` e a barra invertida do usuário como literais."""
    escaped = (
        value.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2)
        .replace("%", LIKE_ESCAPE + "%")
        .replace("_", LIKE_ESCAPE + "_")
    )
    return column.ilike(f"%{escaped}%", escape=LIKE_ESCAPE)
