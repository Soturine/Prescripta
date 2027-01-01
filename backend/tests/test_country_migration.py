"""A volta da v1.8.0 não transforma uma clínica de outro país em brasileira."""

from __future__ import annotations

import pytest
import sqlalchemy as sa
from test_organizations_migration import _run, url  # noqa: F401  (fixture dos dois bancos)
from test_records_migration import _fill

BEFORE = "0718293a4b5c"


def test_who_existed_is_brazilian_and_going_back_refuses_what_it_would_not_know(
    url: str,  # noqa: F811
) -> None:
    _run(url, "upgrade", BEFORE)
    engine = sa.create_engine(url)
    _fill(engine)
    _run(url, "upgrade", "head")
    with engine.begin() as connection:
        assert set(connection.scalars(sa.text("SELECT country FROM institutions"))) == {"BR"}
        connection.execute(sa.text("UPDATE institutions SET country = 'ES' WHERE id = 'demo'"))
    with pytest.raises(AssertionError, match="1 organizações fora do Brasil"):
        _run(url, "downgrade", BEFORE)
    with engine.begin() as connection:
        connection.execute(sa.text("UPDATE institutions SET country = 'BR'"))
    _run(url, "downgrade", BEFORE)
    columns = {column["name"] for column in sa.inspect(engine).get_columns("institutions")}
    assert "country" not in columns
    engine.dispose()
