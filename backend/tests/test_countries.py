"""País da organização: ponto de partida, documentos, moeda, idioma e origem da regra."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from test_clinic_operations import Clinic, clinic  # noqa: F401  (fixture)
from test_clinical_decision_orchestrator import evaluate, medication, user
from test_organizations import Person, clinic_admin, operator  # noqa: F401  (fixtures)

from app.database.models import InstitutionModel, PatientIdentifierModel
from app.domain.alert import PrescriptionStatus
from app.domain.clinical_decision import DecisionStatus
from app.domain.country import PROFILES, Country, is_well_formed
from app.services.patient_identifier_service import (
    PatientIdentifierService,
    normalize_identifier_type,
)
from app.services.record_starters import starters


def _new(operator: Person, **extra):  # noqa: F811
    body = {
        "id": "consulta-ficticia",
        "name": "Consulta Ficticia",
        "kind": "psychology",
        "plan": "complete",
        "admin_name": "Persona Ficticia",
        "admin_email": "persona@test.local",
    }
    return operator.post("/api/platform/organizations", json=body | extra)




# Cadastro ---------------------------------------------------------------------------------------


def test_a_country_fills_the_language_and_the_time_zone(operator) -> None:  # noqa: F811
    created = _new(operator, country="ES")
    assert created.status_code == 201, created.text
    organization = created.json()["organization"]
    assert (organization["country"], organization["locale"], organization["timezone"]) == (
        "ES", "es-ES", "Europe/Madrid",
    )  # fmt: skip


def test_the_country_does_not_impose_the_language(operator) -> None:  # noqa: F811
    organization = _new(
        operator, country="ES", locale="en-US", timezone="Atlantic/Canary"
    ).json()["organization"]
    assert (organization["locale"], organization["timezone"]) == ("en-US", "Atlantic/Canary")


def test_without_a_country_nothing_changes_for_who_is_in_brazil(operator) -> None:  # noqa: F811
    organization = _new(operator).json()["organization"]
    assert (organization["country"], organization["locale"], organization["timezone"]) == (
        "BR", "pt-BR", "America/Sao_Paulo",
    )  # fmt: skip


def test_an_unknown_country_is_refused(operator) -> None:  # noqa: F811
    assert _new(operator, country="XX").status_code == 422


def test_changing_the_country_keeps_language_and_time_zone(clinic_admin) -> None:  # noqa: F811
    before = clinic_admin.get("/api/organization").json()
    after = clinic_admin.patch("/api/organization", json={"country": "ES"}).json()
    assert (before["has_local_catalog"], after["has_local_catalog"]) == (True, False)
    assert after["country"] == "ES"
    assert (after["locale"], after["timezone"]) == (before["locale"], before["timezone"])


def test_the_list_of_countries_says_nobody_reviewed_it(clinic_admin) -> None:  # noqa: F811
    answer = clinic_admin.get("/api/organization/countries").json()
    assert answer["version"] and answer["reviewed"] is False
    assert {item["country"] for item in answer["items"]} == {"BR", "ES", "US", "ZZ"}
    assert [item["country"] for item in answer["items"] if item["has_local_catalog"]] == ["BR"]


# Documentos -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "value", "good"),
    [
        ("DNI", "12345678Z", True),
        ("DNI", "12345678-z", True),
        ("DNI", "12345678A", False),
        ("DNI", "1234567Z", False),
        ("DNI", "00000000T", True),
        ("NIE", "X1234567L", True),
        ("NIE", "Y1234567X", True),
        ("NIE", "Z1234567R", True),
        ("NIE", "X1234567X", False),
        ("NIE", "X1234567A", False),
        ("NIE", "12345678Z", False),
        ("CPF", "529.982.247-25", True),
        ("CPF", "529.982.247-24", False),
        ("CPF", "529.982.247-35", False),
        ("CPF", "111.111.111-11", False),
        ("CPF", "12345671300", True),
        ("CPF", "12345678917", False),
        ("CNS", "812345678901003", True),
        ("CNS", "912345678901018", True),
        ("DNI", "00000000Z", False),
        ("CPF", "5299822472", False),
        ("CNS", "700000000000005", True),
        ("CNS", "123456789012003", True),
        ("CNS", "298765432109007", True),
        ("CNS", "800000000012350", False),
        ("CNS", "700000000000006", False),
        ("CNS", "300000000000000", False),
        ("CNS", "٧00000000000005", False),
        ("passport", "AB123", True),
        ("passport", " - ", False),
    ],
)
def test_the_check_digit_of_each_document(kind: str, value: str, good: bool) -> None:
    assert is_well_formed(kind, value) is good


def test_the_catalog_is_local_only_in_brazil() -> None:
    assert [item for item in PROFILES if PROFILES[item].has_local_catalog] == [Country.BR]


def test_document_names_are_understood_in_any_case() -> None:
    assert [normalize_identifier_type(name) for name in ("dni", " Nie ", "cpf", "Passport")] == [
        "DNI", "NIE", "CPF", "passport",
    ]  # fmt: skip


def test_a_mistyped_document_is_refused_and_not_repeated(clinic) -> None:  # noqa: F811
    doctor = clinic.headers["doctor"]
    own = clinic.client.post(
        "/api/patients", headers=doctor, json={"name": "Eva Ficticia", "age": 30, "weight_kg": 60}
    ).json()["id"]

    def add(kind: str, value: str):
        return clinic.client.post(
            f"/api/patients/{own}/identifiers",
            headers=doctor,
            json={"identifier_type": kind, "identifier_value": value},
        )

    refused = add("DNI", "12345678A")
    assert refused.status_code == 400
    assert "12345678" not in refused.text
    accepted = add("DNI", "12345678Z")
    assert accepted.status_code == 201, accepted.text
    assert "12345678Z" not in accepted.text


def test_what_another_system_sent_enters_as_it_came(clinic, db_session) -> None:  # noqa: F811
    PatientIdentifierService(db_session).create(
        patient_id=clinic.ids["patient"], identifier_type="CPF", identifier_value="123"
    )
    assert db_session.query(PatientIdentifierModel).count() == 1


# Moeda, texto e regra ---------------------------------------------------------------------------


@pytest.mark.parametrize("country", list(Country))
def test_the_first_currency_is_the_one_of_the_country(
    clinic, db_session, country: Country  # noqa: F811
) -> None:
    db_session.get(InstitutionModel, "demo").country = country.value
    db_session.commit()
    answer = clinic.client.get("/api/finance/settings", headers=clinic.headers["admin"])
    assert answer.json()["currency"] == PROFILES[country].currency


def test_templates_in_spanish_keep_the_same_keys() -> None:
    def keys(locale: str):
        return [
            (item.key, [(s.key, [f.key for f in s.fields]) for s in item.form.sections])
            for item in starters(locale)
        ]

    assert keys("es-ES") == keys("pt-BR") == keys("en-US")
    psychology = next(item for item in starters("es-ES") if item.key == "evolucao_psicologia")
    assert psychology.title == "Historia clínica de psicología"
    assert [option.label for option in psychology.form.sections[0].fields[0].options] == [
        "Presencial", "A distancia",
    ]  # fmt: skip


def _professional(country: str) -> SimpleNamespace:
    person = user()
    person.institution = SimpleNamespace(country=country)
    return person


def test_a_rule_from_another_country_never_concludes_that_all_is_well() -> None:
    at_home = evaluate(user=_professional("BR")).envelope
    abroad = evaluate(user=_professional("ES")).envelope
    assert at_home.decision_status == DecisionStatus.EVALUATED_NO_ISSUE
    assert abroad.decision_status == DecisionStatus.REVIEW_REQUIRED
    assert abroad.prescription_status != PrescriptionStatus.RELEASED
    assert abroad.human_review_required is True
    assert "source_jurisdiction" in {item["module"] for item in abroad.coverage.not_evaluated}
    assert any("outro país" in action for action in abroad.required_actions)
    assert not any("outro país" in action for action in at_home.required_actions)


def test_a_local_rule_is_accepted_abroad_and_a_foreign_one_is_not_in_brazil() -> None:
    spanish = medication(source_jurisdiction="ES")
    assert (
        evaluate(user=_professional("ES"), medication=spanish).envelope.decision_status
        == DecisionStatus.EVALUATED_NO_ISSUE
    )
    assert (
        evaluate(user=_professional("BR"), medication=spanish).envelope.decision_status
        == DecisionStatus.REVIEW_REQUIRED
    )


def test_a_blocked_dose_stays_blocked_abroad() -> None:
    from test_clinical_decision_orchestrator import prescription

    abroad = evaluate(user=_professional("ES"), prescription=prescription(dose_mg=5000))
    assert abroad.envelope.decision_status == DecisionStatus.BLOCKED
