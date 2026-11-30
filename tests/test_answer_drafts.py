import json
import os

import pytest

from app import answer_drafts, worker
from tests.test_workflow import action, onboard, state


def fact(ident, text, verified=True):
    return {
        "id": ident,
        "kind": "background",
        "text": text,
        "verified": verified,
        "source": "About me",
    }


def test_suggested_answer_stays_in_review_until_approved(
    account, portal_server, monkeypatch
):
    text = "I write short design notes before team reviews."
    action(account, "fact", {"kind": "background", "text": text, "verified": True})
    aid = onboard(account, "unknown")
    assert worker.tick()
    before = state(account)
    app = before["applications"][0]
    review = before["reviews"][0]
    request = {"id": aid, "revision": app["revision"], "review_id": review["id"]}

    def pick(c, uid, payload, task):
        data = json.loads(payload)
        assert data["question"] == review["prompt"] and task == "answer"
        idx = next(f["id"] for f in data["facts"] if f["text"] == text)
        return {
            "provider": "ollama",
            "criteria": {"fact_ids": [idx], "answer": "I led 50 engineers."},
        }

    monkeypatch.setattr(answer_drafts.providers, "invoke", pick)
    proposal = action(account, "application", {**request, "op": "draft"})
    assert (
        proposal["answer"] == text
        and proposal["sources"][0]["source"] == "Manual entry"
    )
    assert state(account)["applications"] == before["applications"]
    assert account.get(f"/api/v1/applications/{aid}/details").json()["answers"] == {}
    action(
        account,
        "application",
        {**request, "op": "respond", "answer": text, "remember": True},
    )
    assert (
        account.get(f"/api/v1/applications/{aid}/details").json()["answers"][
            review["prompt"]
        ]
        == text
    )
    assert (
        account.post(
            "/api/v1/actions/application", json={**request, "op": "draft"}
        ).status_code
        == 422
    )


def test_unverified_changed_sensitive_or_missing_evidence_never_reaches_model(
    monkeypatch,
):
    def unused(*args, **kwargs):
        pytest.fail("This question or fact must stay out of the model request")

    monkeypatch.setattr(answer_drafts.providers, "invoke", unused)
    facts = [fact(1, "I use Python.")]
    for question in [
        "What is your veteran status?",
        "What technical skills and disabilities do you have?",
        "How many years of Python experience do you have?",
        "Preferred contact window",
    ]:
        assert not answer_drafts.draft(None, 1, question, facts, facts)["answer"]
    for current in [[], [fact(1, "I use SQL.")], [fact(1, "I use Python.", False)]]:
        assert not answer_drafts.draft(
            None, 1, "Describe your Python experience.", facts, current
        )["answer"]


@pytest.mark.parametrize("ids", [[47], [True], ["1"]])
def test_unknown_citations_cannot_create_an_answer(ids, monkeypatch):
    monkeypatch.setattr(
        answer_drafts.providers,
        "invoke",
        lambda *a, **k: {"provider": "ollama", "criteria": {"fact_ids": ids}},
    )
    facts = [fact(1, "I use SQL.")]
    assert not answer_drafts.draft(
        None, 1, "Describe your SQL experience.", facts, facts
    )["answer"]


@pytest.mark.skipif(
    not os.getenv("AUTOAPPLY_TEST_LOCAL_MODEL"),
    reason="Optional isolated Ollama smoke test",
)
def test_local_model_answers_from_real_evidence(account, monkeypatch):
    from app import db

    url = "http://127.0.0.1:19748"
    monkeypatch.setenv("AI_ALLOWED_BASES", url)
    action(
        account,
        "provider",
        {"kind": "ollama", "base_url": url, "model": "qwen2.5:0.5b", "timeout": 30},
    )
    facts = [
        fact(1, "I built SQL reports to track weekly inventory."),
        fact(2, "I organized weekly design workshops."),
    ]
    with db.transaction() as c:
        uid = c.execute(db.users.select()).mappings().one()["id"]
        result = answer_drafts.draft(
            c, uid, "Describe your SQL reporting experience.", facts, facts
        )
    assert result["provider"] == "ollama" and result["answer"] == facts[0]["text"], (
        result
    )


@pytest.mark.skipif(
    not os.getenv("AUTOAPPLY_TEST_DRAFT_UI"), reason="Requires the local web frontend"
)
def test_phone_reviews_and_saves_grounded_answer(account, portal_server, monkeypatch):
    from urllib.parse import urlsplit
    from playwright.sync_api import expect, sync_playwright
    from scripts.ui_check import options

    text = (
        "My preferred collaboration style is to write design notes before team reviews."
    )
    action(account, "fact", {"kind": "background", "text": text, "verified": True})
    aid = onboard(account, "unknown")
    assert worker.tick()
    if os.getenv("AUTOAPPLY_TEST_LOCAL_MODEL"):
        import httpx

        action(
            account,
            "provider",
            {"kind": "ollama", "model": "qwen2.5:0.5b", "timeout": 30},
        )
        post = httpx.Client.post

        def local_model(client, url, *args, **kwargs):
            if url == "http://ollama:11434/api/chat":
                url = "http://127.0.0.1:19748/api/chat"
            return post(client, url, *args, **kwargs)

        monkeypatch.setattr(httpx.Client, "post", local_model)

    # Serve the production React UI against this fixture's signed-in, isolated API/database.
    def backend(route):
        req = route.request
        path = urlsplit(req.url)
        response = account.request(
            req.method,
            path.path + ("?" + path.query if path.query else ""),
            content=req.post_data_buffer,
            headers={
                "content-type": req.headers.get("content-type", "application/json")
            },
        )
        route.fulfill(
            status=response.status_code,
            content_type=response.headers.get("content-type"),
            body=response.content,
        )

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(**options)
        page = browser.new_page(
            viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True
        )
        page.route("**/api/v1/**", backend)
        page.goto("http://127.0.0.1:8787/#notifications")
        page.get_by_role("button", name="Review", exact=True).click()
        if not os.getenv("AUTOAPPLY_TEST_LOCAL_MODEL"):
            page.get_by_role("button", name="Draft from my verified facts").click()
        expect(page.get_by_label("Your response")).to_have_value(text, timeout=35000)
        assert (
            account.get(f"/api/v1/applications/{aid}/details").json()["answers"] == {}
        )
        page.get_by_role("button", name="Save answer and resume").click()
        expect(page.get_by_label("Your response")).to_have_count(0)
        browser.close()
    assert (
        account.get(f"/api/v1/applications/{aid}/details").json()["answers"][
            "Describe your preferred collaboration style"
        ]
        == text
    )
