"""Quem recebe "deu certo" precisa poder contar com isso: a gravação termina antes da resposta."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.main import app


def _walk(dependant: Dependant) -> Iterator[Dependant]:
    for inner in dependant.dependencies:
        yield inner
        yield from _walk(inner)


def _routes(routes) -> Iterator[APIRoute]:
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        else:
            yield from _routes(getattr(route, "routes", ()))


def test_every_route_saves_before_it_answers() -> None:
    late = {
        f"{sorted(route.methods)} {route.path}"
        for route in _routes(app.routes)
        for inner in _walk(route.dependant)
        if inner.call is get_db and inner.scope != "function"
    }
    assert late == set()


def test_a_save_that_fails_is_not_announced_as_done(create_test_user, auth_headers) -> None:
    create_test_user()
    headers = auth_headers("admin@test.local", "Admin@12345")
    quiet = TestClient(app, raise_server_exceptions=False)

    def fail(session: Session) -> None:
        raise OperationalError("COMMIT", {}, Exception("disco cheio"))

    event.listen(Session, "before_commit", fail)
    try:
        answer = quiet.post(
            "/api/stock/items", headers=headers,
            json={"sku": "X-1", "name": "Item", "unit": "caixas", "minimum": 0},
        )  # fmt: skip
    finally:
        event.remove(Session, "before_commit", fail)
    assert answer.status_code >= 500
    # Nada ficou gravado: a lista continua vazia.
    assert quiet.get("/api/stock/items", headers=headers).json() == []
