"""Paginação das listas que respondem um array: o total vai no cabeçalho `X-Total-Count`."""

from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Query, Response
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

TOTAL_HEADER = "X-Total-Count"


@dataclass(frozen=True)
class Page:
    response: Response
    limit: int
    offset: int

    def apply(self, db: Session, statement: Select[Any]) -> list[Any]:
        total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
        self.response.headers[TOTAL_HEADER] = str(total or 0)
        return list(db.scalars(statement.limit(self.limit).offset(self.offset)))


def _page(
    response: Response,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> Page:
    return Page(response, limit, offset)


PageParams = Annotated[Page, Depends(_page)]
