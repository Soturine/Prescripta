from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Select, String, and_, cast, func, or_, select
from sqlalchemy.orm import Session

from app.database.models import (
    AuditEventModel,
    PatientModel,
    PrescriptionAuditModel,
    UserModel,
)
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

        O evento pertence à instituição do autor. Sem autor (login negado, pedido público), vale a
        instituição gravada em `details`; sem nenhuma das duas ele só tem um identificador em hash.
        """

        statement = select(AuditEventModel)
        user = self.db.info.get("current_user")
        if user is None:
            return statement
        stated = AuditEventModel.details["institution_id"].as_string()
        return statement.where(
            or_(
                AuditEventModel.user_id.in_(
                    select(UserModel.id).where(UserModel.institution_id == user.institution_id)
                ),
                and_(
                    AuditEventModel.user_id.is_(None),
                    or_(stated.is_(None), stated == user.institution_id),
                ),
            )
        )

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
        date_from: datetime | None = None,
        date_to: datetime | None = None,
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
                    _icontains(AuditEventModel.user_name, user),
                    _icontains(AuditEventModel.user_email, user),
                    _icontains(cast(AuditEventModel.user_id, String), user),
                )
            )
        if date_from:
            statement = statement.where(AuditEventModel.created_at >= date_from)
        if date_to:
            statement = statement.where(AuditEventModel.created_at <= date_to)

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
                    _icontains(AuditEventModel.user_name, text),
                    _icontains(AuditEventModel.user_email, text),
                    _icontains(details_text, text),
                )
            )
        # O id desempata eventos do mesmo instante; sem ele a paginação repete ou pula linhas.
        order = (
            (AuditEventModel.created_at.asc(), AuditEventModel.id.asc())
            if sort.lower() == "asc"
            else (AuditEventModel.created_at.desc(), AuditEventModel.id.desc())
        )
        total = self.db.scalar(select(func.count()).select_from(statement.subquery())) or 0
        statement = statement.order_by(*order).offset((page - 1) * page_size).limit(page_size)
        items = list(self.db.scalars(statement))
        return (items, total) if include_total else items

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

    def list_prescription_checks(self) -> list[PrescriptionAuditModel]:
        return list(
            self.db.scalars(
                self._checks().order_by(PrescriptionAuditModel.checked_at.desc())
            )
        )

    def count(self) -> int:
        return self.db.scalar(select(func.count()).select_from(self._checks().subquery())) or 0

    def create_prescription_check(
        self, *, commit: bool = True, **values: object
    ) -> PrescriptionAuditModel:
        """Stage a prescription audit in the caller-owned transaction.

        ``commit`` is retained for source compatibility through v0.8.x but no
        longer commits. The request/application unit of work owns durability.
        """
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
        if commit:
            self.db.refresh(audit)
        return audit

    def create_event(self, *, commit: bool = True, **values: object) -> AuditEventModel:
        """Stage an event without crossing the caller's transaction boundary."""
        event = AuditEventModel(**values)
        self.db.add(event)
        self.db.flush()
        if commit:
            self.db.refresh(event)
        return event

    def alerts_by_severity(self) -> dict[str, int]:
        counters = {"baixo": 0, "moderado": 0, "alto": 0, "critico": 0}
        for audit in self.list_prescription_checks():
            for alert in audit.alerts or []:
                severity = alert.get("severity")
                if severity in counters:
                    counters[severity] += 1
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
