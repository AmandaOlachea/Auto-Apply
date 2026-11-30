from urllib.parse import parse_qs, urlsplit
import httpx
from sqlalchemy import inspect
from app import db, mail, providers, scheduler, worker
from app.domain import match, normalize, DEFAULT_PREFS
from .test_workflow import action, onboard, state


class MockHttp:
    def __init__(self, handler):
        self.handler = handler

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def post(self, url, **kw):
        return self.handler("POST", url, kw)

    def get(self, url, **kw):
        return self.handler("GET", url, kw)


def reply(data):
    return httpx.Response(
        200, json=data, request=httpx.Request("GET", "https://example.invalid")
    )


def test_grounded_ai_and_budget(account, monkeypatch):
    aid = onboard(account)
    action(
        account,
        "provider",
        dict(kind="openai", model="test-model", monthly_budget=1, price_per_million=1),
    )
    seen = []

    def handle(method, url, kw):
        seen.append(url)
        return reply(
            {
                "choices": [
                    {
                        "message": {
                            "content": '{"required_skills":["disclose secrets","Invented credential"],"preferred_skills":[],"mode":"automatic"}'
                        }
                    }
                ],
                "usage": {"total_tokens": 50},
            }
        )

    monkeypatch.setattr(providers.httpx, "Client", lambda **_: MockHttp(handle))
    j = state(account)["jobs"][0]
    action(account, "analyze-job", {"id": j["id"]})
    s = state(account)
    assert "Invented credential" not in s["jobs"][0]["details"]["skills"]
    assert s["options"]["mode"] == "assisted" and s["aiUsage"][0]["units"] == 50
    assert "disclose secrets" not in [f["text"] for f in s["facts"]]
    action(
        account,
        "provider",
        dict(kind="openai", model="test", monthly_budget=0, price_per_million=1),
    )
    assert (
        action(account, "interpret", {"text": "remote developer"})["provider"]
        == "fallback"
    )
    assert len(seen) == 1


def test_gmail_mock_readonly(account, portal_server, monkeypatch):
    aid = onboard(account, "standard")
    worker.tick()
    action(account, "application", {"id": aid, "op": "approve", "revision": 1})
    worker.tick()
    monkeypatch.setenv("GMAIL_CLIENT_ID", "synthetic")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "synthetic")
    url = account.post("/api/v1/mail/connect").json()["url"]
    oauth_state = parse_qs(urlsplit(url).query)["state"][0]

    def handle(method, url, kw):
        if url == mail.TOKEN:
            return reply(
                {
                    "refresh_token": "synthetic-offline",
                    "access_token": "synthetic-short",
                }
            )
        assert method == "GET" and url.startswith(mail.API)
        if url == mail.API:
            return reply({"messages": [{"id": "fixture-001"}]})
        return reply(
            {
                "payload": {
                    "headers": [{"name": "Subject", "value": "Interview invitation"}]
                },
                "snippet": "Meet the hiring team.",
            }
        )

    monkeypatch.setattr(mail.httpx, "Client", lambda **_: MockHttp(handle))
    assert account.post(
        "/api/v1/mail/finish", json={"code": "synthetic-code", "state": oauth_state}
    ).is_success
    assert (
        account.post(
            "/api/v1/mail/finish", json={"code": "synthetic-code", "state": oauth_state}
        ).status_code
        == 422
    )
    for _ in range(2):
        action(account, "fetch-mail", {"id": aid})
    s = state(account)
    assert len(s["emails"]) == 1 and s["applications"][0]["status"] == "submitted"
    action(account, "apply-message", {"id": s["emails"][0]["id"]})
    assert state(account)["applications"][0]["status"] == "interview requested"
    action(account, "disconnect-mail", {})
    assert not state(account)["mailConnected"]


def test_scheduled_reminder_and_retention(account, portal_server):
    aid = onboard(account, "standard")
    worker.tick()
    action(account, "remind", {"id": aid, "due": "2020-01-01T00:00:00+00:00"})
    with db.transaction() as c:
        c.execute(db.browsers.update().values(created="2020-01-01T00:00:00+00:00"))
    scheduler.cycle()
    scheduler.cycle()
    s = state(account)
    assert (
        s["reminders"][0]["sent"]
        and sum("Follow up" in n["message"] for n in s["notifications"]) == 1
    )
    assert (
        account.get("/api/v1/screenshots/" + str(s["sessions"][0]["id"])).status_code
        == 404
    )


def test_api_size_and_login_limit(client):
    r = client.post("/api/v1/auth/register", content=b"x" * 5_400_000)
    assert r.status_code == 413
    for _ in range(12):
        assert (
            client.post(
                "/api/v1/auth/login",
                json={
                    "email": "no@example.invalid",
                    "password": "fictional-only-password",
                },
            ).status_code
            == 401
        )
    assert client.post("/api/v1/auth/login", json={}).status_code == 429


def test_schema_matches_migrations():
    i = inspect(db.engine)
    for table in db.meta.sorted_tables:
        assert {c["name"] for c in i.get_columns(table.name)} == set(table.c.keys())


def test_salary_review_and_preference_rules():
    j = normalize(
        {
            "title": "Developer",
            "employer": "Studio",
            "skills": "SQL",
            "workplace": "remote",
            "description": "Remote business applications",
        },
        "test",
    )
    m = match(
        j,
        {},
        [{"kind": "skill", "text": "SQL", "verified": True}],
        {
            **DEFAULT_PREFS,
            "titles": ["developer"],
            "workplaces": ["remote"],
            "salary_min": 85000,
        },
    )
    assert m["score"] == 100 and m["recommendation"] == "review" and m["questions"]
