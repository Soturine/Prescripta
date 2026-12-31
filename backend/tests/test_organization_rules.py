"""Regras de plano, módulo, limite e estado, sem banco nem HTTP."""

from datetime import date

import pytest

from app.domain.organization import (
    MODULE_REQUIRES,
    PLANS,
    TRANSITIONS,
    Access,
    Module,
    OrganizationStatus,
    access_for,
    effective_limits,
    effective_modules,
)

BASE = {Module.SCHEDULING, Module.RECORDS, Module.PORTAL, Module.FINANCE}


@pytest.mark.parametrize(
    ("plan", "overrides", "expected"),
    [
        ("practice", None, BASE),
        ("practice", {}, BASE),
        ("complete", None, set(Module)),
        ("plano-antigo", {}, set()),
        ("practice", {"evidence": True}, BASE | {Module.EVIDENCE}),
        # Sem agenda não há portal nem cobrança.
        ("practice", {"scheduling": False}, {Module.RECORDS}),
        ("practice", {"telepatia": True, "ai": True}, BASE | {Module.AI}),
        # Ligar um módulo não liga em silêncio o que ele exige.
        ("practice", {"pharmacy": True}, BASE),
        ("practice", {"pharmacy": True, "medication_safety": True},
         BASE | {Module.MEDICATION_SAFETY, Module.PHARMACY}),
        ("complete", {"medication_safety": False},
         set(Module) - {Module.MEDICATION_SAFETY, Module.PHARMACY}),
        ("complete", {"evidence": False}, set(Module) - {Module.EVIDENCE, Module.RESEARCH}),
        ("complete", {"records": False},
         {Module.SCHEDULING, Module.PORTAL, Module.FINANCE, Module.STOCK, Module.EVIDENCE,
          Module.RESEARCH, Module.AI}),
    ],
)
def test_modules_of_a_plan(plan, overrides, expected) -> None:
    assert effective_modules(plan, overrides) == expected


def test_limits_can_be_changed_or_removed_for_one_organization() -> None:
    assert effective_limits("practice", None) == {
        "users": 5, "patients": 500, "document_storage_mb": 500
    }
    assert effective_limits("clinic", None) == {
        "users": 40,
        "patients": 10_000,
        "document_storage_mb": 10_000,
    }
    # Zero é um limite; `None` é a ausência dele.
    changed = effective_limits("practice", {"users": 0, "patients": None, "salas": 3})
    assert changed == {"users": 0, "document_storage_mb": 500}
    assert effective_limits("complete", {"users": 9}) == {"users": 9}
    assert effective_limits("complete", {}) == {}
    assert effective_limits("plano-antigo", None) == {}


@pytest.mark.parametrize(
    ("status", "trial", "expected"),
    [
        ("active", None, Access.FULL),
        ("active", date(2027, 1, 2), Access.FULL),
        ("active", date(2027, 1, 1), Access.FULL),
        ("active", date(2026, 12, 31), Access.READ_ONLY),
        ("suspended", None, Access.READ_ONLY),
        ("suspended", date(2027, 1, 2), Access.READ_ONLY),
        ("deletion_requested", None, Access.READ_ONLY),
        ("archived", None, Access.CLOSED),
        ("purged", None, Access.CLOSED),
        ("inventado", None, Access.CLOSED),
        ("", None, Access.CLOSED),
    ],
)
def test_access_by_status(status, trial, expected) -> None:
    assert access_for(status, date(2027, 1, 1), trial) is expected


def test_no_state_leads_to_erasure_or_back_from_it() -> None:
    """Apagar é só pela linha de comando, e não tem volta."""

    assert set(TRANSITIONS) == set(OrganizationStatus)
    assert TRANSITIONS[OrganizationStatus.PURGED] == frozenset()
    for origin, targets in TRANSITIONS.items():
        assert OrganizationStatus.PURGED not in targets
        assert origin not in targets
    # Organização arquivada precisa ser reaberta antes de ser suspensa.
    assert OrganizationStatus.SUSPENDED not in TRANSITIONS[OrganizationStatus.ARCHIVED]


def test_every_plan_is_consistent_and_every_module_belongs_to_one() -> None:
    assert set().union(*(plan.modules for plan in PLANS.values())) == set(Module)
    for name, plan in PLANS.items():
        assert effective_modules(name, None) == plan.modules
    assert all(module not in needs for module, needs in MODULE_REQUIRES.items())
