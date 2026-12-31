import importlib.util
import os
from collections.abc import Callable, Generator
from pathlib import Path

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.cli.database import ensure_runtime_role
from app.core.security import hash_password
from app.database.models import UserModel
from app.database.session import (
    Base,
    build_engine,
    finish_denied_request,
    get_db,
    reserve_sqlite_writer,
)
from app.domain.user import ROLE_PROFESSION, Capability, UserRole, capability_values
from app.main import app
from app.repositories.user_repository import UserRepository

# Opt-in: PRESCRIPTA_TEST_DATABASE_URL=postgresql+psycopg://... roda a suíte inteira em um banco
# PostgreSQL descartável (as tabelas são recriadas a cada teste). Padrão: SQLite em memória.
_TEST_DATABASE_URL = os.getenv("PRESCRIPTA_TEST_DATABASE_URL", "sqlite://")
engine = (
    create_engine(
        _TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    if _TEST_DATABASE_URL.startswith("sqlite")
    else create_engine(_TEST_DATABASE_URL)
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
# No PostgreSQL a API roda como o usuário comum da aplicação, sujeito às políticas de linha; os
# testes preparam e conferem os dados como dono.
_POSTGRES = engine.dialect.name == "postgresql"
RUNTIME_ROLE = f"prescripta_app_{engine.url.database}" if _POSTGRES else ""
RUNTIME_PASSWORD = "somente-teste"
runtime_engine = (
    create_engine(engine.url.set(username=RUNTIME_ROLE, password=RUNTIME_PASSWORD))
    if RUNTIME_ROLE
    else engine
)


def override_get_db(request: Request) -> Generator[Session, None, None]:
    db = TestingSessionLocal(bind=runtime_engine) if RUNTIME_ROLE else TestingSessionLocal()
    try:
        if db.get_bind() is not engine:
            reserve_sqlite_writer(db, request.method)
        yield db
        db.commit()
    except Exception:
        finish_denied_request(db)
        raise
    finally:
        db.close()


if get_db in app.dependency_overrides:
    # Um segundo carregamento troca o banco da API pelo de um módulo que ninguém prepara.
    raise RuntimeError("Importe de `conftest`: `tests.conftest` carrega este arquivo de novo.")
app.dependency_overrides[get_db] = override_get_db


# As políticas também só existem na migração; o harness usa as dela, sem cópia.
_VERSIONS = Path(__file__).parents[1] / "migrations" / "versions"
_spec = importlib.util.spec_from_file_location(
    "row_security", _VERSIONS / "c78d9e0f1a23_institution_row_security.py"
)
row_security = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(row_security)

# Views criadas por migração Alembic (não por `create_all`). No modo PostgreSQL o harness as recria
# para não haver falso vermelho/verde por schema incompleto (NEW-05). Mantido igual à migração
# e8f3a921c4d0; a paridade é verificada por test_postgres_harness_parity.py.
MIGRATION_VIEWS = {
    "research_aggregate_comparisons": (
        "CREATE VIEW research_aggregate_comparisons AS "
        "SELECT id, study_id, institution_id, dataset_snapshot_marker, status, "
        "exposed_n, comparator_n, "
        "exposed_events, comparator_events, content_hash, executed_at "
        "FROM research_comparison_runs"
    ),
}


@pytest.fixture(scope="session", autouse=True)
def _postgres_schema() -> Generator[None, None, None]:
    """No PostgreSQL o schema é criado uma vez; cada teste recebe tabelas vazias por TRUNCATE."""

    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            for name in MIGRATION_VIEWS:
                connection.exec_driver_sql(f"DROP VIEW IF EXISTS {name}")
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        with engine.begin() as connection:
            for ddl in MIGRATION_VIEWS.values():
                connection.exec_driver_sql(ddl)
            for statement in row_security.protect():
                connection.exec_driver_sql(statement)
        ensure_runtime_role(engine, RUNTIME_PASSWORD, RUNTIME_ROLE)
    yield


@pytest.fixture(autouse=True)
def reset_database(_postgres_schema: None) -> Generator[None, None, None]:
    if engine.dialect.name == "postgresql":
        tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
        with engine.begin() as connection:
            # Falha rápido se um teste anterior deixou transação aberta, em vez de travar.
            connection.exec_driver_sql("SET LOCAL lock_timeout = '15s'")
            connection.exec_driver_sql(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")
    else:
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def concurrent_database(tmp_path) -> Generator[None, None, None]:
    """Várias conexões de verdade: o SQLite em memória da suíte tem uma só.

    Peça antes de `db_session`. No PostgreSQL a suíte já usa conexões separadas.
    """

    if engine.dialect.name == "postgresql":
        yield
        return
    file_engine = build_engine(f"sqlite:///{(tmp_path / 'concurrent.db').as_posix()}")
    Base.metadata.create_all(bind=file_engine)
    # Sem reler após o commit, a sessão do teste não segura uma trava de leitura.
    TestingSessionLocal.configure(bind=file_engine, expire_on_commit=False)
    yield
    TestingSessionLocal.configure(bind=engine, expire_on_commit=True)
    file_engine.dispose()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def create_test_user(db_session: Session) -> Callable[..., UserModel]:
    def factory(
        *,
        email: str = "admin@test.local",
        password: str = "Admin@12345",
        role: UserRole = UserRole.ADMIN,
        is_active: bool = True,
        name: str = "Usuario Teste",
        institution_id: str = "demo",
    ) -> UserModel:
        capabilities = capability_values(ROLE_PROFESSION[role])
        if role == UserRole.ADMIN:
            capabilities = sorted(
                set(capabilities)
                | {
                    Capability.PATIENT_CREATE.value,
                    Capability.PATIENT_READ.value,
                    Capability.PATIENT_WRITE.value,
                    Capability.PRESCRIPTION_CHECK.value,
                    Capability.PRESCRIPTION_OVERRIDE.value,
                    Capability.REPORT_READ.value,
                    Capability.REPORT_CREATE.value,
                    Capability.PATIENT_GUIDANCE_CREATE.value,
                    Capability.BREAK_GLASS_INVOKE.value,
                    Capability.RECONCILIATION_REVIEW.value,
                }
            )
        user = UserRepository(db_session).create(
            name=name,
            email=email,
            hashed_password=hash_password(password),
            role=role.value,
            profession=ROLE_PROFESSION[role].value,
            capabilities=capabilities,
            is_active=is_active,
            institution_id=institution_id,
        )
        db_session.commit()
        return user

    return factory


@pytest.fixture
def auth_headers(client: TestClient) -> Callable[[str, str], dict[str, str]]:
    def factory(email: str, password: str) -> dict[str, str]:
        response = client.post("/api/auth/login", json={"email": email, "password": password})
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return factory
