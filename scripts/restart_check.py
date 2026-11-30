"""Restart only a disposable instance. Verify an actual receipt, timeline and uploaded bytes."""

import hashlib
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import httpx

ROOT = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run():
    os.chdir(ROOT)
    folder = ROOT / ".runtime" / ("restart-" + secrets.token_hex(4))
    folder.mkdir(parents=True)
    ap, pp = port(), port()
    env = {
        **os.environ,
        "AUTOAPPLY_DATA": str(folder / "data"),
        "DATABASE_URL": "sqlite:///" + str(folder / "workspace.sqlite"),
        "SIMULATOR_URL": f"http://127.0.0.1:{pp}",
        "PORTAL_DATA": str(folder / "portal"),
        "ENABLE_DEMO": "1",
        "SECURE_COOKIES": "0",
    }
    edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
    if edge.exists():
        env.setdefault("BROWSER_EXECUTABLE", str(edge))
    env.pop("DATABASE_PASSWORD_FILE", None)
    processes = []

    def boot():
        for cmd in [
            ["uvicorn", "app.api:api", "--port", str(ap), "--no-access-log"],
            ["uvicorn", "app.portal:portal", "--port", str(pp), "--no-access-log"],
            ["app.worker"],
        ]:
            processes.append(
                subprocess.Popen(
                    [sys.executable, "-m"] + cmd,
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )
        for _ in range(80):
            try:
                if client.get("/health").is_success:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.2)
        raise RuntimeError("Disposable API did not start.")

    def stop():
        for p in processes:
            p.terminate()
        for p in processes:
            p.wait(timeout=10)
        processes.clear()

    client = httpx.Client(
        base_url=f"http://127.0.0.1:{ap}/api/v1", timeout=10, trust_env=False
    )

    def command(name, values):
        r = client.post("/actions/" + name, json=values)
        r.raise_for_status()
        return r.json()

    def state():
        return client.get("/state").json()

    def status(value):
        for _ in range(120):
            a = state()["applications"][0]
            if a["status"] == value:
                return a
            time.sleep(0.25)
        raise RuntimeError("Expected " + value + ", saw " + a["status"])

    def fingerprint():
        s = state()
        version = s["versions"][0]["id"]
        return {
            "receipt": s["applications"][0]["receipt"],
            "timeline": [e["status"] for e in s["events"]],
            "sha256": hashlib.sha256(
                client.get(f"/versions/{version}/download").content
            ).hexdigest(),
            "analytics": client.get("/analytics").json()["submitted"],
            "profile": s["profile"]["name"],
        }

    try:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True
        )
        boot()
        login = client.post("/auth/demo", json={})
        login.raise_for_status()
        client.headers["X-CSRF-Token"] = login.json()["csrf"]
        job = next(j for j in state()["jobs"] if j["details"]["scenario"] == "standard")
        aid = command("queue", {"job_id": job["id"]})["id"]
        a = status("awaiting approval")
        command("application", {"op": "approve", "id": aid, "revision": a["revision"]})
        status("submitted")
        before = fingerprint()
        assert before["receipt"] and before["analytics"] == 1
        stop()
        boot()
        assert fingerprint() == before
        print(
            "PASS: API, browser worker and portal restart retained session, profile, resume SHA-256, timeline, verified receipt and analytics."
        )
        stop()
        password_file = folder / "archive.pw"
        password_file.write_text(secrets.token_urlsafe(28))
        archive = folder / "workspace.aab"
        options = ["--passphrase-file", str(password_file)]
        subprocess.run(
            [sys.executable, "-m", "scripts.archive", "backup", str(archive), *options],
            env=env,
            check=True,
        )
        restored = {
            **env,
            "AUTOAPPLY_DATA": str(folder / "restored-private"),
            "DATABASE_URL": "sqlite:///" + str(folder / "restore.sqlite"),
            "PORTAL_DATA": str(folder / "restored-portal"),
        }
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            env=restored,
            check=True,
        )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.archive",
                "restore",
                str(archive),
                *options,
            ],
            env=restored,
            check=True,
        )
        verify = """import hashlib,json,sqlite3,sys,os
from pathlib import Path
from app import db
from app.service import get_state,analytics
before=json.load(sys.stdin)
with db.engine.connect() as c:
    uid=c.execute(db.users.select()).mappings().one()['id']
    state=get_state(c,uid)
    v=c.execute(db.versions.select()).mappings().one()
    assert state['profile']['name']==before['profile']
    assert hashlib.sha256(db.unseal(v['document'])).hexdigest()==before['sha256']
    assert [e['status'] for e in state['events']]==before['timeline']
    assert analytics(state)['submitted']==before['analytics']
    assert state['applications'][0]['receipt']==before['receipt']
    assert not c.execute(db.sessions.select()).first()
with sqlite3.connect(Path(os.environ['PORTAL_DATA'])/'receipts.sqlite') as pc:
    assert pc.execute('SELECT receipt FROM receipts').fetchone()[0]==before['receipt']
"""
        import json

        subprocess.run(
            [sys.executable, "-c", verify],
            input=json.dumps(before),
            text=True,
            env=restored,
            check=True,
        )
        password_file.unlink()
        print(
            "PASS: encrypted fresh-storage restore retained document bytes, profile, timeline, analytics and matching simulator receipt; sessions invalidated."
        )
    finally:
        stop()
        client.close()


if __name__ == "__main__":
    run()
