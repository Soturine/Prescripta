"""Limites das regras puras do portal, sem banco."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.domain.instant import as_utc
from app.domain.portal import (
    ALL_SCOPES,
    MAX_REPRESENTATION,
    PortalError,
    Relation,
    Scope,
    check_link,
    link_is_active,
)

NOW = datetime(2026, 3, 10, 12, tzinfo=UTC)
INSTANT = timedelta(microseconds=1)
VISITS = frozenset({Scope.APPOINTMENTS})
OTHERS = [Relation.LEGAL_REPRESENTATIVE, Relation.AUTHORIZED]


def test_the_own_person_sees_everything_without_an_end() -> None:
    check_link(Relation.SELF, frozenset(list(Scope)), None, None, NOW)
    for scopes, until in ((VISITS, None), (ALL_SCOPES, NOW + INSTANT)):
        with pytest.raises(PortalError) as refused:
            check_link(Relation.SELF, scopes, until, "base", NOW)
        assert refused.value.code == "self_has_no_limits"


@pytest.mark.parametrize("relation", OTHERS)
@pytest.mark.parametrize("until", [NOW + INSTANT, NOW + MAX_REPRESENTATION])
def test_another_person_enters_within_the_limits(relation: Relation, until: datetime) -> None:
    check_link(relation, VISITS, until, "Termo conferido", NOW)
    check_link(relation, ALL_SCOPES, until, "Termo conferido", NOW)


@pytest.mark.parametrize("relation", OTHERS)
@pytest.mark.parametrize(
    ("scopes", "until", "basis", "code"),
    [
        (VISITS, NOW + INSTANT, None, "basis_required"),
        (VISITS, NOW + INSTANT, "  ", "basis_required"),
        (frozenset(), NOW + INSTANT, "Termo", "scope_required"),
        (VISITS, None, "Termo", "end_required"),
        (VISITS, NOW, "Termo", "end_required"),
        (VISITS, NOW - INSTANT, "Termo", "end_required"),
        (VISITS, NOW + MAX_REPRESENTATION + INSTANT, "Termo", "end_required"),
    ],
)
def test_another_person_needs_basis_scope_and_end(
    relation: Relation,
    scopes: frozenset[Scope],
    until: datetime | None,
    basis: str | None,
    code: str,
) -> None:
    with pytest.raises(PortalError) as refused:
        check_link(relation, scopes, until, basis, NOW)
    assert refused.value.code == code


def test_an_access_ends_exactly_at_its_time_or_when_someone_ends_it() -> None:
    assert link_is_active(None, None, NOW)
    assert link_is_active(NOW + INSTANT, None, NOW)
    assert not link_is_active(NOW, None, NOW)
    assert not link_is_active(NOW - INSTANT, None, NOW)
    assert not link_is_active(None, NOW, NOW)
    assert not link_is_active(NOW + INSTANT, NOW, NOW)


def test_a_stored_time_without_zone_is_utc() -> None:
    naive = NOW.replace(tzinfo=None)
    assert as_utc(naive) == NOW
    in_sao_paulo = as_utc(NOW.astimezone(timezone(timedelta(hours=-3))))
    assert (in_sao_paulo, in_sao_paulo.tzinfo) == (NOW, UTC)
