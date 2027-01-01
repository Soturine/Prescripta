"""CDS Hooks 2.0, gancho `order-sign`: do pedido do outro sistema para a checagem que já existe.

Não decide nada. Lê o que veio, recusa o que não entende e nunca busca no `fhirServer` recebido.
Dose que não esteja escrita de forma simples e completa não é interpretada: vira aviso.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.integrations.mapping.assertion import Assertion
from app.integrations.mapping.fhir_mapper import FhirMappingService
from app.schemas.cds_schema import (
    CDSMedicationRequest,
    CDSPatientContext,
    CDSPrescriptionCheckAmongOrders,
)
from app.schemas.patient_schema import age_on_date

SERVICE_ID = "prescripta-order-sign"
MAX_ORDERS = 10
_ABOUT = "patient={{context.patientId}}"
_WEIGHT_CODE = "29463-7"
PREFETCH = {
    "patient": "Patient/{{context.patientId}}",
    "allergies": f"AllergyIntolerance?{_ABOUT}",
    "conditions": f"Condition?{_ABOUT}",
    "medications": f"MedicationStatement?{_ABOUT}&status=active",
    "weight": f"Observation?{_ABOUT}&code=http://loinc.org|{_WEIGHT_CODE}&_sort=-date&_count=1",
}
DISCOVERY = {
    "services": [
        {
            "hook": "order-sign",
            "id": SERVICE_ID,
            "title": "Prescripta: checagem de prescrição (demonstração)",
            "description": (
                "Confere dose, alergia e interação de medicamentos do catálogo brasileiro com "
                "regras fixas. Educacional: não autoriza nem bloqueia nada."
            ),
            "prefetch": PREFETCH,
            "usageRequirements": "Dados fictícios. Exige código de conexão com cds/order-sign.",
        }
    ]
}


class HookProblem(ValueError):
    """`code` 412 diz ao outro sistema que faltou mandar dado, como pede a especificação."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class Order:
    text: str
    # Vazio quando não deu para entender; `problem` diz por quê.
    check: CDSPrescriptionCheckAmongOrders | None = None
    problem: str | None = None


@dataclass
class Reading:
    orders: list[Order]
    # Partes do histórico que chegaram e não puderam ser entendidas.
    unclear: list[str] = field(default_factory=list)


def _resources(bundle: Any, kind: str) -> list[dict] | None:
    """`None` quando não veio, não é um pacote ou veio só a primeira página."""

    if not isinstance(bundle, dict) or bundle.get("resourceType") != "Bundle":
        return None
    links = bundle.get("link") or []
    if any(isinstance(link, dict) and link.get("relation") == "next" for link in links):
        return None
    entries = bundle.get("entry") or []
    if not isinstance(entries, list) or len(entries) > 200:
        return None
    found = [entry.get("resource") for entry in entries if isinstance(entry, dict)]
    return [item for item in found if isinstance(item, dict) and item.get("resourceType") == kind]


