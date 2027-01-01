from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict


def _moment(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    moment = date.fromisoformat(value) if len(value) == 10 else datetime.fromisoformat(value)
    if not 1900 <= moment.year <= 2100:
        # O dia seguinte a 9999-12-31 não existe, e a conta do fuso falharia depois.
        raise ValueError("ano fora do intervalo de 1900 a 2100")
    return moment


# Só o dia vale o dia inteiro, no fuso da organização; com hora, vale o instante.
DayOrMoment = Annotated[datetime | date, BeforeValidator(_moment)]


class AuditFilters(BaseModel):
    """Os mesmos na tela, nas exportações e no PDF: cada um traz exatamente o que foi mostrado."""

    user: str | None = None
    user_role: str | None = None
    patient: str | None = None
    medication: str | None = None
    active_ingredient: str | None = None
    protocol: str | None = None
    protocol_category: str | None = None
    protocol_severity: str | None = None
    protocol_version: str | None = None
    execution: str | None = None
    report_type: str | None = None
    action: str | None = None
    resource_type: str | None = None
    risk_level: str | None = None
    status: str | None = None
    severity: str | None = None
    ai_provider: str | None = None
    ai_model: str | None = None
    fallback_used: bool | None = None
    source: str | None = None
    jurisdiction: str | None = None
    specialty: str | None = None
    policy_type: str | None = None
    policy_strength: str | None = None
    dose_rule_id: str | None = None
    psychotropic_signal_code: str | None = None
    prescriber_policy_status: str | None = None
    credential_verification_status: str | None = None
    high_alert_category: str | None = None
    date_from: DayOrMoment | None = None
    date_to: DayOrMoment | None = None
    text: str | None = None
    sort: Literal["asc", "desc"] = "desc"

    def used(self) -> dict[str, Any]:
        return self.model_dump(exclude_defaults=True)

    def written(self) -> dict[str, Any]:
        """Para guardar no relatório e no evento de exportação."""

        return self.model_dump(mode="json", exclude_defaults=True)


class AuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    user_name: str | None
    user_role: str | None
    action: str
    resource_type: str
    resource_id: str | None
    created_at: datetime
    risk_level: str | None
    status: str | None
    details: dict


class AuditPage(BaseModel):
    items: list[AuditRead]
    page: int
    page_size: int
    total: int
    total_pages: int
    has_next: bool
    has_previous: bool
