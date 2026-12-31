"""Corpo lido como chegou, para conferir assinatura: ela é do texto exato, não do significado."""

from collections.abc import AsyncIterator, Callable

from fastapi import HTTPException, Request, status


def signed_body(limit: int) -> Callable[[Request], AsyncIterator[bytes]]:
    async def read(request: Request) -> AsyncIterator[bytes]:
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > limit:
                raise HTTPException(
                    status.HTTP_413_CONTENT_TOO_LARGE, detail="Aviso grande demais."
                )
        yield body

    return read
