"""Opt-in, operator-verified employer form contracts. All payload writes use one pinned destination."""

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import httpx
from lxml import html
from .discovery import PublicTLS
from .domain import docx_bytes


def enabled():
    return os.getenv("AUTOAPPLY_ENABLE_LIVE") == "1"


def secure_url(value):
    u = urlsplit(value)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.password
        or u.port not in (None, 443)
        or u.fragment
        or any(ord(ch) < 33 for ch in value)
    ):
        raise ValueError("Route must use a public HTTPS URL.")
    return value


def routes(job):
    if not enabled():
        return []
    filename = os.getenv("AUTOAPPLY_ROUTES_FILE", "")
    if not filename:
        return []
    rules = json.loads(Path(filename).read_text(encoding="utf-8"))
    for rule in rules:
        if (
            rule["employer"].casefold() != job["employer"].casefold()
            or rule["source"] != job["source"]
        ):
            continue
        if "listing" in rule:
            if job["url"] != rule["listing"]:
                continue
        elif not job["source"].startswith(("greenhouse:", "lever:", "ashby:")):
            continue
        ident = str(job["external_id"])
        result = []
        for role in ("company", "board"):
            if role not in rule:
                continue
            entry = dict(rule[role])
            if "listing" not in rule and any(
                "{id}" not in entry[k] for k in ("form", "submit", "confirmation")
            ):
                raise ValueError(
                    "A board-wide contract requires requisition-specific addresses."
                )
            for key in ("form", "submit", "confirmation"):
                if "{id}" in entry[key] and not re.fullmatch(
                    r"[A-Za-z0-9_-]{1,150}", ident
                ):
                    raise ValueError("Invalid requisition identifier.")
                entry[key] = secure_url(entry[key].replace("{id}", ident))
            if (
                len(
                    {
                        urlsplit(entry[k]).netloc
                        for k in ("form", "submit", "confirmation")
                    }
                )
                != 1
            ):
                raise ValueError("Each route must stay on one approved origin.")
            if (
                not entry.get("form_id")
                or not entry.get("receipt_id")
                or not entry.get("fields")
                or not re.fullmatch(r"[a-f0-9]{64}", entry.get("form_text_sha256", ""))
            ):
                raise ValueError("Incomplete form contract.")
            if "device" in entry:
                for key in ("authorization", "token", "verification"):
                    secure_url(entry["device"][key])
            entry["role"] = role
            result.append(entry)
        return result
    return []


def fingerprint(rule):
    return hashlib.sha256(json.dumps(rule, sort_keys=True).encode()).hexdigest()


