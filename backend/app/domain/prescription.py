from dataclasses import dataclass

from app.domain.alert import Alert, PrescriptionStatus, RiskLevel
from app.domain.dose import MedicationDoseInput


@dataclass(frozen=True)
class PrescriptionInput:
    dose: MedicationDoseInput
    indication: str | None = None
    professional_notes: str | None = None
    protocol_version_id: int | None = None
    condition_codes: tuple[str, ...] = ()
    second_review_id: int | None = None

    @property
    def route(self) -> str:
        return self.dose.route or "não informada"

    @property
    def duration_days(self) -> int | None:
        """Só a duração escrita em dias inteiros. Horas e minutos ficam em `duration_total_days`."""

        days = self.dose.duration_value
        if days is None or self.dose.duration_unit != "day" or days != days.to_integral_value():
            return None
        return int(days)

    @property
    def daily_total_mg(self) -> float | None:
        value = self.dose.daily_mass_mg
        return float(value) if value is not None else None

    @property
    def daily_upper_mg(self) -> float | None:
        value = self.dose.daily_mass_upper_mg
        return float(value) if value is not None else None

    @property
    def duration_total_days(self) -> float | None:
        value = self.dose.duration_days
        return float(value) if value is not None else None

    @property
    def cumulative_total_mg(self) -> float | None:
        value = self.dose.cumulative_mass_mg
        return float(value) if value is not None else None

    @property
    def cumulative_upper_mg(self) -> float | None:
        value = self.dose.cumulative_mass_upper_mg
        return float(value) if value is not None else None


@dataclass(frozen=True)
class PrescriptionResult:
    status: PrescriptionStatus
    risk_level: RiskLevel
    alerts: list[Alert]
    recommendation: str
    human_review_required: bool
    dose_summary: dict
    compatibility: dict
    clinical_context_graph: dict
