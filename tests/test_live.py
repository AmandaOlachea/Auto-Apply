"""All employer requests terminate at a local fixture or an in-memory HTTP transport."""

import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import httpx
import pytest
from lxml import html
from app import db, live, worker, scheduler, notifications
from app.discovery import PublicTLS
from .test_workflow import action, state, onboard

FORM = """<form id="apply" action="/jobs/17/apply" method="post" enctype="multipart/form-data"><label for="n">Full name</label><input id="n" name="name"><label for="e">Email</label><input id="e" name="email" type="email"><input type="hidden" name="csrf" value="test-nonce"><label for="cv">Resume</label><input type="file" name="cv" id="cv"><button>Apply</button></form>"""
HASH = hashlib.sha256(
    " ".join(" ".join(html.fromstring(FORM).xpath(".//text()")).split()).encode()
).hexdigest()


def contract(host):
    base = "https://" + host
    return {
        "form": base + "/jobs/17",
        "submit": base + "/jobs/17/apply",
        "confirmation": base + "/jobs/17/receipt",
        "form_id": "apply",
        "receipt_id": "reference",
        "form_text_sha256": HASH,
        "fields": {
            "name": {"from": "name", "label": "Full name"},
            "email": {"from": "email", "label": "Email"},
            "cv": {"from": "resume", "label": "Resume"},
            "csrf": {"from": "hidden"},
        },
    }


def config(monkeypatch, tmp_path, device=False):
    rule = {
        "source": "manual",
        "listing": "https://example.invalid/opening/17",
        "employer": "Fixture Studio",
        "company": contract("employer.invalid"),
        "board": contract("board.invalid"),
    }
    if device:
        rule["company"]["device"] = {
            "authorization": "https://id.invalid/device",
            "token": "https://id.invalid/token",
            "verification": "https://id.invalid/verify",
            "client_id": "fixture",
            "scope": "apply",
        }
    f = tmp_path / "routes.json"
    f.write_text(json.dumps([rule]))
    monkeypatch.setenv("AUTOAPPLY_ENABLE_LIVE", "1")
    monkeypatch.setenv("AUTOAPPLY_ROUTES_FILE", str(f))
    return rule


def seed(c, rule):
    onboard(c, "standard")
    # Existing account/simulation predates live consent. Only the new eligible job enters this flow.
    action(c, "application", {"op": "cancel", "id": state(c)["applications"][0]["id"]})
    action(
        c,
        "settings",
        {
            "live": True,
            "auto_queue": True,
            "mode": "automatic",
            "automatic_opt_in": True,
            "daily_limit": 5,
        },
    )
    action(
        c,
        "import",
        dict(
            kind="manual",
            title="Developer",
            employer="Fixture Studio",
            url=rule["listing"],
            skills="Python",
            salary_max=100000,
            workplace="remote",
        ),
    )
    scheduler.queue_matches()
    scheduler.queue_matches()
    a = next(a for a in state(c)["applications"] if a["live"])
    assert len(state(c)["applications"]) == 2
    return a["id"]


def status(c, aid):
    return next(a for a in state(c)["applications"] if a["id"] == aid)["status"]


@pytest.mark.parametrize("primary_missing", [False, True])
def test_end_to_end_local_employer(account, monkeypatch, tmp_path, primary_missing):
    rule = config(monkeypatch, tmp_path)
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, body=b"", **headers):
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            calls.append(("GET", self.headers["Host"], self.path))
            if self.path.endswith("/receipt"):
                return (
                    self.send(200, b'<span id="reference">REF-170</span>')
                    if any(m == "POST" for m, h, p in calls)
                    else self.send(404)
                )
            if primary_missing and self.headers["Host"] == "employer.invalid":
                return self.send(410)
            self.send(
                200, FORM.encode(), **{"Set-Cookie": "fixture=abc; Path=/; Secure"}
            )

        def do_POST(self):
            calls.append(("POST", self.headers["Host"], self.path))
            body = self.rfile.read(int(self.headers["Content-Length"]))
            correct = (
                b"resume.docx" in body
                and b"Fictional Candidate" in body
                and b"test-nonce" in body
                and self.headers.get("Cookie") == "fixture=abc"
            )
            self.send(303 if correct else 422, **{"Location": "/jobs/17/receipt"})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    # Controlled fixture replaces only TLS/dial, preserving real HTTP, cookies and multipart handling.
    import socket

    def local_connect(self):
        self.sock = socket.create_connection(server.server_address, timeout=4)

    monkeypatch.setattr(PublicTLS, "connect", local_connect)
    try:
        aid = seed(account, rule)
        assert worker.tick() and status(account, aid) == "ready to submit"
        assert not any(v[0] == "POST" for v in calls)
        assert not any(
            n["message"].endswith("approve employer submission.")
            for n in state(account)["notifications"]
        )
        assert worker.tick() and status(account, aid) == "submitted"
        assert not worker.tick()
        assert [v[1] for v in calls if v[0] == "POST"] == [
            "board.invalid" if primary_missing else "employer.invalid"
        ]
        assert calls[0][1] == "employer.invalid"
        s = state(account)
        assert (
            len([n for n in s["notifications"] if n["confirmed_application_id"] == aid])
            == 1
        )
        capture = next(
            x
            for x in s["sessions"]
            if x["stage"] == "submitted" and x["application_id"] == aid
        )
        assert capture["capture"] and account.get(
            "/api/v1/screenshots/" + str(capture["id"])
        ).content.startswith(b"\x89PNG")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def mock_client(monkeypatch, handler):
    monkeypatch.setattr(
        live,
        "client",
        lambda: httpx.Client(
            transport=httpx.MockTransport(handler), follow_redirects=False
        ),
    )


