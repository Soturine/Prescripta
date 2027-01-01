"""No SQLite, a hora volta com fuso e a gravada em outro fuso vira UTC, como no PostgreSQL."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.database.models import Base, LoginThrottleModel
from app.database.session import build_engine

MOMENT = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def test_a_time_comes_back_as_the_same_instant_with_its_zone(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{(tmp_path / 'tempo.db').as_posix()}")
    Base.metadata.create_all(engine)
    there = timezone(timedelta(hours=-3))
    with Session(engine) as db:
        for name, moment in (("utc", MOMENT), ("sp", MOMENT.astimezone(there))):
            db.add(LoginThrottleModel(identifier_hash=name, window_started_at=moment))
        db.commit()
    column = LoginThrottleModel.window_started_at
    with Session(engine) as db:
        assert set(db.scalars(sa.select(column))) == {MOMENT}
        assert {value.utcoffset() for value in db.scalars(sa.select(column))} == {timedelta(0)}
        for asked in (MOMENT, MOMENT.astimezone(there)):
            assert db.scalar(sa.select(sa.func.count()).where(column == asked)) == 2
        assert db.scalar(sa.select(LoginThrottleModel.locked_until).limit(1)) is None
    engine.dispose()
