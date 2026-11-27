import json
import os
from collections.abc import Generator

import pytest

# Ensure background Telegram polling is disabled during test sessions
os.environ["ENABLE_TG_POLLING"] = "false"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base, get_db
from app.main import app

TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "sqlite:///./test.db")
connect_args = {"check_same_thread": False} if TEST_DB_URL.startswith("sqlite") else {}


def _json_serializer(obj):
    return json.dumps(obj, ensure_ascii=False)


test_engine = create_engine(
    TEST_DB_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
    json_serializer=_json_serializer,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_database() -> Generator[None, None, None]:
    """Create all tables before the test session and drop them afterwards."""
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Provide a clean database session per test."""
    connection = test_engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the test database session."""

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    """Register and log in a test user, returning Authorization headers."""
    client.post(
        "/api/auth/register",
        json={
            "email": "tester@example.com",
            "full_name": "Test User",
            "password": "securepassword123",
        },
    )
    res = client.post(
        "/api/auth/login",
        json={"email": "tester@example.com", "password": "securepassword123"},
    )
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
