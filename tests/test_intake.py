"""Account-scoped inputs and submission policies that matter to unattended intake."""

import hashlib
import httpx
from lxml import html
from app import live, worker, scheduler
from .test_live import FORM, config, mock_client, seed, status
from .test_workflow import action, state


def test_changed_hidden_routing_parameter_stops_before_preparation():
    from .test_live import contract

    rule = contract("fixture.invalid")
    rule["fields"]["opening"] = {"from": "hidden", "value": "17"}
    changed = FORM.replace('name="csrf"', 'name="opening"')
    assert (
        live.prepare_form(
            httpx.Response(200, text=changed),
            rule,
            {"name": "Fixture", "email": "test@example.invalid"},
        ).stage
        == "interruption"
    )


def test_about_me_requires_verification_and_separate_reuse(account):
    text = "I design accessible interfaces.\n\nI maintain SQL reports."
    assert action(account, "about-me", {"text": text})["added"] == 2
    assert action(account, "about-me", {"text": text})["added"] == 0
    current = state(account)
    assert all(
        not f["verified"] and f["kind"] == "background" for f in current["facts"]
    )
    assert not current["answers"]
    action(account, "about-me", {"text": text, "approve_intro": True})
    template = state(account)["answers"][0]
    assert (
        template["question"] == "Tell us about yourself"
        and template["answer"] == text
        and template["reusable"]
    )
    fact = current["facts"][0]
    action(account, "fact", {**fact, "verified": True})
    assert any(f["verified"] for f in state(account)["facts"])


def test_weighted_score_cannot_override_requested_title(account, monkeypatch, tmp_path):
    rule = config(monkeypatch, tmp_path)
    aid = seed(account, rule)
    prefs = state(account)["preferences"]
    action(
        account,
        "preferences",
        {**prefs, "titles": ["Astronomer"], "weights": {**prefs["weights"], "role": 0}},
    )
    job = next(j for j in state(account)["jobs"] if j["employer"] == "Fixture Studio")
    assert (
        job["match"]["score"] >= prefs["threshold"]
        and job["match"]["recommendation"] == "review"
    )
    mock_client(monkeypatch, lambda r: httpx.Response(200, text=FORM))
    worker.tick()
    assert status(account, aid) == "awaiting approval"
    scheduler.queue_matches()
    assert not worker.tick()


def test_ai_disclosure_requires_personal_response_even_with_matching_hash():
    altered = FORM.replace(
        "Apply</button>", "I certify I did not use AI tools</button>"
    )
    from .test_live import contract

    r = contract("fixture.invalid")
    r["form_text_sha256"] = hashlib.sha256(
        live.form_text(html.fromstring(altered)).encode()
    ).hexdigest()
    assert (
        live.prepare_form(httpx.Response(200, text=altered), r, {}).stage
        == "interruption"
    )


def test_existing_employer_receipt_prevents_second_post(account, monkeypatch, tmp_path):
    rule = config(monkeypatch, tmp_path)
    writes = []

    def handle(request):
        if request.method == "POST":
            writes.append(request.url.path)
        return httpx.Response(
            200,
            text=FORM
            if request.url.path.endswith("/17")
            else '<span id="reference">ALREADY-17</span>',
        )

    mock_client(monkeypatch, handle)
    aid = seed(account, rule)
    worker.tick()
    worker.tick()
    assert not writes and status(account, aid) == "awaiting user input"


def test_consent_revoked_during_final_preflight(account, monkeypatch, tmp_path):
    rule = config(monkeypatch, tmp_path)
    writes = []

    def handle(request):
        if request.method == "POST":
            writes.append(request.url.path)
        if request.url.path.endswith("/receipt"):
            action(account, "settings", {"mode": "assisted", "live": False})
            return httpx.Response(404)
        return httpx.Response(200, text=FORM)

    mock_client(monkeypatch, handle)
    aid = seed(account, rule)
    worker.tick()
    worker.tick()
    assert not writes and status(account, aid) == "awaiting user input"
