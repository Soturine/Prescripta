"""A leitura do pedido de outro sistema, sem API: o que se entende, o que falta, o que se recusa."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from app.integrations.adapters.fhir.cds_hooks import HookProblem, HookReader, Reading

TODAY = date(2026, 12, 31)
ABOUT = {"reference": "Patient/p1"}
ACTIVE = {"coding": [{"code": "active"}]}
Json = dict[str, Any]


def many(*items: Any, **extra: Any) -> Json:
    return {"resourceType": "Bundle", "entry": [{"resource": item} for item in items]} | extra


def draft(**extra: Any) -> Json:
    return {
        "resourceType": "MedicationRequest",
        "subject": ABOUT,
        "medicationCodeableConcept": {"text": "ficticina"},
        "dosageInstruction": [
            {
                "timing": {"repeat": {"frequency": 1, "period": 8, "periodUnit": "h"}},
                "route": {"text": "oral"},
                "doseAndRate": [{"doseQuantity": {"value": 100, "code": "mg"}}],
            }
        ],
    } | extra


def weight(value: Any = 70, **extra: Any) -> Json:
    return {
        "resourceType": "Observation", "status": "final", "subject": ABOUT,
        "code": {"coding": [{"code": "29463-7"}]}, "valueQuantity": {"value": value, "code": "kg"},
    } | extra  # fmt: skip


def allergy(text: str, **extra: Any) -> Json:
    return {
        "resourceType": "AllergyIntolerance", "patient": ABOUT, "clinicalStatus": ACTIVE,
        "code": {"text": text},
    } | extra  # fmt: skip


def read(*orders: Json, context: Json | None = None, **prefetch: Any) -> Reading:
    sent = {
        "patient": {"resourceType": "Patient", "id": "p1", "birthDate": "1980-12-31"},
        "weight": many(weight()),
    } | prefetch
    body = {
        "hook": "order-sign",
        "context": {"patientId": "p1", "draftOrders": many(*(orders or [draft()]))}
        | (context or {}),
        "prefetch": {name: value for name, value in sent.items() if value is not None},
    }
    return HookReader(TODAY).read(body)


def test_a_plain_order_is_read_whole() -> None:
    (order,) = read(allergies=many(allergy("Penicilina"), allergy("Dipirona"))).orders
    asked = order.check
    assert (order.text, order.problem) == ("ficticina", None)
    assert (asked.patient.age, asked.patient.weight_kg) == (46, 70)
    assert asked.allergies == ["Penicilina", "Dipirona"]
    assert (asked.conditions, asked.current_medications) == (None, None)
    dose = asked.medication_request
    assert (dose.dose.amount, dose.dose.frequency_per_day, dose.dose.route) == (100, 3, "oral")


@pytest.mark.parametrize(
    ("code", "why", "change"),
    [
        (412, "prefetch.patient", {"patient": None}),
        (412, "prefetch.patient", {"patient": {"resourceType": "Group", "id": "p1",
                                             "birthDate": "1980-12-31"}}),
        (412, "prefetch.patient", {"patient": {"resourceType": "Person", "id": "p1",
                                             "birthDate": "1980-12-31"}}),
        (400, "contexto", {"patient": {"resourceType": "Patient", "id": "p2"}}),
        (400, "contexto", {"patient": {"resourceType": "Patient", "id": "p0"}}),
        (412, "nascimento", {"patient": {"resourceType": "Patient", "id": "p1"}}),
        (412, "nascimento", {"patient": {"resourceType": "Patient", "id": "p1",
                                         "birthDate": "1980"}}),
        (412, "nascimento", {"patient": {"resourceType": "Patient", "id": "p1",
                                         "birthDate": "2027-01-01"}}),
        (412, "peso", {"weight": None}),
        (412, "peso", {"weight": many(weight(status="preliminary"))}),
        (412, "peso", {"weight": many(weight(0))}),
        (412, "peso", {"weight": many(weight(-70))}),
        (412, "peso", {"weight": many(weight(401))}),
        (412, "peso", {"weight": many(weight("70"))}),
        (412, "peso", {"weight": many(weight(valueQuantity={"value": 154, "code": "[lb_av]"}))}),
        (412, "peso", {"weight": many(weight(valueQuantity={"value": 7, "unit": "stone"}))}),
        (412, "peso", {"weight": many(weight(code={"coding": [{"code": "8302-2"}]}))}),
        (412, "peso", {"weight": many(weight(code={"coding": [{"code": "29463-6"}]}))}),
        (412, "nascimento", {"patient": {"resourceType": "Patient", "id": "p1",
                                         "birthDate": "1895-12-31"}}),
        (400, "fora do formato", {"weight": many(weight(code="29463-7"))}),
        (400, "outro paciente", {"weight": many(weight(subject={"reference": "Patient/p2"}))}),
        (400, "outro paciente", {"allergies": many(allergy("x", patient=None))}),
        (412, "nada é buscado", {"context": {"patientId": ""}}),
        (400, "draftOrders", {"context": {"draftOrders": many()}}),
        (400, "No máximo 10", {"context": {"draftOrders": many(*[draft()] * 11)}}),
        (400, "outro paciente",
         {"context": {"draftOrders": many(draft(subject={"reference": "Patient/p2"}))}}),
        (400, "draftOrders", {"context": {"draftOrders": many(*[draft()] * 201)}}),
    ],
)  # fmt: skip
def test_what_is_essential_or_mixed_is_refused(code: int, why: str, change: Json) -> None:
    with pytest.raises(HookProblem, match=why) as refused:
        read(**change)
    assert refused.value.code == code


@pytest.mark.parametrize(
    "body", [{}, {"hook": "patient-view", "context": {}}, {"hook": "order-sign", "context": []}]
)
def test_only_this_hook_is_answered(body: Json) -> None:
    with pytest.raises(HookProblem, match="order-sign") as refused:
        HookReader(TODAY).read(body)
    assert refused.value.code == 400


def test_the_limits_themselves_are_accepted() -> None:
    assert len(read(*[draft()] * 10).orders) == 10
    assert read(weight=many(weight(400))).orders[0].check.patient.weight_kg == 400
    newborn = {"resourceType": "Patient", "id": "p1", "birthDate": "2026-12-31"}
    assert read(patient=newborn).orders[0].check.patient.age == 0
    oldest = {"resourceType": "Patient", "id": "p1", "birthDate": "1896-12-31"}
    assert read(patient=oldest).orders[0].check.patient.age == 130
    assert read(weight=many(weight(0.6))).orders[0].check.patient.weight_kg == 0.6
    # O primeiro peso não serve, o segundo sim.
    assert read(weight=many(weight(0), weight(61.5))).orders[0].check.patient.weight_kg == 61.5


NOTHING = {"coding": [{"system": "http://snomed.info/sct", "code": "716186003"}]}
none_known = allergy("x", code=NOTHING | {"text": "No known allergy"})


@pytest.mark.parametrize(
    ("sent", "expected", "unclear"),
    [
        (None, None, []),
        (many(), None, []),
        ({"resourceType": "OperationOutcome"}, None, []),
        (many(allergy("Penicilina"), resourceType="Bag"), None, []),
        (many(allergy("Penicilina"), resourceType="List"), None, []),
        (many(allergy("Penicilina"), link=[{"relation": "next"}]), None, []),
        (many(allergy("Penicilina"), link=[{"relation": "self"}]), ["Penicilina"], []),
        (many(allergy("Penicilina"), link=[{"relation": "last"}]), ["Penicilina"], []),
        (many(*[allergy("Penicilina")] * 201), None, []),
        (many(allergy("Penicilina"), *[{"resourceType": "Provenance"}] * 199),
         ["Penicilina"], []),
        (many(allergy("Penicilina"), "texto solto", {"resourceType": "Aaa"}), ["Penicilina"], []),
        (many(none_known), [], []),
        (many(none_known, allergy("Penicilina")), ["Penicilina"], []),
        (many(allergy("Penicilina", clinicalStatus={"coding": [{"code": "resolved"}]})), None, []),
        (many(allergy("Nega alergia a algo")), None, ["allergies"]),
        (many(none_known, allergy("Nega alergia a algo")), None, ["allergies"]),
    ],
)
def test_silence_is_never_a_no(sent: Any, expected: list[str] | None, unclear: list[str]) -> None:
    reading = read(allergies=sent)
    assert reading.orders[0].check.allergies == expected
    assert reading.unclear == unclear


def _changed(where: tuple[str, ...], value: Any) -> Json:
    order = draft()
    target = order["dosageInstruction"][0]
    for key in where[:-1]:
        target = target[key]
    target[where[-1]] = value
    return order


@pytest.mark.parametrize(
    ("where", "value", "why"),
    [
        (("asNeededBoolean",), True, "não são interpretadas"),
        (("doseAndRate",), [], "única"),
        (("doseAndRate",), [{"doseRange": {}}], "única"),
        (("doseAndRate",), [{"doseQuantity": {"value": 1, "code": "mg"}}] * 2, "única"),
        (("doseAndRate",), [{"doseQuantity": {"value": -1, "code": "mg"}}], "mg"),
        (("doseAndRate",), [{"doseQuantity": {"value": 1, "code": "mg"}, "rateRatio": {}}],
         "única"),
        (("doseAndRate",), [{"doseQuantity": {"value": 1, "code": "g"}}], "mg"),
        (("doseAndRate",), [{"doseQuantity": {"value": 1, "unit": "tablet"}}], "mg"),
        (("doseAndRate",), [{"doseQuantity": {"value": 0, "code": "mg"}}], "mg"),
        (("doseAndRate",), [{"doseQuantity": {"value": 1, "code": "mg", "comparator": "<"}}], "mg"),
        (("timing",), {"code": {"text": "BID"}}, "horário"),
        (("timing", "repeat", "when"), ["CM"], "horário"),
        (("timing", "repeat"), {"frequency": 1.5, "period": 1, "periodUnit": "d"}, "inteiros"),
        (("timing", "repeat"), {"frequency": 1, "period": 0, "periodUnit": "h"}, "inteiros"),
        (("timing", "repeat"), {"frequency": 1, "period": 7, "periodUnit": "h"}, "por dia"),
        (("timing", "repeat"), {"frequency": 1, "period": 2, "periodUnit": "d"}, "por dia"),
        (("timing", "repeat"), {"frequency": 1, "period": 1, "periodUnit": "wk"}, "por dia"),
        (("timing", "repeat"), {"frequency": 1, "period": 1, "periodUnit": "a"}, "por dia"),
        (("route",), {}, "via"),
        (("timing", "repeat", "boundsDuration"), {"value": 1, "code": "wk"}, "duração"),
        (("timing", "repeat", "boundsDuration"), {"value": 1, "code": "a"}, "duração"),
        (("timing", "repeat", "boundsDuration"), {"value": 1.5, "code": "d"}, "duração"),
    ],
)  # fmt: skip
def test_a_dose_that_is_not_plain_says_why(where: tuple[str, ...], value: Any, why: str) -> None:
    (order,) = read(_changed(where, value)).orders
    assert order.check is None
    assert why in order.problem


@pytest.mark.parametrize(
    ("where", "value", "expected"),
    [
        (("doseAndRate",), [{"doseQuantity": {"value": 0.5, "code": "mg"}}], {"amount": "0.5"}),
        (("timing", "repeat"), {"frequency": 2, "period": 1, "periodUnit": "d"},
         {"frequency_per_day": 2}),
        (("timing", "repeat"), {"frequency": 1, "period": 1, "periodUnit": "h"},
         {"frequency_per_day": 24}),
        (("timing", "repeat"), {"period": 24, "periodUnit": "h"}, {"frequency_per_day": 1}),
        (("timing", "repeat"), {"frequency": 2, "period": 12, "periodUnit": "h"},
         {"frequency_per_day": 4}),
        (("timing", "repeat", "boundsDuration"), {"value": 7, "code": "d"},
         {"duration_value": "7", "duration_unit": "day"}),
    ],
)  # fmt: skip
def test_a_plain_dose_keeps_its_numbers(where: tuple[str, ...], value: Any, expected: Json) -> None:
    request = read(_changed(where, value)).orders[0].check.medication_request
    dose = request.dose.model_dump(mode="json")
    assert {name: dose[name] for name in expected} == expected


@pytest.mark.parametrize(
    ("order", "why"),
    [
        (draft(doNotPerform=True), "não dar"),
        (draft(dosageInstruction=[]), "única instrução"),
        (draft(dosageInstruction=[{}, {}]), "única instrução"),
        (draft(medicationCodeableConcept={}), "nome"),
    ],
)
def test_an_order_that_cannot_be_checked_says_why(order: Json, why: str) -> None:
    (found,) = read(order).orders
    assert found.check is None
    assert why in found.problem


def test_the_name_may_come_only_in_the_coding() -> None:
    coded = draft(medicationCodeableConcept={"coding": [{"code": "1"}, {"display": "Outra"}]})
    assert read(coded).orders[0].problem == "O pedido não diz o nome do medicamento."
    coded = draft(medicationCodeableConcept={"coding": [{"display": " Ficticina "}]})
    assert read(coded).orders[0].text == "Ficticina"
    long = draft(medicationCodeableConcept={"text": "f" * 200})
    assert read(long).orders[0].text == "f" * 120


def test_other_orders_count_and_a_forbidden_one_does_not() -> None:
    names = [draft(medicationCodeableConcept={"text": name}) for name in ("a1", "b2", "c3")]
    names[2]["doNotPerform"] = True
    first, second, third = read(*names).orders
    assert (first.check.other_orders, second.check.other_orders) == (["b2"], ["a1"])
    assert third.check is None


def test_the_same_order_twice_counts_twice() -> None:
    first, second = read(draft(), draft()).orders
    assert first.check.other_orders == second.check.other_orders == ["ficticina"]
