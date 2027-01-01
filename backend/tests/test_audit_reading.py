"""O que a tela de auditoria mostra: quem fez, no dia certo, e o mesmo conjunto na exportação."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from conftest import new_member
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import AuditEventModel, InstitutionModel, UserModel

DAY = "2026-12-10"
# São Paulo está três horas atrás de UTC: o dia 10 da clínica vai das 3h às 3h em UTC.
MOMENTS = {
    "antes": datetime(2026, 12, 10, 2, 59, tzinfo=UTC),
    "começo": datetime(2026, 12, 10, 3, 0, tzinfo=UTC),
    "fim": datetime(2026, 12, 11, 2, 59, 59, tzinfo=UTC),
    "depois": datetime(2026, 12, 11, 3, 0, tzinfo=UTC),
}


@pytest.fixture
def admin(create_test_user, db_session: Session) -> UserModel:
    member = create_test_user(name="Ana Fictícia")
    db_session.get(InstitutionModel, "demo").timezone = "America/Sao_Paulo"
    db_session.commit()
    return member


@pytest.fixture
def headers(admin: UserModel, auth_headers) -> dict[str, str]:
    return auth_headers("admin@test.local", "Admin@12345")


def _event(db: Session, user: UserModel | None, action: str, **values) -> None:
    db.add(
        AuditEventModel(
            user_id=user.id if user else None,
            institution_id=user.institution_id if user else None,
            action=action,
            resource_type=values.pop("resource_type", "patient"),
            details=values.pop("details", {}),
            **values,
        )
    )


def _exported(reply) -> list[dict]:
    return json.loads(reply.content)["data"]["evidence_bundle"]["audit_result"]["events"]


@pytest.mark.parametrize(
    ("path", "read"),
    [
        ("/api/audit", lambda reply: reply.json()["items"]),
        (
            "/api/exports/audit-events.json",
            lambda reply: _exported(reply),
        ),
    ],
)
def test_the_last_day_counts_whole_and_follows_the_clock_of_the_clinic(
    client: TestClient, db_session: Session, admin: UserModel, headers, path, read
) -> None:
    for name, moment in MOMENTS.items():
        _event(db_session, admin, "stock.count", resource_id=name, created_at=moment)
    db_session.commit()

    def found(**params) -> set[str]:
        reply = client.get(path, headers=headers, params={"action": "stock.count"} | params)
        assert reply.status_code == 200, reply.text
        return {item["resource_id"] for item in read(reply)}

    assert found(date_from=DAY, date_to=DAY) == {"começo", "fim"}
    assert found(date_to=DAY) == {"antes", "começo", "fim"}
    assert found(date_from=DAY) == {"começo", "fim", "depois"}
    # Com hora escrita, vale o instante.
    assert found(date_to="2026-12-10T03:00:00Z") == {"antes", "começo"}


def test_a_date_that_does_not_exist_is_refused(client: TestClient, headers) -> None:
    far = ("9999-12-31", "0001-01-01T00:00:00+05:00")
    for value in ("2026-02-30", "ontem", *far):
        reply = client.get("/api/audit", headers=headers, params={"date_to": value})
        assert reply.status_code == 422
        assert reply.json()["detail"][0]["loc"] == ["query", "date_to"]


def test_the_reader_sees_and_finds_who_did_it_without_copying_names_into_the_event(
    client: TestClient, db_session: Session, admin: UserModel, headers
) -> None:
    stranger = new_member(
        db_session, "outra@test.local", "outra", name="Ana de Outra Clínica", role="admin"
    )
    db_session.flush()
    _event(db_session, admin, "stock.entry")
    _event(db_session, stranger, "stock.entry")
    _event(db_session, None, "stock.entry", details={"identifier_hash": "ab"})
    db_session.commit()

    def names(**params) -> list[str | None]:
        reply = client.get("/api/audit", headers=headers, params={"action": "stock.entry"} | params)
        found = reply.json()
        assert found["total"] == len(found["items"])
        return sorted((item["user_name"] for item in found["items"]), key=str)

    assert names() == ["Ana Fictícia", None]
    assert names(user="ana fict") == ["Ana Fictícia"]
    assert names(user="admin@test") == ["Ana Fictícia"]
    assert names(user="Outra Clínica") == []
    assert names(text="Fictícia") == ["Ana Fictícia"]
    # O nome é lido de quem fez; o evento guarda só o número.
    assert not {"user_name", "user_email"} & set(AuditEventModel.__table__.c.keys())


def test_the_export_takes_every_filter_of_the_screen(
    client: TestClient, db_session: Session, admin: UserModel, headers
) -> None:
    for source in ("anvisa", "demo_seed"):
        _event(db_session, admin, "evidence.search.execute", details={"source": source})
    db_session.commit()
    params = {"action": "evidence.search.execute", "source": "anvisa"}
    shown = client.get("/api/audit", headers=headers, params=params).json()["total"]
    exported = client.get("/api/exports/audit-events.json", headers=headers, params=params)
    assert shown == 1
    assert len(_exported(exported)) == shown
