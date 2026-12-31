"""Listas longas vêm em páginas, com o total no cabeçalho, sem perder nem repetir itens."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.database.models import (
    ClinicalImportBatchModel,
    ClinicalSourceRecordModel,
    GeneratedReportModel,
)

MOMENT = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def headers(create_test_user, auth_headers, db_session: Session) -> dict[str, str]:
    owner = create_test_user(email="lista@test.local")
    other = create_test_user(email="outra@test.local", institution_id="hospital-b")
    for index in range(130):
        # Metade divide o mesmo instante: a ordem precisa de desempate para não repetir itens.
        moment = MOMENT + timedelta(minutes=index // 65)
        for user in (owner, other)[: 2 if index < 5 else 1]:
            db_session.add(
                GeneratedReportModel(
                    report_type="audit",
                    target_type="audit_events",
                    target_id=str(index),
                    generated_by_user_id=user.id,
                    institution_id=user.institution_id,
                    generated_at=moment,
                    template_version="1",
                    prescripta_version="1",
                    evidence_bundle_hash="0",
                )
            )
        batch = ClinicalImportBatchModel(
            source_system="teste",
            source_type="json",
            imported_by=owner.id,
            institution_id=owner.institution_id,
            status="pending_review",
            imported_at=moment,
        )
        db_session.add(batch)
        db_session.flush()
        db_session.add(
            ClinicalSourceRecordModel(
                batch_id=batch.id, record_type="patient"
            )
        )
    db_session.commit()
    return auth_headers("lista@test.local", "Admin@12345")


@pytest.mark.parametrize("path", ["/api/reports", "/api/integrations/imports"])
def test_pages_cover_everything_once_in_constant_queries(
    client: TestClient, db_session: Session, headers: dict[str, str], path: str
) -> None:
    first = client.get(path, headers=headers)
    assert first.status_code == 200
    assert len(first.json()) == 100
    assert first.headers["x-total-count"] == "130"
    seen = []
    for offset in range(0, 150, 50):
        page = client.get(path, headers=headers, params={"limit": 50, "offset": offset})
        seen.extend(item["id"] for item in page.json())
    assert len(seen) == len(set(seen)) == 130

    counts = []
    bind = db_session.get_bind()
    statements: list[str] = []
    event.listen(bind, "before_cursor_execute", lambda *call: statements.append(call[2]))
    for limit in (2, 100):
        statements.clear()
        client.get(path, headers=headers, params={"limit": limit})
        counts.append(len(statements))
    assert counts[0] == counts[1]


def test_browser_may_read_the_total(client: TestClient, headers: dict[str, str]) -> None:
    origin = "http://localhost:5173"
    answer = client.get("/api/reports", headers={**headers, "Origin": origin})
    assert "X-Total-Count" in answer.headers["access-control-expose-headers"]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 501}, {"offset": -1}])
def test_page_bounds_are_enforced(client: TestClient, headers: dict[str, str], params) -> None:
    assert client.get("/api/reports", headers=headers, params=params).status_code == 422
