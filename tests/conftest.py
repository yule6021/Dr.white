import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TMP_DIR = tempfile.mkdtemp(prefix="drwhite-test-")
DB_PATH = os.path.join(TMP_DIR, "test.db")
shutil.copy(ROOT / "supermarket.db", DB_PATH)

os.environ["DB_PATH"] = DB_PATH
os.environ["TRUST_PROXY"] = "0"
sys.path.insert(0, str(ROOT))

import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    return app.app.test_client()


@pytest.fixture(autouse=True)
def reset_login_limits():
    app.LOGIN_FAILURES.clear()
    yield
    app.LOGIN_FAILURES.clear()


def login(client, username, password):
    return client.post("/api/login", json={"Username": username, "Password": password})


@pytest.fixture(scope="session")
def admin_token(client):
    resp = login(client, "admin", "Admin@123")
    assert resp.status_code == 200
    return resp.get_json()["token"]


@pytest.fixture(scope="session")
def cashier_token(client):
    resp = login(client, "cashier", "Cashier@123")
    assert resp.status_code == 200
    return resp.get_json()["token"]


def auth(token):
    return {"Authorization": "Bearer " + token}