class HookReader:
    def __init__(self, today: date) -> None:
        self.today = today
        self.mapper = FhirMappingService()

    def read(self, body: dict[str, Any]) -> Reading:
        try:
            return self._read(body)
        except (AttributeError, KeyError, TypeError) as exc:
            # Campo com outro tipo no meio do FHIR: quem mandou precisa corrigir, nada é adivinhado.
            raise HookProblem(400, "O pedido tem um campo fora do formato FHIR R4.") from exc

    def _read(self, body: dict[str, Any]) -> Reading:
        context, prefetch = body.get("context"), body.get("prefetch")
        if body.get("hook") != "order-sign" or not isinstance(context, dict):
            raise HookProblem(400, "Só o gancho order-sign, com context, é atendido.")
        patient_id = str(context.get("patientId") or "")
        if not patient_id or not isinstance(prefetch, dict):
            raise HookProblem(412, "Envie context.patientId e prefetch: nada é buscado de volta.")
        patient = prefetch.get("patient")
        if not isinstance(patient, dict) or patient.get("resourceType") != "Patient":
            raise HookProblem(412, "Falta prefetch.patient.")
        if str(patient.get("id")) != patient_id:
            raise HookProblem(400, "O paciente enviado não é o do contexto.")

        unclear: list[str] = []
        history = {
            key: self._history(prefetch.get(source), kind, patient_id, key, unclear)
            for key, source, kind in (
                ("allergies", "allergies", "AllergyIntolerance"),
                ("conditions", "conditions", "Condition"),
                ("current_medications", "medications", "MedicationStatement"),
            )
        }
        about = CDSPatientContext(
            age=self._age(patient), weight_kg=self._weight(prefetch.get("weight"), patient_id)
        )
        drafts = _resources(context.get("draftOrders"), "MedicationRequest")
        if not drafts:
            raise HookProblem(400, "context.draftOrders não traz MedicationRequest.")
        if len(drafts) > MAX_ORDERS:
            raise HookProblem(400, f"No máximo {MAX_ORDERS} pedidos por vez.")
        orders = [self._order(draft, patient_id, about, history) for draft in drafts]
        for order in orders:
            if order.check:
                order.check.other_orders = [
                    other.text
                    for other, draft in zip(orders, drafts, strict=True)
                    if other is not order and other.text and not draft.get("doNotPerform")
                ]
        return Reading(orders, unclear)

    def _age(self, patient: dict) -> int:
        try:
            age = age_on_date(date.fromisoformat(str(patient.get("birthDate"))), self.today)
        except ValueError:
            age = -1
        if not 0 <= age <= 130:
            raise HookProblem(412, "Falta a data de nascimento completa em prefetch.patient.")
        return age

    @staticmethod
    def _about(resource: dict, patient_id: str) -> None:
        subject = resource.get("subject") or resource.get("patient") or {}
        reference = subject.get("reference") if isinstance(subject, dict) else None
        if str(reference or "").rsplit("Patient/", 1)[-1] != patient_id:
            raise HookProblem(400, "Um recurso enviado é de outro paciente ou não diz de quem é.")

    def _weight(self, bundle: Any, patient_id: str) -> float:
        for item in _resources(bundle, "Observation") or []:
            self._about(item, patient_id)
            quantity = item.get("valueQuantity") or {}
            coding = (item.get("code") or {}).get("coding") or []
            value = quantity.get("value")
            if (
                any(code.get("code") == _WEIGHT_CODE for code in coding if isinstance(code, dict))
                and item.get("status") in {"final", "amended", "corrected"}
                and quantity.get("code", quantity.get("unit")) == "kg"
                and type(value) in {int, float}
                and 0 < value <= 400
            ):
                return float(value)
        raise HookProblem(412, "Falta em prefetch.weight um peso confirmado, em kg.")

    def _history(
        self, bundle: Any, kind: str, patient_id: str, name: str, unclear: list[str]
    ) -> list[str] | None:
        """`None` é "não se sabe". Pacote vazio também: a ausência de registro não é um "não"."""

        items = _resources(bundle, kind)
        if not items:
            return None
        known, none_stated = [], False
        for item in items:
            self._about(item, patient_id)
            mapped = self.mapper.map_resource(item) or {}
            payload = mapped.get("mapped_payload", {})
            text = str(payload.get("original_value") or "").strip()
            state = payload.get("assertion")
            if state == Assertion.CURRENT and text:
                known.append(text)
            elif state == Assertion.NONE_KNOWN:
                none_stated = True
            elif state != Assertion.NOT_CURRENT:
                unclear.append(name)
        if known:
            return known
        return [] if none_stated and name not in unclear else None

    def _order(
        self, draft: dict, patient_id: str, about: CDSPatientContext, history: dict[str, Any]
    ) -> Order:
        self._about(draft, patient_id)
        concept = draft.get("medicationCodeableConcept") or {}
        codings = [item for item in concept.get("coding") or [] if isinstance(item, dict)]
        text = str(concept.get("text") or next((c.get("display") for c in codings), None) or "")
        order = Order(text.strip()[:120])
        if not order.text:
            order.problem = "O pedido não diz o nome do medicamento."
            return order
        try:
            dose = _simple_dose(draft)
            order.check = CDSPrescriptionCheckAmongOrders(
                patient=about,
                medication_request=CDSMedicationRequest(active_ingredient=order.text, **dose),
                **history,
            )
        except ValueError as exc:
            order.problem = str(exc) if isinstance(exc, HookDose) else "Pedido fora do formato."
        return order


class HookDose(ValueError):
    pass


# Tudo o que não está aqui muda o sentido da dose (se necessário, máximo, sequência, velocidade).
_DOSAGE_KEYS = {"text", "timing", "route", "doseAndRate", "patientInstruction", "id"}
_REPEAT_KEYS = {"frequency", "period", "periodUnit", "boundsDuration"}


def _simple_dose(draft: dict) -> dict[str, Any]:
    if draft.get("doNotPerform"):
        raise HookDose("O pedido é para não dar o medicamento.")
    dosages = draft.get("dosageInstruction") or []
    if len(dosages) != 1 or not isinstance(dosages[0], dict):
        raise HookDose("Só é conferido pedido com uma única instrução de dose.")
    dosage = dosages[0]
    if extra := set(dosage) - _DOSAGE_KEYS:
        raise HookDose(f"A dose usa partes que não são interpretadas: {', '.join(sorted(extra))}.")
    rates = dosage.get("doseAndRate") or []
    quantity = rates[0].get("doseQuantity") if len(rates) == 1 else None
    if not quantity or set(rates[0]) - {"doseQuantity", "type"}:
        raise HookDose("Falta uma dose única com quantidade.")
    amount, unit = quantity.get("value"), quantity.get("code", quantity.get("unit"))
    if type(amount) not in {int, float} or amount <= 0 or unit != "mg" or "comparator" in quantity:
        raise HookDose("A dose precisa vir em mg.")
    timing = dosage.get("timing") or {}
    repeat = timing.get("repeat") or {}
    if set(timing) - {"repeat"} or set(repeat) - _REPEAT_KEYS:
        raise HookDose("O horário usa partes que não são interpretadas.")
    frequency, period = repeat.get("frequency", 1), repeat.get("period")
    if type(frequency) is not int or type(period) is not int or period < 1:
        raise HookDose("A frequência precisa vir em números inteiros.")
    if repeat.get("periodUnit") == "h" and 24 % period == 0:
        frequency, period = frequency * 24 // period, 1
    elif repeat.get("periodUnit") != "d":
        period = None
    if period != 1:
        raise HookDose("A frequência precisa vir por dia ou em horas que dividem o dia.")
    route = dosage.get("route") or {}
    names = [route.get("text"), *(item.get("display") for item in route.get("coding") or [])]
    if not (name := next((str(item) for item in names if item), None)):
        raise HookDose("Falta a via.")
    dose = {
        "amount": str(amount), "amount_unit": "mg", "frequency_per_day": frequency, "route": name,
    }  # fmt: skip
    bounds = repeat.get("boundsDuration")
    if bounds:
        days = bounds.get("value")
        if bounds.get("code", bounds.get("unit")) != "d" or type(days) is not int:
            raise HookDose("A duração precisa vir em dias inteiros.")
        dose |= {"duration_value": days, "duration_unit": "day"}
    return {"dose": dose}
