"""Um erro inesperado chega ao navegador como resposta que ele consegue ler, sem contar o motivo."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from app import main
from app.core.config import settings


def _fail() -> bool:
    raise RuntimeError("detalhe-interno")


def test_the_browser_can_read_the_error_and_the_request_number(monkeypatch, caplog) -> None:
    monkeypatch.setattr(main, "_usable", _fail)
    origin = settings.cors_origins[0]
    client = TestClient(main.app, raise_server_exceptions=False)
    with caplog.at_level(logging.ERROR):
        reply = client.get("/api/ready", headers={"Origin": origin})
    assert reply.status_code == 500
    assert reply.headers["access-control-allow-origin"] == origin
    assert reply.headers["x-request-id"]
    assert reply.json()["detail"]["code"] == "internal_error"
    assert "detalhe-interno" not in reply.text


def test_the_server_still_sees_the_error(monkeypatch) -> None:
    monkeypatch.setattr(main, "_usable", _fail)
    with pytest.raises(RuntimeError, match="detalhe-interno"):
        TestClient(main.app).get("/api/ready")
