"""O endereço que o programa de calendário lê. Sem sessão: vale o código do próprio endereço."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response, status

from app.database.session import DbSession
from app.services.calendar_feed import CalendarFeed

router = APIRouter(prefix="/calendar", tags=["clinic"])


@router.get("/{token}.ics", response_class=Response)
def read_calendar(token: Annotated[str, Path(max_length=100)], db: DbSession) -> Response:
    content = CalendarFeed(db).read(token)
    if content is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Calendário não encontrado.")
    return Response(
        content=content,
        media_type="text/calendar",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
