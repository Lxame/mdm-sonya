import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Make backend package importable when running `pytest` from repo root
ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Disable background APScheduler during unit/functional/integration tests
os.environ.setdefault("ENABLE_SCHEDULER", "false")
os.environ.setdefault("AUTO_SEED", "false")

from app.database import SessionLocal, apply_sql_schemas  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import DEMO_PASSWORD, seed_database  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_database_schema():
    apply_sql_schemas()


@pytest.fixture(scope="function")
def db_session():
    with SessionLocal() as db:
        seed_database(db, force=True)
        yield db


@pytest.fixture(scope="function")
def client(db_session):
    with TestClient(app) as c:
        yield c


def login_as(client: TestClient, login: str, password: str = DEMO_PASSWORD) -> TestClient:
    resp = client.post(
        "/api/auth/login",
        json={"action": "login", "login": login, "password": password},
    )
    assert resp.status_code == 200, f"Login failed for {login}: {resp.text}"
    assert "zakaz_dm_session" in resp.cookies
    return client


@pytest.fixture
def manager_client(client):
    return login_as(client, "mgr_msk001")


@pytest.fixture
def admin_client(client):
    return login_as(client, "admin_sys")


@pytest.fixture
def picker_client(client):
    return login_as(client, "pick_msk001")
