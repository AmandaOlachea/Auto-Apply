"""Acceptance 19 on a local Linux-container engine. Creates a new, uniquely named QA project."""

import hashlib
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
import httpx


def main():
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    # Keep QA scoped to a local daemon, independent of the operator's selected context.
    os.environ.pop("DOCKER_CONTEXT", None)
    os.environ["DOCKER_HOST"] = (
        "npipe:////./pipe/docker_engine"
        if os.name == "nt"
        else "unix:///var/run/docker.sock"
    )
    # Abort before creating a stack if the Docker daemon is unavailable.
    runtime = subprocess.run(
        ["docker", "version", "--format", "{{.Server.Os}}/{{.Server.Arch}}"],
        capture_output=True,
        text=True,
    )
    if runtime.returncode or runtime.stdout.strip() != "linux/amd64":
        raise SystemExit("A local Linux AMD64 Docker engine is required.")
    from scripts.bootstrap import main as bootstrap

    bootstrap()
    project = "autoapply-qa-" + secrets.token_hex(5)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {
        **os.environ,
        "AUTOAPPLY_PORT": str(port),
        "AUTOAPPLY_BIND": "127.0.0.1",
        "ENABLE_DEMO": "1",
        "SECURE_COOKIES": "0",
    }
    compose = [
        "docker",
        "compose",
        "-p",
        project,
        "-f",
        "compose.yaml",
        "-f",
        "compose.dev.yaml",
    ]

    def cmd(*arguments):
        subprocess.run(compose + list(arguments), env=env, check=True)

    client = httpx.Client(
        base_url=f"http://127.0.0.1:{port}/api/v1", trust_env=False, timeout=20
    )

    def action(name, data):
        r = client.post("/actions/" + name, json=data)
        r.raise_for_status()
        return r.json()

    def state():
        r = client.get("/state")
        r.raise_for_status()
        return r.json()

    def until(expected):
        for _ in range(150):
            a = state()["applications"][0]
            if a["status"] == expected:
                return a
            if a["status"] in ("failed", "submission uncertain"):
                raise RuntimeError("Browser outcome needs inspection.")
            time.sleep(1)
        raise RuntimeError("Timed out waiting for " + expected)

    def snapshot():
        s = state()
        a = s["applications"][0]
        v = s["versions"][0]
        blob = client.get(f"/versions/{v['id']}/download")
        blob.raise_for_status()
        return (
            s["profile"],
            hashlib.sha256(blob.content).hexdigest(),
            s["events"],
            a["receipt"],
            client.get("/analytics").json()["submitted"],
        )

    try:
        print("QA project:", project, flush=True)
        cmd("up", "-d", "--build", "--wait", "--wait-timeout", "240")
        r = client.post("/auth/demo", json={})
        r.raise_for_status()
        client.headers["X-CSRF-Token"] = r.json()["csrf"]
        j = next(j for j in state()["jobs"] if j["details"]["scenario"] == "standard")
        aid = action("queue", {"job_id": j["id"]})["id"]
        a = until("awaiting approval")
        action("application", {"op": "approve", "id": aid, "revision": a["revision"]})
        until("submitted")
        before = snapshot()
        assert before[-2] and before[-1] == 1
        cmd("down")
        cmd("up", "-d", "--wait", "--wait-timeout", "240")
        assert snapshot() == before
        print(
            "PASS acceptance 19: previously authenticated session, profile, document checksum, events, receipt and count survived container recreation."
        )
    finally:
        client.close()
        cmd("down")
        print("QA volumes retained under", project)


if __name__ == "__main__":
    main()
