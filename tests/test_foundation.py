import pytest
from app.domain import (
    docx_bytes,
    parse_resume,
    normalize,
    interpret,
    match,
    DEFAULT_PREFS,
)
from app.discovery import demo_records
from app.providers import config


def test_extract_skills():
    text, facts = parse_resume(
        "cv.docx", docx_bytes("Candidate", ["Skills: Python, SQL"])
    )
    assert {"kind": "skill", "text": "SQL"} in facts
    assert "Python" in text


@pytest.mark.parametrize("data", [b"", b"malformed", b"x" * 5_242_881])
def test_reject_bad_uploads(data):
    with pytest.raises(ValueError):
        parse_resume("file.docx", data)


def test_natural_preferences():
    p = interpret(
        "Find remote or hybrid database engineer positions paying at least $85,000. Exclude sales"
    )
    assert (
        p["salary_min"] == 85000
        and p["workplaces"] == ["remote", "hybrid"]
        and "sales" in p["excluded_categories"]
    )


def test_match_unknown_and_exclusion():
    j = normalize(demo_records()[0], "fixture")
    f = [
        {"kind": "skill", "text": "Python", "verified": True},
        {"kind": "skill", "text": "SQL", "verified": False},
    ]
    m = match(j, {}, f, {**DEFAULT_PREFS, "excluded_employers": [j["employer"]]})
    assert (
        m["matching"] == ["Python"]
        and "SQL" in m["missing"]
        and m["recommendation"] == "skip"
    )


def test_provider_allowlist():
    with pytest.raises(ValueError):
        config({"kind": "compatible", "base_url": "http://127.0.0.1:1"})


def test_identity_normalization():
    j = demo_records()[0]
    assert (
        normalize(j, "a")["identity"]
        == normalize({**j, "url": j["url"] + "#apply"}, "b")["identity"]
    )
