"""Assemble a reviewable answer from intact, verified career facts."""

import json
import re

from . import providers

PERSONAL = re.compile(
    r"\b(?:self.identif\w*|demograph\w*|race|racial|ethnic\w*|gender|sex\w*|veteran\w*|"
    r"disab\w*|medical|health|religio\w*|nationality|citizen\w*|visa|sponsor\w*|"
    r"authori[sz]\w*|criminal|felon\w*|convict\w*|background check|declare|attest\w*|"
    r"certify|consent|legal|salary|compensation|pay expectations|birth\w*|age|"
    r"pregnan\w*|marital|accommodation\w*|password|secret|verification code)\b",
    re.I,
)
CAREER = re.compile(
    r"\b(?:experience|skills?|projects?|collaborat\w*|teamwork|background|education|"
    r"qualifications?|technolog\w*|tools?|certifications?|accomplish\w*|built|"
    r"yourself|achievements?|technical|challenge\w*|leadership|worked)\b",
    re.I,
)
STOP = set(
    "what where when which would could about please describe preferred your yours yourself you the and for with have how tell example give experience work".split()
)


def draft(c, uid, question, snapshot, current):
    empty = {"answer": "", "sources": [], "provider": "none"}
    if PERSONAL.search(question) or not CAREER.search(question):
        return {**empty, "reason": "This question needs your own answer."}
    verified = {f["id"]: f for f in current if f["verified"]}
    terms = set(re.findall(r"[a-z0-9+#]+", question.lower())) - STOP
    duration = bool(re.search(r"\b(years?|months?|how long)\b", question, re.I))
    choices = []
    for fact in snapshot:
        fresh = verified.get(fact["id"])
        text = fact["text"].strip()
        if (
            not fresh
            or fresh["text"] != fact["text"]
            or fresh["kind"] != fact["kind"]
            or not text
            or len(text) > 800
            or PERSONAL.search(text)
            or "@" in text
            or fact["kind"] == "portfolio"
        ):
            continue
        if duration and not re.search(
            r"\b\d+(?:\.\d+)?\+?\s+(?:months?|years?)\b", text, re.I
        ):
            continue
        overlap = len(terms.intersection(re.findall(r"[a-z0-9+#]+", text.lower())))
        choices.append((overlap, fact))
    choices.sort(key=lambda row: -row[0])
    choices = choices[:10]
    missing = {
        **empty,
        "reason": "No verified detail clearly answers this question. Add a relevant fact or write your response.",
    }
    if not choices:
        return missing
    payload = json.dumps(
        {
            "question": question[:600],
            "facts": [
                {"id": i, "kind": f["kind"], "text": f["text"]}
                for i, (_, f) in enumerate(choices, 1)
            ],
        },
        ensure_ascii=False,
    )
    result = providers.invoke(c, uid, payload, task="answer")
    provider = result["provider"]
    if provider in {"mock", "fallback"}:
        ids = [i for i, (score, _) in enumerate(choices, 1) if score > 0][:2]
    else:
        ids = result["criteria"].get("fact_ids", [])
    if not ids or any(type(i) is not int or not 1 <= i <= len(choices) for i in ids):
        return {**missing, "provider": provider}
    cited = [choices[i - 1][1] for i in dict.fromkeys(ids)]
    # Never accept generated prose or stitch fragments out of a qualified statement.
    answer = " ".join(
        "My skills include " + f["text"].strip().rstrip(".") + "."
        if f["kind"] == "skill"
        else f["text"].strip()
        for f in cited
    )
    return {
        "answer": answer,
        "provider": provider,
        "sources": [{k: f[k] for k in ("id", "source", "text")} for f in cited],
    }
