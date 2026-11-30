"""All test data lives under a throwaway directory. Never inherit a production database."""

import os
import tempfile
from pathlib import Path
import pytest

ROOT = Path(tempfile.mkdtemp(prefix="autoapply-qa-"))
os.environ["AUTOAPPLY_DATA"] = str(ROOT / "data")
os.environ["DATABASE_URL"] = "sqlite:///" + str(ROOT / "tests.sqlite")
# The optional runner creates an isolated cluster and never takes a caller-supplied DSN.
if os.environ.get("AUTOAPPLY_QA_PG_DIR"):
    import json

    cluster = Path(os.environ["AUTOAPPLY_QA_PG_DIR"]).resolve()
    if cluster.parent != Path(".runtime").resolve() or not cluster.name.startswith(
        "qa-pg-"
    ):
        raise RuntimeError("Invalid test cluster directory.")
    values = json.loads((cluster / "qa.json").read_text())
    os.environ["DATABASE_URL"] = (
        f"postgresql+psycopg://qa:{values['password']}@127.0.0.1:{int(values['port'])}/autoapply_qa"
    )
for name in (
    "AUTOAPPLY_ENABLE_LIVE",
    "AUTOAPPLY_ROUTES_FILE",
    "AUTOAPPLY_DESKTOP_HANDOFF",
    "AUTOAPPLY_WORKER_DESKTOP_URL",
    "AUTOAPPLY_DESKTOP_OWNER",
    "AUTOAPPLY_WORKSPACE_URL",
    "AUTOAPPLY_CHAT_WEBHOOK",
    "AUTOAPPLY_SMTP_HOST",
    "DATABASE_PASSWORD_FILE",
):
    os.environ.pop(name, None)
os.environ["ENABLE_DEMO"] = "1"
os.environ["ALLOW_REGISTRATION"] = "1"
os.environ["SECURE_COOKIES"] = "0"
edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
if edge.exists():
    os.environ.setdefault("BROWSER_EXECUTABLE", str(edge))
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from app.api import api
from app import db


@pytest.fixture(autouse=True)
def schema():
    command.upgrade(Config("alembic.ini"), "head")
    with db.transaction() as c:
        for t in reversed(db.meta.sorted_tables):
            c.execute(t.delete())


@pytest.fixture
def client():
    return TestClient(api)


@pytest.fixture
def account(client):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "test@example.invalid", "password": "fictional-test-passphrase"},
    )
    assert r.status_code == 200, r.text
    client.headers.update({"x-csrf-token": r.json()["csrf"]})
    return client


@pytest.fixture(scope="session")
def portal_server():
    import socket, subprocess, sys, time, httpx
    from app import worker

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    old = worker.PORTAL
    worker.PORTAL = base
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.portal:portal",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--no-access-log",
        ],
        env={**os.environ, "PORTAL_DATA": str(ROOT / "portal")},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(50):
            try:
                if httpx.get(base + "/health", timeout=0.5, trust_env=False).is_success:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        else:
            raise RuntimeError("Test simulator unavailable")
        yield base
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        worker.PORTAL = old
