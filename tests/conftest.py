"""Pytest fixtures with isolated SQLite test database and authenticated client."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base, get_db
from app.main import create_app
from app.models.user import User
from app.services.security import hash_password


@pytest.fixture()
def db_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_orders.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    import app.database as app_db
    import app.main as app_main

    monkeypatch.setattr(app_db, "engine", engine)
    monkeypatch.setattr(app_db, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(app_main, "engine", engine)
    monkeypatch.setattr(app_main, "SessionLocal", TestingSessionLocal)

    with TestingSessionLocal() as session:
        seller = User(
            username="seller",
            email="seller@example.com",
            store_name="NAMAHA Test Store",
            password_hash=hash_password("TestPass123!"),
            is_active=True,
        )
        session.add(seller)
        session.commit()
        session.refresh(seller)
        yield session

    engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def auth_client(client: TestClient) -> TestClient:
    resp = client.post(
        "/api/auth/login",
        json={"identifier": "seller", "password": "TestPass123!"},
    )
    assert resp.status_code == 200
    return client
