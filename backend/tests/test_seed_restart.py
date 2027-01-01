"""Reiniciar o servidor semeia de novo: nada pode mudar nem quebrar."""

from __future__ import annotations

from pathlib import Path

import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import Base, PatientModel
from app.database.seed import seed_demo_data

BACKEND = Path(__file__).resolve().parents[1]
CLOCKS = {"created_at", "updated_at"}


def _content(db: Session) -> dict[str, list]:
    db.expire_all()
    return {
        table.name: sorted(
            repr([(key, value) for key, value in row.items() if key not in CLOCKS])
            for row in db.execute(sa.select(table)).mappings()
        )
        for table in Base.metadata.sorted_tables
    }


def test_a_second_start_keeps_the_demo_data_identical(
    client: TestClient, db_session: Session, auth_headers
) -> None:
    seed_demo_data(db_session)
    before = _content(db_session)
    seed_demo_data(db_session)
    after = _content(db_session)
    assert {name for name in before if before[name] != after[name]} == set()
    listed = client.get(
        "/api/medications", headers=auth_headers("medico@prescripta.local", "Medico@12345")
    )
    assert listed.status_code == 200


def test_a_second_start_leaves_what_someone_wrote_about_a_patient(db_session: Session) -> None:
    seed_demo_data(db_session)
    patient = db_session.scalars(sa.select(PatientModel)).first()
    patient.allergies = ["Dipirona Sódica", "Dipirona Sódica"]
    db_session.commit()
    seed_demo_data(db_session)
    db_session.refresh(patient)
    assert patient.allergies == ["Dipirona Sódica", "Dipirona Sódica"]
