import secrets
from concurrent.futures import ThreadPoolExecutor
import pytest
from app import discovery, mail, notifications, worker
from .test_workflow import action, onboard, state


@pytest.mark.parametrize(
    "adapter", ["generic", "greenhouse", "ashby", "lever", "workday"]
)
def test_platform_contracts(portal_server, adapter):
    snap = {
        "adapter": adapter,
        "scenario": "multi",
        "name": "Example Candidate",
        "email": "x@example.invalid",
        "resume": ["Verified SQL"],
        "answers": {},
    }
    token = secrets.token_hex(24)
    assert worker.run_browser(snap, token, False)[0] == "prepared"
    assert not worker.confirmed(token)
    result = worker.run_browser(snap, token, True)
    assert result[0] == "submitted" and worker.confirmed(token) == result[1]


def test_choice_fields(portal_server):
    s = {
        "scenario": "choices",
        "name": "Example",
        "email": "x@example.invalid",
        "resume": ["Python"],
        "answers": {},
    }
    t = secrets.token_hex(24)
    assert worker.run_browser(s, t, False)[:2] == (
        "question",
        "Preferred work arrangement",
    )
    s["answers"]["Preferred work arrangement"] = "Hybrid"
    assert worker.run_browser(s, t, False)[:2] == (
        "question",
        "Receive application updates",
    )
    s["answers"]["Receive application updates"] = "No"
    assert worker.run_browser(s, t, True)[0] == "submitted"


def test_automatic_reuse_and_limits(account, portal_server):
    action(
        account,
        "settings",
        {"mode": "automatic", "automatic_opt_in": True, "daily_limit": 1},
    )
    aid = onboard(account)
    action(
        account,
        "answer",
        {
            "question": "Preferred contact window",
            "answer": "Daytime",
            "classification": "Verified factual answer",
            "reusable": True,
        },
    )
    for _ in range(3):
        assert worker.tick()
    s = state(account)
    assert (
        s["applications"][0]["status"] == "submitted" and s["answers"][0]["used"] == 1
    )
    action(
        account,
        "import",
        dict(
            kind="manual",
            title="Developer II",
            employer="Example",
            skills="Python",
            workplace="remote",
            scenario="standard",
        ),
    )
    jid = state(account)["jobs"][-1]["id"]
    aid = action(account, "queue", {"job_id": jid})["id"]
    worker.tick()
    assert not worker.tick()
    assert (
        account.post(
            "/api/v1/actions/application",
            json={"id": aid, "op": "approve", "revision": 1},
        ).status_code
        == 422
    )


def test_stale_snapshot_and_concurrent_approval(account, portal_server):
    aid = onboard(account, "standard")
    worker.tick()
    fact = next(f for f in state(account)["facts"] if f["verified"])
    action(account, "fact", {**fact, "text": "SQL"})
    body = dict(id=aid, op="approve", revision=1)
    assert account.post("/api/v1/actions/application", json=body).status_code == 422
    action(account, "application", dict(id=aid, op="regenerate"))
    worker.tick()
    body["revision"] = 2

    def approve_once(_):
        return account.post("/api/v1/actions/application", json=body).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(approve_once, range(2))) == [200, 422]
    assert worker.tick() and not worker.tick()


def test_duplicate_queue_and_pause(account):
    aid = onboard(account, "standard")
    action(account, "application", dict(id=aid, op="pause"))
    assert not worker.tick()
    action(account, "application", dict(id=aid, op="resume"))
    action(account, "application", dict(id=aid, op="cancel"))
    assert (
        not worker.tick() and state(account)["applications"][0]["status"] == "skipped"
    )


@pytest.mark.parametrize(
    "kind,payload",
    [
        (
            "greenhouse",
            '{"jobs":[{"id":3,"title":"Analyst","absolute_url":"https://example.invalid/j","location":{"name":"Boston"},"content":"Research"}]}',
        ),
        (
            "lever",
            '[{"id":"xyz","text":"Analyst","hostedUrl":"https://example.invalid/j","categories":{"location":"Boston"}}]',
        ),
        (
            "ashby",
            '{"jobs":[{"title":"Analyst","isListed":true,"jobUrl":"https://example.invalid/j","location":"Boston"}]}',
        ),
    ],
)
def test_discovery_contract(kind, payload, monkeypatch, account):
    monkeypatch.setattr(discovery, "fetch", lambda url: payload)
    action(account, "source", dict(kind=kind, board="fixture"))
    sid = state(account)["sources"][0]["id"]
    action(account, "refresh-source", {"id": sid})
    action(account, "refresh-source", {"id": sid})
    assert len(state(account)["jobs"]) == 1
    monkeypatch.setattr(discovery, "board", lambda *args: [])
    action(account, "refresh-source", {"id": sid})
    assert state(account)["jobs"][0]["expired"]


def test_direct_permitted_only(monkeypatch):
    monkeypatch.setenv("PERMITTED_EMPLOYERS", "example.invalid")
    data = '<script type="application/ld+json">{"@type":"JobPosting","title":"Analyst","hiringOrganization":{"name":"Example"}}</script>'
    monkeypatch.setattr(
        discovery,
        "fetch",
        lambda url: "User-agent: *\nAllow: /" if url.endswith("robots.txt") else data,
    )
    assert discovery.direct("https://example.invalid/job")[0]["title"] == "Analyst"
    monkeypatch.setattr(discovery, "fetch", lambda url: "User-agent: *\nDisallow: /")
    with pytest.raises(ValueError):
        discovery.direct("https://example.invalid/job")


def test_secure_transport_blocks_private_dns(monkeypatch):
    import socket

    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **kw: [(2, 1, 6, "", ("127.0.0.1", 443))]
    )
    with pytest.raises(ValueError):
        discovery.fetch("https://example.invalid/list")


def test_mail_state_and_classification(account, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    monkeypatch.setenv("GMAIL_CLIENT_ID", "synthetic-client")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "synthetic-value")
    url = account.post("/api/v1/mail/connect").json()["url"]
    assert parse_qs(urlsplit(url).query)["scope"] == [mail.SCOPE]
    assert (
        account.post(
            "/api/v1/mail/finish", json={"code": "test", "state": "invalid"}
        ).status_code
        == 422
    )
    assert mail.classify("Unfortunately we will not move forward") == "rejected"
    assert mail.classify("Application received") == "confirmation"


def test_notification_payload_is_fixed(monkeypatch):
    import httpx

    captured = []

    def post(self, url, json):
        captured.append(json)
        return httpx.Response(204, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.Client, "post", post)
    monkeypatch.setenv(
        "AUTOAPPLY_CHAT_WEBHOOK",
        "https://chat.googleapis.com/v1/spaces/fixture/messages?key=test&token=test",
    )
    notifications.deliver("google_chat")
    assert captured == [{"text": notifications.NOTICE}]


def test_pdf_extraction():
    from io import BytesIO
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    from app.domain import parse_resume

    writer = PdfWriter()
    page = writer.add_blank_page(400, 300)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {NameObject("/F1"): writer._add_object(font)}
            )
        }
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 200 Td (Skills: SQL, Python) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    b = BytesIO()
    writer.write(b)
    text, facts = parse_resume("test.pdf", b.getvalue())
    assert {"kind": "skill", "text": "SQL"} in facts
