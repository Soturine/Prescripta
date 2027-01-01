"""Estoque de insumos: validade, saldo que não fica negativo e movimento que não se apaga."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_organizations import Person

from app.database.stock_models import StockLotModel, StockMovementModel
from app.domain.stock import Lot, StockError, take
from app.domain.user import UserRole


def today() -> date:
    """Perguntado a cada uso: a suíte pode atravessar a meia-noite."""

    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()


def day(offset: int) -> str:
    return str(today() + timedelta(days=offset))


def test_what_expires_first_leaves_first_and_the_expired_never_leaves() -> None:
    today = date(2026, 6, 10)
    lots = [
        Lot(1, 5, None),
        Lot(2, 5, date(2026, 7, 1)),
        Lot(3, 5, date(2026, 6, 10)),
        Lot(4, 5, date(2026, 6, 9)),
        Lot(5, 0, date(2026, 6, 11)),
    ]
    assert take(lots, 12, today) == [(3, 5), (2, 5), (1, 2)]
    with pytest.raises(StockError):
        take(lots, 16, today)


@dataclass
class Shelf:
    keeper: Person
    nurse: Person
    db: Session
    item: int

    def post(self, path: str, body: Any, who: str = "keeper", key: str = ""):
        headers = {"Idempotency-Key": key} if key else {}
        return getattr(self, who).post(f"/api/stock/{path}", json=body, headers=headers)

    def ok(self, path: str, body: Any, **extra: Any) -> dict[str, Any]:
        answer = self.post(path, body, **extra)
        assert answer.status_code == 201, answer.text
        return answer.json()

    def refused(self, code: str, status: int, path: str, body: Any, **extra: Any) -> None:
        answer = self.post(path, body, **extra)
        assert (answer.status_code, answer.json()["detail"]["code"]) == (status, code), answer.text

    def enter(self, lot: str, quantity: int, expires: str | None = None, **extra: Any) -> dict:
        body = {"lot": lot, "quantity": quantity, "expires_on": expires}
        return self.ok(f"items/{self.item}/entries", body, **extra)

    def adds_up(self) -> bool:
        self.db.expire_all()
        sums = dict(self.db.execute(
            select(StockMovementModel.lot_id, func.sum(StockMovementModel.quantity)).group_by(
                StockMovementModel.lot_id
            )
        ).all())  # fmt: skip
        return all(
            sums.get(lot.id, 0) == lot.quantity for lot in self.db.scalars(select(StockLotModel))
        )


@pytest.fixture
def shelf(create_test_user, db_session: Session) -> Shelf:
    create_test_user(email="farmacia@s.test", role=UserRole.FARMACEUTICO)
    create_test_user(email="enfermagem@s.test", role=UserRole.ENFERMAGEM)
    keeper = Person("farmacia@s.test")
    body = {"sku": "luva-m", "name": "Luva M", "unit": "caixa", "minimum": 5}
    answer = keeper.post("/api/stock/items", json=body)
    assert answer.status_code == 201, answer.text
    assert answer.json()["sku"] == "LUVA-M"
    return Shelf(keeper, Person("enfermagem@s.test"), db_session, answer.json()["id"])


def test_a_use_takes_from_the_lot_that_expires_first(shelf: Shelf) -> None:
    shelf.enter("B", 10, day(90))
    shelf.enter("A", 4, day(5))
    item = shelf.ok(f"items/{shelf.item}/exits", {"quantity": 6}, who="nurse")
    assert {lot["code"]: lot["quantity"] for lot in item["lots"]} == {"A": 0, "B": 8}
    assert (item["available"], item["low"]) == (8, False)
    shelf.refused("not_enough", 409, f"items/{shelf.item}/exits", {"quantity": 9})
    assert shelf.ok(f"items/{shelf.item}/exits", {"quantity": 4})["low"] is True
    assert shelf.adds_up()


def test_what_expired_stays_apart_until_it_is_discarded(shelf: Shelf) -> None:
    lot = shelf.enter("VELHO", 3, day(1))["lots"][0]["id"]
    shelf.refused("already_expired", 422, f"items/{shelf.item}/entries",
                  {"lot": "X", "quantity": 1, "expires_on": day(-1)})  # fmt: skip
    shelf.db.get(StockLotModel, lot).expires_on = today() - timedelta(days=1)
    shelf.db.commit()
    item = shelf.keeper.get("/api/stock/items?show=expired").json()[0]
    assert (item["available"], item["expired"]) == (0, 3)
    shelf.refused("not_enough", 409, f"items/{shelf.item}/exits", {"quantity": 1})
    body = {"lot_id": lot, "quantity": 3, "reason": "Vencido"}
    assert shelf.ok(f"items/{shelf.item}/discards", body)["expired"] == 0
    shelf.refused("not_enough", 409, f"items/{shelf.item}/discards", body)
    assert shelf.adds_up()


def test_a_count_records_the_difference_and_a_movement_is_undone_once(shelf: Shelf) -> None:
    lot = shelf.enter("A", 10)["lots"][0]["id"]
    body = {"lot_id": lot, "counted": 7, "reason": "Contagem de junho"}
    assert shelf.ok(f"items/{shelf.item}/counts", body)["available"] == 7
    shelf.refused("count_matches", 409, f"items/{shelf.item}/counts", body)
    moves = shelf.keeper.get(f"/api/stock/movements?item_id={shelf.item}").json()
    assert [(move["kind"], move["quantity"]) for move in moves] == [("count", -3), ("entry", 10)]
    undo = {"reason": "Contei errado"}
    shelf.refused("not_enough", 409, f"movements/{moves[1]['id']}/undo", undo)
    assert shelf.ok(f"movements/{moves[0]['id']}/undo", undo)["available"] == 10
    shelf.refused("already_undone", 409, f"movements/{moves[0]['id']}/undo", undo)
    assert shelf.adds_up()


def test_the_same_request_counts_once_even_when_it_takes_from_two_lots(shelf: Shelf) -> None:
    shelf.enter("A", 2, day(5), key="entrada-0001")
    shelf.enter("A", 2, day(5), key="entrada-0001")
    shelf.enter("B", 2, day(9))
    path, body = f"items/{shelf.item}/exits", {"quantity": 3}
    first = shelf.ok(path, body, key="saida-00001")
    assert shelf.ok(path, body, key="saida-00001")["available"] == first["available"] == 1
    shelf.refused("idempotency_key_reused", 409, path, {"quantity": 1}, key="saida-00001")


def test_a_lot_has_one_expiry_and_a_code_has_one_item(shelf: Shelf) -> None:
    shelf.enter("A", 1, day(5))
    shelf.refused("lot_differs", 409, f"items/{shelf.item}/entries",
                  {"lot": "a", "quantity": 1, "expires_on": day(6)})  # fmt: skip
    shelf.refused("sku_exists", 409, "items", {"sku": "Luva-M", "name": "Outra", "unit": "un"})
    path = f"/api/stock/items/{shelf.item}"
    body = {"sku": "luva-m", "name": "Luva M", "unit": "caixa", "archived": True}
    assert shelf.keeper.put(path, json=body).json()["detail"]["code"] == "still_in_stock"


def test_a_wrong_expiry_is_corrected_once_the_lot_is_empty(shelf: Shelf) -> None:
    lot = shelf.enter("A", 5, day(400))["lots"][0]["id"]
    entry = shelf.keeper.get("/api/stock/movements").json()[0]["id"]
    shelf.ok(f"movements/{entry}/undo", {"reason": "Validade errada"})
    fixed = shelf.enter("A", 5, day(40))
    assert [(item["id"], item["expires_on"], item["quantity"]) for item in fixed["lots"]] == [
        (lot, day(40), 5)
    ]


def test_an_empty_lot_can_be_counted_until_it_expires(shelf: Shelf) -> None:
    lot = shelf.enter("A", 2, day(5))["lots"][0]["id"]
    item = shelf.ok(f"items/{shelf.item}/exits", {"quantity": 2})
    assert [(found["id"], found["quantity"]) for found in item["lots"]] == [(lot, 0)]
    count = {"lot_id": lot, "counted": 1, "reason": "Havia uma no armário"}
    assert shelf.ok(f"items/{shelf.item}/counts", count)["available"] == 1
    shelf.ok(f"items/{shelf.item}/exits", {"quantity": 1})
    shelf.db.get(StockLotModel, lot).expires_on = today() - timedelta(days=1)
    shelf.db.commit()
    assert shelf.keeper.get("/api/stock/items").json()[0]["lots"] == []


def test_an_archived_item_never_gets_quantity_back(shelf: Shelf) -> None:
    lot = shelf.enter("A", 2)["lots"][0]["id"]
    shelf.ok(f"items/{shelf.item}/exits", {"quantity": 2})
    gone = shelf.keeper.get("/api/stock/movements").json()[0]["id"]
    body = {"sku": "luva-m", "name": "Luva M", "unit": "caixa", "archived": True}
    assert shelf.keeper.put(f"/api/stock/items/{shelf.item}", json=body).status_code == 200
    shelf.refused("archived", 409, f"movements/{gone}/undo", {"reason": "Engano"})
    count = {"lot_id": lot, "counted": 1, "reason": "Achei uma"}
    shelf.refused("archived", 409, f"items/{shelf.item}/counts", count)


def test_who_uses_does_not_correct_and_another_organization_sees_nothing(
    shelf: Shelf, create_test_user
) -> None:
    lot = shelf.enter("A", 5)["lots"][0]["id"]
    for path, body in (
        ("items", {"sku": "x", "name": "Outro", "unit": "un"}),
        (f"items/{shelf.item}/entries", {"lot": "B", "quantity": 1}),
        (f"items/{shelf.item}/discards", {"lot_id": lot, "quantity": 1, "reason": "Teste"}),
        (f"items/{shelf.item}/counts", {"lot_id": lot, "counted": 1, "reason": "Teste"}),
        ("movements/1/undo", {"reason": "Teste"}),
    ):
        assert shelf.post(path, body, who="nurse").status_code == 403, path
    create_test_user(email="recepcao@s.test", role=UserRole.RECEPCAO)
    assert Person("recepcao@s.test").get("/api/stock/items").status_code == 403
    create_test_user(email="farmacia@o.test", role=UserRole.FARMACEUTICO, institution_id="outra")
    other = Person("farmacia@o.test")
    assert other.get("/api/stock/items").json() == []
    assert other.get(f"/api/stock/movements?item_id={shelf.item}").json() == []
    for path in (f"items/{shelf.item}/exits", "movements/1/undo"):
        body = {"quantity": 1} if "exits" in path else {"reason": "Teste"}
        assert other.post(f"/api/stock/{path}", json=body).status_code == 404


def test_two_people_never_take_the_same_unit(
    concurrent_database: None, shelf: Shelf
) -> None:
    shelf.enter("A", 3)
    barrier, codes = threading.Barrier(5), []

    def run() -> None:
        barrier.wait()
        codes.append(shelf.post(f"items/{shelf.item}/exits", {"quantity": 1}).status_code)

    threads = [threading.Thread(target=run) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(codes) == [201, 201, 201, 409, 409]
    assert shelf.adds_up()
