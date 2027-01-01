"""Dose em mg como a API a recebe e como as regras a leem, para testes que não tratam do formato."""

from app.domain.dose import MedicationDoseInput


def mg(amount: float, per_day: int, route: str = "oral", days: int | None = None) -> dict:
    dose = {"amount": amount, "amount_unit": "mg", "frequency_per_day": per_day, "route": route}
    return dose if days is None else dose | {"duration_value": days, "duration_unit": "day"}


def mg_dose(
    amount: float, per_day: int, route: str = "oral", days: int | None = None
) -> MedicationDoseInput:
    return MedicationDoseInput(**mg(amount, per_day, route, days))
