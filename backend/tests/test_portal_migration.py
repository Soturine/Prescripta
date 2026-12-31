"""A volta da v1.6.0 não encerra o acesso de ninguém sem avisar."""

from __future__ import annotations

import pytest
import sqlalchemy as sa
from test_organizations_migration import NOW, _run, url  # noqa: F401  (fixture dos dois bancos)
from test_records_migration import _fill

BEFORE = "ab2c3d4e5f60"


def _insert(engine: sa.Engine, name: str, **values: object) -> None:
    from test_migrations_v086 import _filler

    metadata = sa.MetaData()
    metadata.reflect(engine, only=[name])
    table = metadata.tables[name]
    row = {
        column.name: _filler(column, NOW)
        for column in table.columns
        if not column.nullable and column.server_default is None
    }
    with engine.begin() as connection:
        connection.execute(table.insert().values(row | values))


def test_going_back_refuses_while_someone_still_has_access(url: str) -> None:  # noqa: F811
    _run(url, "upgrade", BEFORE)
    engine = sa.create_engine(url)
    _fill(engine)
    _run(url, "upgrade", "head")
    _insert(engine, "portal_accounts", id=1, institution_id="demo", login_sha256="a" * 64)
    link = {"institution_id": "demo", "account_id": 1, "patient_id": 1, "scopes": []}
    _insert(
        engine, "portal_links", id=1, relation="self", created_by_user_id=4, **link
    )
    with pytest.raises(AssertionError, match="1 acessos abertos no portal"):
        _run(url, "downgrade", BEFORE)
    assert sa.inspect(engine).has_table("portal_accounts")

    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE portal_links SET revoked_at = CURRENT_TIMESTAMP")
    _run(url, "downgrade", BEFORE)
    assert not sa.inspect(engine).has_table("portal_accounts")
    engine.dispose()


def test_nobody_but_the_patient_enters_without_a_basis_and_an_end(url: str) -> None:  # noqa: F811
    """A regra também está no banco: um caminho novo não consegue abrir acesso sem prazo."""

    _run(url, "upgrade", "head")
    engine = sa.create_engine(url)
    _fill(engine)
    _insert(engine, "portal_accounts", id=1, institution_id="demo", login_sha256="a" * 64)
    link = {"institution_id": "demo", "account_id": 1, "patient_id": 1, "created_by_user_id": 4}
    for limits in ({}, {"basis": "Documento conferido"}, {"valid_until": NOW}):
        with pytest.raises(sa.exc.IntegrityError):
            _insert(
                engine, "portal_links", relation="legal_representative", scopes=[], **link, **limits
            )
    engine.dispose()
