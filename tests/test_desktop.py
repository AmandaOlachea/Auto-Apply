import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import httpx
import pytest
from app import handoff, live, worker
from .test_live import config, seed, status, FORM, mock_client
from .test_workflow import action


@pytest.mark.parametrize("mode", ["automatic", "assisted"])
def test_desktop_employer_mfa(account, monkeypatch, tmp_path, mode):
    """The fixture's operator releases sign-in. AutoApply never interacts with an MFA field."""
    arrived = threading.Event()
    verified = threading.Event()
    posts = []

    class Site(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, body=b"", status=200, **headers):
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/jobs/17/receipt":
                return self.respond(
                    b'<span id="reference">REAL-FIXTURE-17</span>' if posts else b"",
                    200 if posts else 404,
                )
            if self.path != "/jobs/17":
                return self.respond(status=404)
            if not verified.is_set():
                arrived.set()
                return self.respond(
                    b'<input autocomplete="one-time-code"><script>setTimeout(()=>location.reload(),200)</script>'
                )
            return self.respond(
                FORM.encode(), **{"Set-Cookie": "session=fixture; Path=/; HttpOnly"}
            )

        def do_POST(self):
            posts.append(self.rfile.read(int(self.headers["Content-Length"])))
            if self.headers.get("Cookie") != "session=fixture":
                return self.respond(status=403)
            self.respond(status=303, Location="/jobs/17/receipt")

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = "http://127.0.0.1:" + str(srv.server_port)
    rule = config(monkeypatch, tmp_path)
    for k in ("form", "submit", "confirmation"):
        rule["company"][k] = rule["company"][k].replace(
            "https://employer.invalid", base
        )
    rule["company"]["interactive_origins"] = [base]
    (tmp_path / "routes.json").write_text(json.dumps([rule]))
    original = live.secure_url
    monkeypatch.setattr(
        live,
        "secure_url",
        lambda url: url if url == base or url.startswith(base + "/") else original(url),
    )
    monkeypatch.setenv("AUTOAPPLY_DESKTOP_HANDOFF", "1")
    monkeypatch.setenv(
        "AUTOAPPLY_WORKER_DESKTOP_URL", "https://desktop.example.invalid/view"
    )
    monkeypatch.setenv("AUTOAPPLY_DESKTOP_OWNER", "test@example.invalid")
    assert not handoff.allowed("other@example.invalid")
    opts = {"headless": True}
    if os.getenv("BROWSER_EXECUTABLE"):
        opts["executable_path"] = os.environ["BROWSER_EXECUTABLE"]
    monkeypatch.setattr(handoff, "browser_options", lambda hosts: opts)
    monkeypatch.setattr(
        handoff,
        "session_client",
        lambda: httpx.Client(trust_env=False, follow_redirects=False),
    )
    original_run = handoff.run
    monkeypatch.setattr(handoff, "run", lambda *args: original_run(*args, timeout=15))
    mock_client(monkeypatch, lambda r: httpx.Response(401))
    try:
        aid = seed(account, rule)
        worker.tick()
        assert status(account, aid) == "awaiting user input"
        assert account.get(f"/api/v1/applications/{aid}/details").json()[
            "desktop_handoff"
        ]
        action(
            account,
            "settings",
            {"mode": mode, "automatic_opt_in": mode == "automatic", "live": True},
        )
        action(
            account, "application", {"id": aid, "op": "employer-browser", "revision": 1}
        )
        with ThreadPoolExecutor(1) as pool:
            task = pool.submit(worker.tick)
            assert arrived.wait(10) and not posts
            assert (
                account.get(f"/api/v1/applications/{aid}/details").json()[
                    "worker_desktop"
                ]
                == "https://desktop.example.invalid/view"
            )
            verified.set()
            if mode == "assisted":
                for _ in range(100):
                    if status(account, aid) == "awaiting approval":
                        break
                    if task.done():
                        break
                    time.sleep(0.1)
                assert status(account, aid) == "awaiting approval" and not posts
                action(
                    account, "application", {"id": aid, "op": "approve", "revision": 1}
                )
            assert task.result(timeout=20)
        assert status(account, aid) == "submitted" and len(posts) == 1
        assert b"resume.docx" in posts[0] and not worker.tick()
    finally:
        verified.set()
        srv.shutdown()
        srv.server_close()
        t.join()