class PinnedTransport(httpx.BaseTransport):
    def handle_request(self, request):
        u = urlsplit(secure_url(str(request.url)))
        conn = PublicTLS(u.hostname, timeout=12)
        try:
            conn.request(
                request.method,
                (u.path or "/") + ("?" + u.query if u.query else ""),
                body=request.read(),
                headers=dict(request.headers),
            )
            r = conn.getresponse()
            if r.getheader("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("Unexpected encoded response.")
            data = r.read(2_000_001)
            if len(data) > 2_000_000:
                raise ValueError("Employer response exceeded the limit.")
            return httpx.Response(
                r.status, headers=r.getheaders(), content=data, request=request
            )
        finally:
            conn.close()


def client():
    return httpx.Client(
        transport=PinnedTransport(),
        trust_env=False,
        follow_redirects=False,
        headers={"User-Agent": "AutoApply/1.0", "Accept-Encoding": "identity"},
    )


@dataclass
class Outcome:
    stage: str
    message: str = ""
    selected: str = ""
    auth: dict = field(default_factory=dict)
    confirmation_page: bytes = field(default=b"", repr=False)
    receipt_element: str = ""


def device_start(c, rule):
    cfg = rule["device"]
    r = c.post(
        cfg["authorization"],
        data={"client_id": cfg["client_id"], "scope": cfg["scope"]},
    )
    if not r.is_success:
        return Outcome(
            "interruption", "Employer sign-in could not start. Review this application."
        )
    body = r.json()
    if body.get("verification_uri") != cfg["verification"]:
        return Outcome(
            "interruption",
            "The employer returned an unrecognized verification address.",
        )
    lifetime = min(1800, int(body["expires_in"]))
    interval = max(5, int(body.get("interval", 5)))
    return Outcome(
        "device",
        "Complete sign-in and MFA on the employer’s verification page.",
        fingerprint(rule),
        {
            "code": body["device_code"],
            "user_code": body["user_code"],
            "verification": cfg["verification"],
            "expires": time.time() + lifetime,
            "interval": interval,
            "next": time.time() + interval,
        },
    )


def poll_device(c, rule, auth):
    if time.time() >= auth["expires"]:
        return Outcome(
            "interruption", "Employer sign-in expired. Start verification again."
        )
    if time.time() < auth["next"]:
        return Outcome("device_wait", auth=auth)
    cfg = rule["device"]
    r = c.post(
        cfg["token"],
        data={
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "device_code": auth["code"],
            "client_id": cfg["client_id"],
        },
    )
    data = r.json()
    if (
        r.is_success
        and data.get("token_type", "").lower() == "bearer"
        and data.get("access_token")
    ):
        return Outcome(
            "authorized",
            auth={
                "access": data["access_token"],
                "expires": time.time() + min(int(data.get("expires_in", 300)), 3600),
            },
        )
    if (
        data.get("error") in ("authorization_pending", "slow_down")
        or r.status_code == 429
    ):
        interval = auth["interval"] + (
            5 if data.get("error") == "slow_down" or r.status_code == 429 else 0
        )
        return Outcome(
            "device_wait",
            auth={**auth, "interval": interval, "next": time.time() + interval},
        )
    return Outcome("interruption", "Employer authorization was declined or expired.")


def form_text(form):
    return " ".join(
        " ".join(
            form.xpath(".//text()[not(ancestor::script or ancestor::style)]")
        ).split()
    )


def prepare_form(page, rule, snap):
    tree = html.fromstring(page.content)
    if tree.xpath('//input[@type="password" or @autocomplete="one-time-code"]'):
        return Outcome(
            "sign-in", "Sign in and verify your identity directly with the employer."
        )
    if tree.xpath('//*[contains(translate(@src,"CAPTCHA","captcha"),"captcha")]'):
        return Outcome(
            "interruption",
            "Employer authentication or verification requires your attention.",
        )
    forms = tree.xpath("//form[@id=$id]", id=rule["form_id"])
    if len(forms) != 1:
        return Outcome(
            "interruption",
            "The employer form changed. Review the route before continuing.",
        )
    form = forms[0]
    if tree.xpath("//*[@form=$id]", id=rule["form_id"]) or form.xpath(
        ".//*[@formaction or @formmethod or @form or @formnovalidate] | .//fieldset[@disabled]"
    ):
        return Outcome(
            "interruption",
            "The form contains routing overrides or unsupported grouped controls.",
        )
    if (
        form.get("method", "get").lower() != "post"
        or urljoin(rule["form"], form.get("action", "")) != rule["submit"]
    ):
        return Outcome("interruption", "The employer submission address changed.")
    visible = form_text(form)
    if re.search(
        r"\b(?:artificial intelligence|generative AI|automated applications?|automation tools?|AI[- ](?:generated|assisted|tools?)|use (?:of )?AI)\b",
        form_text(tree),
        re.I,
    ):
        return Outcome(
            "interruption",
            "Review the employer’s automation policy or disclosure and complete this form personally.",
        )
    if hashlib.sha256(visible.encode()).hexdigest() != rule["form_text_sha256"]:
        return Outcome(
            "interruption",
            "The employer form or its declarations changed. Review the workflow before continuing.",
        )
    fields = {}
    files = {}
    seen = set()
    # A verified contract lists every successful control, including CSRF and submitter values.
    for el in form.xpath(".//input|.//select|.//textarea|.//button"):
        if el.get("disabled") is not None:
            continue
        typ = el.get("type", "submit" if el.tag == "button" else "text").lower()
        name = el.get("name")
        if typ in ("submit", "button") and not name:
            continue
        spec = rule["fields"].get(name)
        if not spec or name in seen:
            return Outcome(
                "interruption", "An unfamiliar control requires a new form review."
            )
        seen.add(name)
        kind = spec["from"]
        if (
            typ in ("password", "reset", "image")
            or el.get("autocomplete") == "one-time-code"
        ):
            return Outcome(
                "interruption", "Verify identity directly with the employer."
            )
        if kind == "hidden" and typ == "hidden":
            value = el.get("value", "")
            if name.casefold() not in (
                "csrf",
                "_csrf",
                "csrf_token",
                "csrfmiddlewaretoken",
                "authenticity_token",
                "__requestverificationtoken",
            ) and ("value" not in spec or value != spec["value"]):
                return Outcome(
                    "interruption",
                    "A hidden form parameter needs operator verification.",
                )
            fields[name] = value
            continue
        if kind == "submit" and typ == "submit":
            if el.get("value", "") != spec["value"]:
                return Outcome("interruption", "Submit control changed.")
            fields[name] = spec["value"]
            continue
        label_text = (
            el.get("aria-label")
            or " ".join(
                x.text_content().strip()
                for x in tree.xpath("//label[@for=$id]", id=el.get("id", ""))
                if el.get("id")
            )
            or " ".join(x.text_content().strip() for x in el.iterancestors("label"))
        )
        if not label_text or " ".join(label_text.split()) != spec.get("label"):
            return Outcome(
                "interruption", "A field label changed. Review the employer form."
            )
        if kind == "resume" and typ == "file":
            files[name] = (
                "resume.docx",
                docx_bytes(snap["name"], snap["resume"]),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        elif (
            kind in ("name", "email", "cover")
            and typ in ("text", "email")
            and el.tag in ("input", "textarea")
        ):
            fields[name] = snap[kind]
        elif kind == "answer":
            q = spec["label"]
            if q not in snap["answers"]:
                return Outcome("question", q)
            value = snap["answers"][q]
            if el.tag == "select":
                choices = [
                    o
                    for o in el.xpath(".//option")
                    if o.text_content().strip() == value and o.get("disabled") is None
                ]
                if len(choices) != 1:
                    return Outcome(
                        "validation", "The approved answer is unavailable in this form."
                    )
                fields[name] = choices[0].get("value", value)
            elif typ == "checkbox":
                if value.casefold() not in ("yes", "no") or (
                    value.casefold() == "no" and "required" in el.attrib
                ):
                    return Outcome("validation", "A required declaration needs review.")
                if value.casefold() == "yes":
                    fields[name] = el.get("value", "on")
            elif typ in ("text", "email", "tel", "number") and el.tag in (
                "textarea",
                "input",
            ):
                fields[name] = value
            else:
                return Outcome("interruption", "This field type needs review.")
        else:
            return Outcome(
                "interruption", "Field type differs from the verified contract."
            )
    if seen != set(rule["fields"]):
        return Outcome("interruption", "Expected employer fields are missing.")
    return fields, files


def receipt(response, rule):
    if response.status_code != 200 or str(response.url) != rule["confirmation"]:
        return ""
    nodes = html.fromstring(response.content).xpath(
        "//*[@id=$id]/text()", id=rule["receipt_id"]
    )
    if len(nodes) == 1 and re.fullmatch(r"[A-Za-z0-9_-]{3,85}", nodes[0].strip()):
        return nodes[0].strip()
    return ""


def dispatch(c, rule, fields, files, headers, authorize):
    key = fingerprint(rule)
    if rule["confirmation"] != rule["submit"]:
        prior = c.get(rule["confirmation"], headers=headers)
        if prior.status_code not in (200, 404) or (
            prior.content and receipt(prior, rule)
        ):
            return Outcome(
                "interruption",
                "Review the existing employer status before submission.",
                key,
            )
    if not authorize():
        return Outcome(
            "interruption",
            "Approval, preferences or destination changed before submission.",
            key,
        )
    try:
        r = c.post(
            rule["submit"],
            data=fields,
            files=files or None,
            headers={**headers, "Referer": rule["form"]},
        )
        if (
            r.status_code in (302, 303)
            and urljoin(rule["submit"], r.headers.get("location", ""))
            == rule["confirmation"]
        ):
            r = c.get(rule["confirmation"], headers=headers)
        reference = receipt(r, rule)
        if reference:
            return Outcome(
                "submitted",
                reference,
                key,
                confirmation_page=r.content,
                receipt_element=rule["receipt_id"],
            )
    except Exception:
        pass
    return Outcome(
        "uncertain",
        "The submission was sent but the employer receipt could not be verified.",
        key,
    )


def execute(snap, submitting=False, poll=False, authorize=None):
    # Resolve on every attempt so edits or revocation cannot redirect an existing approval.
    candidates = routes(snap["listing"])
    selected = snap.get("selected_route")
    if selected:
        candidates = [r for r in candidates if fingerprint(r) == selected]
    if not candidates:
        return Outcome(
            "interruption", "No verified live route is available for this listing."
        )
    with client() as c:
        for rule in candidates:
            c.cookies.clear()
            key = fingerprint(rule)
            auth = snap.get("employer_auth", {})
            if poll:
                return poll_device(c, rule, auth)
            headers = {}
            if auth.get("access") and auth["expires"] > time.time() and selected == key:
                headers["Authorization"] = "Bearer " + auth["access"]
            pre = c.get(rule["form"], headers=headers)
            if pre.status_code in (404, 410) and not selected and not submitting:
                continue
            if pre.status_code == 401 and "device" in rule:
                return device_start(c, rule)
            if pre.status_code == 401 or (
                pre.is_redirect
                and any(
                    urljoin(rule["form"], pre.headers.get("location", "")).startswith(
                        origin.rstrip("/") + "/"
                    )
                    for origin in rule.get("interactive_origins", [])
                )
            ):
                return Outcome(
                    "sign-in",
                    "Sign in and verify your identity directly with the employer.",
                    key,
                )
            if pre.status_code != 200:
                return Outcome(
                    "interruption",
                    "Employer access requires review. Open the employer site to check its requirements.",
                    key,
                )
            parsed = prepare_form(pre, rule, snap)
            if isinstance(parsed, Outcome):
                parsed.selected = key
                return parsed
            if not submitting:
                return Outcome(
                    "prepared", "Prepared verified " + rule["role"] + " form.", key
                )
            if selected != key:
                return Outcome(
                    "interruption", "Review the selected destination before submission."
                )
            fields, files = parsed
            return dispatch(c, rule, fields, files, headers, authorize)
    return Outcome(
        "interruption", "Neither configured route is available for this requisition."
    )
