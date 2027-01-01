"""Liga a API do Prescripta dentro do navegador (Pyodide), só para a demonstração.

As regras clínicas são as do projeto, sem cópia nem alteração. Aqui só entra o que o navegador não
tem: threads, processos, criptografia nativa e as bibliotecas estatísticas da Pesquisa.
"""

import asyncio
import base64
import os
import sys
import types

os.environ.update(
    PRESCRIPTA_ENV="development",
    PRESCRIPTA_DATABASE_URL="sqlite:////tmp/demo.db",
    PRESCRIPTA_AI_ENABLE_EXTERNAL_CALLS="false",
    # Vazio: ninguém grava chave nem provedor de IA pela demonstração.
    PRESCRIPTA_PLATFORM_INSTITUTION_ID="",
)


def module(name: str, **members: object) -> None:
    sys.modules[name] = types.ModuleType(name)
    vars(sys.modules[name]).update(members, __version__="0")


def unavailable(*_: object, **__: object) -> None:
    from fastapi import HTTPException

    raise HTTPException(503, "Esta função não está disponível na demonstração no navegador.")


class InvalidToken(Exception):
    pass


class Fernet:
    """Sem sigilo de propósito: só há dado fictício, na memória da própria aba."""

    def __init__(self, _key: bytes) -> None:
        pass

    def encrypt(self, data: bytes) -> bytes:
        return b"demo:" + base64.urlsafe_b64encode(data)

    def decrypt(self, token: bytes | str) -> bytes:
        raw = token.encode() if isinstance(token, str) else token
        if not raw.startswith(b"demo:"):
            raise InvalidToken
        return base64.urlsafe_b64decode(raw[5:])


import jwt  # noqa: E402, F401  (antes do substituto: usa a biblioteca só quando ela existe)

module("cryptography")
module("cryptography.fernet", Fernet=Fernet, InvalidToken=InvalidToken)
module("numpy", ndarray=object)
module("sklearn")
module("sklearn.feature_extraction", DictVectorizer=unavailable)
module("sklearn.linear_model", LogisticRegression=unavailable)
module("sklearn.pipeline", make_pipeline=unavailable)
module("sklearn.preprocessing", StandardScaler=unavailable)
module("concurrent.interpreters", ExecutionFailed=RuntimeError, create=unavailable)

import anyio.to_thread  # noqa: E402


async def run_inline(func, *args, **_):
    return func(*args)


anyio.to_thread.run_sync = run_inline

from app.core import security  # noqa: E402
from pwdlib import PasswordHash  # noqa: E402
from pwdlib.hashers.argon2 import Argon2Hasher  # noqa: E402

# As senhas de demonstração são públicas; o custo normal só atrasaria a abertura.
security.password_hash = PasswordHash((Argon2Hasher(time_cost=1, memory_cost=64, parallelism=1),))

import httpx  # noqa: E402
from app.database.seed import seed_demo_data  # noqa: E402
from app.database.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services import clinical_document_ingestion, pdf_text_worker  # noqa: E402


def read_pdf(content: bytes) -> dict:
    # Sem processo separado: o isolamento aqui é o da própria aba.
    try:
        return pdf_text_worker.extract(content)
    except Exception:
        return {"error": "malformed"}


clinical_document_ingestion._run_worker = read_pdf

init_db()
with SessionLocal() as session:
    seed_demo_data(session, globals().get("demo_locale"))

# O cookie de sessão fica neste cliente: a página não consegue recebê-lo de um worker.
client = httpx.AsyncClient(
    transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
    base_url="http://localhost:8000",
)
one_at_a_time = asyncio.Lock()


async def handle(method: str, path: str, headers: dict[str, str], body: memoryview):
    async with one_at_a_time:
        reply = await client.request(method, path, headers=headers, content=bytes(body))
    return reply.status_code, list(reply.headers.items()), reply.content
