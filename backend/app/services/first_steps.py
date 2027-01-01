"""O que falta para uma clínica nova começar a atender.

Cada passo é lido do que já existe no banco. Não há lista para marcar: o passo fecha quando o
trabalho foi feito, por esta tela ou por qualquer outra.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import ColumnElement, exists, select
from sqlalchemy.orm import Session

from app.database.clinic_models import (
    ClinicAvailabilityModel,
    ClinicLocationModel,
    ClinicServiceModel,
)
from app.database.models import UserModel
from app.database.portal_models import PortalTermModel
from app.domain.organization import Module
from app.services.message_channels import mail_is_on
from app.services.organization_service import modules_of


def first_steps(db: Session, user: UserModel) -> list[dict[str, Any]]:
    home, modules = user.institution_id, modules_of(user.institution)

    def there_is(model: Any, *conditions: ColumnElement[bool]) -> bool:
        return bool(db.scalar(select(exists().where(model.institution_id == home, *conditions))))

    steps = {"team": there_is(UserModel, UserModel.id != user.id, UserModel.is_active)}
    if Module.SCHEDULING in modules:
        steps |= {
            "location": there_is(ClinicLocationModel),
            "service": there_is(ClinicServiceModel),
            "hours": there_is(ClinicAvailabilityModel),
        }
    if Module.PORTAL in modules:
        steps["portal_term"] = there_is(PortalTermModel, PortalTermModel.retired_at.is_(None))
    if mail_is_on():
        steps["email"] = user.identity.email_confirmed_at is not None
    steps["second_factor"] = user.identity.mfa_enabled
    return [{"code": code, "done": done} for code, done in steps.items()]
