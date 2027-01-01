# ruff: noqa: F811 (fixtures importadas)
"""Uma lista maior não pode custar uma consulta a mais por item."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from conftest import new_member
from sqlalchemy import event
from test_clinical_records import world  # noqa: F401  (fixture)
from test_portal_content import Desk, desk  # noqa: F401  (fixture)

from app.database.connection_models import ApiConnectionModel
from app.database.models import PrescriptionAuditModel
from app.repositories.audit_repository import AuditRepository


def _people(desk: Desk, mark: str, amount: int) -> list[int]:
    db = desk.world.db
    found = [
        new_member(db, f"{mark}{number}@growth.test", name="Pessoa", role="medico")
        for number in range(amount)
    ]
    db.commit()
    return [person.id for person in found]


def _shares(desk: Desk, mark: str, amount: int) -> None:
    template = desk.world.template(title=f"Modelo {mark}")
    for _ in range(amount):
        desk.share("physio", record_id=desk.world.signed(template=template)["id"])


def _connections(desk: Desk, mark: str, amount: int) -> None:
    now = datetime.now(UTC)
    for user_id in _people(desk, mark, amount):
        desk.world.db.add(
            ApiConnectionModel(
                institution_id="demo", user_id=user_id, name="Sistema", purpose="Teste", scopes=[],
                token_sha256=f"{mark}-{user_id}", created_at=now,
                expires_at=now + timedelta(days=1),
            )
        )  # fmt: skip


def _checks(desk: Desk, mark: str, amount: int) -> None:
    for user_id in _people(desk, mark, amount):
        desk.world.db.add(
            PrescriptionAuditModel(
                patient_id=desk.world.patient_id, user_id=user_id, patient_name="Ana",
                medication_name="Teste", route="oral", status="liberado", risk_level="baixo",
                alerts=[{"severity": "alto"}, {"severity": "baixo"}, {"severity": "outro"}],
            )
        )  # fmt: skip


@pytest.mark.parametrize(
    ("grow", "who", "path"),
    [
        (_shares, "physio", "/portal-admin/patients/{patient}/shares"),
        (_shares, "admin", "/portal-admin/patients/{patient}/released"),
        (_connections, "admin", "/connections"),
        (_checks, "doctor", "/patients/{patient}/care-timeline"),
    ],
    ids=["liberados", "liberados-administracao", "conexoes", "linha-do-tempo"],
)
def test_more_items_do_not_cost_more_queries(
    desk: Desk, grow: Callable[[Desk, str, int], None], who: str, path: str
) -> None:
    db = desk.world.db
    statements: list[str] = []
    event.listen(
        db.get_bind(), "before_cursor_execute", lambda *call: statements.append(call[2])
    )

    def read() -> tuple[int, int]:
        db.commit()
        # Sem isto, o que já está na memória esconderia a consulta.
        db.expunge_all()
        statements.clear()
        found = desk.world.call(who, "GET", path.format(patient=desk.world.patient_id))
        return len(found["items"] if isinstance(found, dict) else found), len(statements)

    grow(desk, "a", 2)
    few, cost = read()
    grow(desk, "b", 6)
    assert read() == (few + 6, cost)


def test_the_panel_counts_alerts_without_reading_the_whole_check(desk: Desk) -> None:
    _checks(desk, "a", 3)
    db = desk.world.db
    db.commit()
    statements: list[str] = []
    event.listen(
        db.get_bind(), "before_cursor_execute", lambda *call: statements.append(call[2])
    )
    assert AuditRepository(db).alerts_by_severity()["alto"] == 3
    assert "clinical_snapshot" not in "".join(statements)
