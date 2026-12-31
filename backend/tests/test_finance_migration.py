"""A v1.7.0 entrega as capacidades certas, e a volta não apaga lançamento de ninguém."""

from __future__ import annotations

import pytest
import sqlalchemy as sa
from test_organizations_migration import _run, url  # noqa: F401  (fixture dos dois bancos)
from test_portal_migration import _insert
from test_records_migration import _fill

BEFORE = "de5f60718293"


def _capabilities(engine: sa.Engine) -> dict[int, set[str]]:
    users = sa.table("users", sa.column("id", sa.Integer), sa.column("capabilities", sa.JSON))
    with engine.connect() as connection:
        rows = connection.execute(sa.select(users)).all()
    return {row.id: set(row.capabilities or []) for row in rows}


def test_who_runs_the_desk_receives_and_who_runs_the_clinic_manages(url: str) -> None:  # noqa: F811
    _run(url, "upgrade", BEFORE)
    engine = sa.create_engine(url)
    _fill(engine)
    before = _capabilities(engine)
    _run(url, "upgrade", "head")
    for user, held in _capabilities(engine).items():
        desk = bool({"schedule.manage", "organization.manage"} & before[user])
        assert ("finance.receive" in held) is desk
        assert ("finance.manage" in held) is ("organization.manage" in before[user])
    _run(url, "downgrade", BEFORE)
    assert _capabilities(engine) == before
    engine.dispose()


def test_going_back_refuses_while_there_is_an_entry(url: str) -> None:  # noqa: F811
    _run(url, "upgrade", "head")
    engine = sa.create_engine(url)
    _fill(engine)
    _insert(
        engine, "finance_entries", id=1, institution_id="demo", kind="receipt", amount=1,
        created_by_user_id=4,
    )  # fmt: skip
    with pytest.raises(AssertionError, match="1 lançamentos financeiros"):
        _run(url, "downgrade", BEFORE)
    assert sa.inspect(engine).has_table("finance_entries")
    engine.dispose()