def test_device_authorization_resume(account, monkeypatch, tmp_path):
    rule = config(monkeypatch, tmp_path, True)
    calls = []
    approved = False

    def mock(r):
        calls.append((r.method, r.url.host, r.url.path))
        if r.url.path == "/device":
            return httpx.Response(
                200,
                json={
                    "device_code": "fixture-private",
                    "user_code": "FIX-ABC",
                    "verification_uri": "https://id.invalid/verify",
                    "expires_in": 120,
                    "interval": 5,
                },
            )
        if r.url.path == "/token":
            assert "fixture-private" in r.content.decode()
            return (
                httpx.Response(
                    200, json={"access_token": "fixture-access", "token_type": "Bearer"}
                )
                if approved
                else httpx.Response(400, json={"error": "authorization_pending"})
            )
        if not r.headers.get("authorization"):
            return httpx.Response(401)
        assert r.url.host == "employer.invalid"
        if r.url.path.endswith("/receipt") and not any(
            path.endswith("/apply") for _, _, path in calls
        ):
            return httpx.Response(404)
        if r.method == "POST":
            return httpx.Response(303, headers={"Location": "/jobs/17/receipt"})
        return httpx.Response(
            200,
            text=FORM
            if r.url.path.endswith("/17")
            else '<div id="reference">OK-123</div>',
        )

    mock_client(monkeypatch, mock)
    aid = seed(account, rule)
    worker.tick()
    assert status(account, aid) == "awaiting user input"
    details = account.get(f"/api/v1/applications/{aid}/details").json()
    assert details["verification"]["user_code"] == "FIX-ABC"
    assert "fixture-private" not in str(details) + str(state(account))
    assert not worker.tick()

    def advance():
        with db.transaction() as c:
            g = c.execute(db.employer_auth.select()).mappings().one()
            from app.domain import pack, unpack

            auth = unpack(db.unseal(g["payload"]))
            auth["next"] = 0
            c.execute(db.employer_auth.update().values(payload=db.seal(pack(auth))))
            c.execute(
                db.attempts.update()
                .where(db.attempts.c.phase == "device_poll")
                .values(lease=0)
            )

    advance()
    worker.tick()
    assert status(account, aid) == "awaiting user input"
    approved = True
    advance()
    worker.tick()
    worker.tick()
    worker.tick()
    assert status(account, aid) == "submitted"
    assert sum(p == "/jobs/17/apply" for m, h, p in calls) == 1
    assert not any(h == "board.invalid" for m, h, p in calls)
    with db.engine.connect() as c:
        assert not c.execute(db.employer_auth.select()).first()


@pytest.mark.parametrize("case", ["captcha", "changed", "lost", "restricted"])
def test_never_fallback_on_challenge_or_uncertain(account, monkeypatch, tmp_path, case):
    rule = config(monkeypatch, tmp_path)
    calls = []

    def handler(r):
        calls.append((r.method, r.url.host))
        if r.method == "POST":
            raise httpx.ReadTimeout("fixture")
        if case == "restricted":
            return httpx.Response(403)
        body = FORM
        if case == "captcha":
            body = '<iframe src="/captcha"></iframe>' + FORM
        if case == "changed":
            body = FORM.replace(
                "Apply</button>", "Apply and certify a declaration</button>"
            )
        return httpx.Response(200, text=body)

    mock_client(monkeypatch, handler)
    aid = seed(account, rule)
    worker.tick()
    if case == "lost":
        worker.tick()
        assert status(account, aid) == "submission uncertain"
        assert (
            account.post(
                "/api/v1/actions/application", json={"id": aid, "op": "retry"}
            ).status_code
            == 422
        )
    else:
        assert status(account, aid) == "awaiting user input"
    assert not any(host == "board.invalid" for method, host in calls)


def test_route_revoked_after_approval(account, monkeypatch, tmp_path):
    rule = config(monkeypatch, tmp_path)
    calls = []

    def handler(r):
        calls.append(r.method)
        return httpx.Response(200, text=FORM)

    mock_client(monkeypatch, handler)
    aid = seed(account, rule)
    worker.tick()
    (tmp_path / "routes.json").write_text("[]")
    worker.tick()
    assert status(account, aid) == "awaiting user input" and calls == ["GET"]


def test_email_notice_is_fixed(monkeypatch):
    sent = []

    class SMTP:
        def __init__(self, *args, **kwargs):
            assert kwargs["context"].check_hostname

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def send_message(self, msg):
            sent.append(msg)

    monkeypatch.setattr(notifications.smtplib, "SMTP_SSL", SMTP)
    for k, v in {"HOST": "mail.invalid", "FROM": "notify@example.invalid"}.items():
        monkeypatch.setenv("AUTOAPPLY_SMTP_" + k, v)
    monkeypatch.delenv("AUTOAPPLY_SMTP_USER", raising=False)
    monkeypatch.setenv("AUTOAPPLY_NOTIFY_TO", "owner@example.invalid")
    notifications.deliver("email")
    assert (
        sent[0]["To"] == "owner@example.invalid"
        and sent[0].get_content().strip() == notifications.NOTICE
    )
