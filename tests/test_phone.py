import json
import time
import httpx
import pytest
from app import db, discovery, posting_links, notifications, confirmation
from .test_workflow import action, state
from .test_live import config, seed, mock_client, FORM, status
from app import worker


def test_paste_links_background_and_manual_completion(account, monkeypatch):
    urls = [
        "https://job-boards.greenhouse.io/demo/jobs/17",
        "https://jobs.lever.co/demo/lever-23",
        "https://jobs.ashbyhq.com/demo/ash-42",
        "https://jobs.example.invalid/vacancy",
    ]
    calls = []

    def fetch(url):
        calls.append(url)
        if url.endswith("/jobs/17"):
            return json.dumps({"title": "Developer", "id": 17, "absolute_url": urls[0]})
        if "/postings/demo/lever-23" in url:
            return json.dumps(
                {"text": "Analyst", "id": "lever-23", "hostedUrl": urls[1]}
            )
        if "/posting-api/job-board/demo" in url:
            return json.dumps(
                {
                    "jobs": [
                        {"title": "Engineer", "jobUrl": urls[2]},
                        {"title": "Other listing", "jobUrl": urls[2] + "0"},
                    ]
                }
            )
        raise AssertionError("Unexpected outbound request")

    monkeypatch.setattr(discovery, "fetch", fetch)
    action(
        account,
        "queue-links",
        {"links": "\n".join([*urls, urls[0] + "?utm_source=feed"])},
    )
    assert not calls
    queued = state(account)["postingLinks"]
    assert len(queued) == 4 and all(x["status"] == "queued" for x in queued)
    assert action(account, "queue-links", {"links": urls[0]})["added"] == 0
    # A previous scheduler died after claiming the first item.
    with db.transaction() as c:
        c.execute(
            db.posting_links.update()
            .where(db.posting_links.c.id == queued[0]["id"])
            .values(status="reading", lease=time.time() - 1)
        )
    for _ in urls:
        assert posting_links.process_next()
    assert not posting_links.process_next()
    s = state(account)
    assert {j["source"] for j in s["jobs"]} == {
        "lever:demo",
        "greenhouse:demo",
        "ashby:demo",
    }
    assert len(calls) == 3
    pending = next(x for x in s["postingLinks"] if x["status"] == "needs details")
    action(
        account,
        "import",
        {
            "kind": "manual",
            "title": "Data engineer",
            "employer": "Fixture",
            "link_id": pending["id"],
        },
    )
    assert len(state(account)["jobs"]) == 4
    assert all(x["status"] == "imported" for x in state(account)["postingLinks"])


@pytest.mark.parametrize(
    "bad",
    [
        "http://jobs.example.invalid/job",
        "https://127.0.0.1/job",
        "https://user:password@site.invalid/job",
        "https://site.invalid/job?access_token=private",
    ],
)
def test_invalid_link_batch_is_atomic(account, bad):
    res = account.post(
        "/api/v1/actions/queue-links",
        json={"links": "https://jobs.lever.co/demo/17\n" + bad},
    )
    assert res.status_code == 422 and not state(account)["postingLinks"]


def test_alert_private_inbox_only(monkeypatch):
    sent = []
    monkeypatch.setenv("AUTOAPPLY_WORKSPACE_URL", "https://workspace.example.invalid")
    monkeypatch.setenv(
        "AUTOAPPLY_CHAT_WEBHOOK",
        "https://chat.googleapis.com/v1/spaces/fixture/messages?key=mock&token=mock",
    )

    def post(self, url, json):
        sent.append(json["text"])
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.Client, "post", post)
    notifications.deliver("google_chat", confirmed=True)
    assert sent == [
        "An application confirmation is available in your private AutoApply workspace.\nhttps://workspace.example.invalid/#notifications"
    ]
    monkeypatch.setenv(
        "AUTOAPPLY_WORKSPACE_URL", "https://workspace.example.invalid/?code=private"
    )
    with pytest.raises(ValueError):
        notifications.deliver("google_chat")
    assert len(sent) == 1


def test_image_failure_preserves_receipt(account, monkeypatch, tmp_path):
    rule = config(monkeypatch, tmp_path)
    posts = []

    def employer(r):
        if r.method == "POST":
            posts.append(r.url.path)
            return httpx.Response(303, headers={"Location": "/jobs/17/receipt"})
        if r.url.path.endswith("/receipt"):
            return (
                httpx.Response(200, text='<p id="reference">OK-170</p>')
                if posts
                else httpx.Response(404)
            )
        return httpx.Response(200, text=FORM)

    def unavailable(*args):
        raise RuntimeError("Browser offline")

    real_capture = confirmation.capture
    monkeypatch.setattr(confirmation, "capture", unavailable)
    mock_client(monkeypatch, employer)
    aid = seed(account, rule)
    worker.tick()
    worker.tick()
    assert status(account, aid) == "submitted" and not worker.tick() and len(posts) == 1
    with db.transaction() as c:
        row = db.first(c, db.browsers, db.browsers.c.capture_source.is_not(None))
        assert row and b"OK-170" not in row["capture_source"]
        c.execute(
            db.browsers.update()
            .where(db.browsers.c.id == row["id"])
            .values(next_capture=0)
        )
    monkeypatch.setattr(confirmation, "capture", real_capture)
    db.engine.dispose()
    assert worker.tick() and len(posts) == 1 and not worker.tick()
    assert account.get("/api/v1/screenshots/" + str(row["id"])).content.startswith(
        b"\x89PNG"
    )
    assert (
        len(
            [
                n
                for n in state(account)["notifications"]
                if n["confirmed_application_id"] == aid
            ]
        )
        == 1
    )
