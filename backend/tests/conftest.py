import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# Configure clean test settings BEFORE importing app modules
_tmp_dir = tempfile.mkdtemp(prefix="dukapilot_test_")
os.environ["ENVIRONMENT"] = "test"
os.environ["SEED_DEMO_ON_STARTUP"] = "false"
os.environ["STORAGE_DIR"] = os.path.join(_tmp_dir, "storage")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_tmp_dir, 'test.db')}"

from app.core.database import Base, get_db  # noqa: E402
from app.core.middleware import rate_limiter  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def db_session(tmp_path):
    db_file = tmp_path / "case.db"
    engine = create_engine(f"sqlite:///{db_file}", future=True, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    rate_limiter.reset()

    def _override_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def register_and_login(client: TestClient, email: str, name: str = "Shop Owner", password: str = "SecureShop2027!") -> tuple[dict, dict]:
    r = client.post("/api/v1/auth/register", json={"email": email, "full_name": name, "password": password})
    assert r.status_code == 201, r.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    tok = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}
    return r.json(), headers


def create_shop(client: TestClient, headers: dict, name: str = "Kilimani Duka") -> dict:
    r = client.post("/api/v1/businesses", headers=headers, json={"name": name, "location": "Nairobi"})
    assert r.status_code == 201, r.text
    return r.json()
