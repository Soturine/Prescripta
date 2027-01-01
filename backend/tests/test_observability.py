from __future__ import annotations

import json
import logging
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from app import main
from app.core.observability import metrics_snapshot
from app.domain.user import UserRole


def test_request_id_safe_log_and_bounded_metrics(
    client: TestClient, create_test_user, auth_headers, caplog
) -> None:
    email = "observability-admin@example.test"
    create_test_user(email=email, password="Admin@12345", role=UserRole.ADMIN)
    headers = auth_headers(email, "Admin@12345") | {"X-Request-ID": "release-test-123"}
    with caplog.at_level(logging.INFO, logger="prescripta.http"):
        health = client.get("/health?patient_name=NeverLogMe", headers=headers)
    assert health.status_code == 200
    assert health.headers["X-Request-ID"] == "release-test-123"
    log = next(
        json.loads(record.message) for record in caplog.records if record.name == "prescripta.http"
    )
    assert log["route"] == "/health"
    assert "NeverLogMe" not in json.dumps(log)
    assert set(log) == {"event", "request_id", "method", "route", "status_family", "duration_ms"}

    metrics = client.get("/api/metrics", headers=headers)
    assert metrics.status_code == 200
    assert metrics.json()["labels"] == ["method", "route_template", "status_family"]
    assert metrics.json()["tracing"] == "optional_not_configured"


def test_metrics_require_system_health_capability(
    client: TestClient, create_test_user, auth_headers
) -> None:
    email = "observability-nurse@example.test"
    create_test_user(email=email, password="Admin@12345", role=UserRole.ENFERMAGEM)
    assert client.get("/api/metrics", headers=auth_headers(email, "Admin@12345")).status_code == 403


def test_monitoring_reads_only_with_its_own_key(client: TestClient, monkeypatch) -> None:
    key = {"Authorization": "Bearer chave-ficticia-de-monitoramento"}
    assert client.get("/metrics", headers=key).status_code == 404
    monkeypatch.setattr(
        main, "settings", replace(main.settings, metrics_token="chave-ficticia-de-monitoramento")
    )
    assert client.get("/metrics").status_code == 404
    assert client.get("/metrics", headers={"Authorization": "Bearer outra"}).status_code == 404
    client.get("/api/patients/987654")
    client.post("/api/auth/login", json={"email": "x@example.test", "password": "errada"})
    page = client.get("/metrics", headers=key)
    assert page.status_code == 200
    assert "prescripta_ready 1" in page.text
    assert 'route="/patients/{patient_id}",status="4xx"' in page.text
    assert "987654" not in page.text
    # O alerta de senhas erradas procura exatamente este nome de rota.
    rules = (Path(__file__).parents[2] / "deploy/monitoring/alerts.yml").read_text("utf-8")
    assert 'route="/auth/login",status="4xx"' in rules
    assert 'route="/auth/login",status="4xx"' in page.text


def test_an_invented_method_does_not_create_a_counter(client: TestClient) -> None:
    for number in range(5):
        client.request(f"INVENTADO{number}", "/health")
    methods = {item["method"] for item in metrics_snapshot()["requests"]}
    assert "other" in methods
    assert not any(method.startswith("INVENTADO") for method in methods)
