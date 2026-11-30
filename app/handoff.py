"""Foreground sign-in on a dedicated workstation. The applicant interacts with the employer directly."""

import ipaddress
import json
import os
import socket
import time
from urllib.parse import urlsplit
import httpx
from playwright.sync_api import sync_playwright
from . import live


def available():
    return os.getenv("AUTOAPPLY_DESKTOP_HANDOFF") == "1" and live.enabled()


def remote_viewer(email):
    """Link a personal installation to an operator-managed, separately authenticated desktop."""
    if (
        not available()
        or not email
        or email.casefold() != os.getenv("AUTOAPPLY_DESKTOP_OWNER", "").casefold()
    ):
        return None
    value = os.getenv("AUTOAPPLY_WORKER_DESKTOP_URL", "")
    u = urlsplit(value)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.password
        or u.query
        or u.fragment
        or "\\" in value
        or any(ord(c) < 33 for c in value)
    ):
        return None
    return value


def allowed(email):
    return available() and (
        not os.getenv("AUTOAPPLY_WORKER_DESKTOP_URL")
        or remote_viewer(email) is not None
    )


def browser_options(hosts):
    rules = []
    for host in sorted(hosts):
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        if not addresses or any(
            not ipaddress.ip_address(x[4][0]).is_global for x in addresses
        ):
            raise ValueError("Public employer origins required.")
        address = addresses[0][4][0]
        rules.append(
            "MAP " + host + " " + ("[" + address + "]" if ":" in address else address)
        )
    opts = {
        "headless": False,
        "args": [
            "--no-proxy-server",
            "--host-resolver-rules=" + ", ".join(rules + ["MAP * ~NOTFOUND"]),
        ],
    }
    if os.getenv("BROWSER_EXECUTABLE"):
        opts["executable_path"] = os.environ["BROWSER_EXECUTABLE"]
    return opts


def session_client():
    return live.client()


def show_review(browser, rule, fields, files):
    from html import escape

    # A read-only local preview is generated from the same data that dispatch sends.
    ctx = browser.new_context(
        java_script_enabled=False, offline=True, accept_downloads=False
    )
    page = ctx.new_page()
    rows = []
    for name, spec in rule["fields"].items():
        if spec["from"] in ("hidden", "submit"):
            continue
        value = files[name][0] if name in files else fields.get(name, "Unchecked")
        rows.append(
            "<dt>" + escape(spec["label"]) + "</dt><dd>" + escape(value) + "</dd>"
        )
    page.set_content(
        "<title>AutoApply application review</title><main><h1>Application review</h1><p>"
        + escape(rule["form"])
        + "</p><dl>"
        + "".join(rows)
        + "</dl><p>Review and approve in your private AutoApply workspace.</p></main>"
    )
    return page


def run(snap, automatic, authorize, active, prepared, approved, timeout=300):
    rule = next(
        (
            r
            for r in live.routes(snap["listing"])
            if live.fingerprint(r) == snap.get("selected_route")
        ),
        None,
    )
    if not available() or not rule or not rule.get("interactive_origins"):
        return live.Outcome(
            "interruption", "Desktop employer verification is unavailable."
        )
    origins = {live.secure_url(v).rstrip("/") for v in rule["interactive_origins"]}
    target = urlsplit(rule["form"])
    origins.add(target.scheme + "://" + target.netloc)
    if any(urlsplit(v).path or urlsplit(v).query for v in origins):
        raise ValueError("Configure exact sign-in origins.")
    hosts = {urlsplit(v).hostname for v in origins}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**browser_options(hosts))
        ctx = browser.new_context(service_workers="block", accept_downloads=False)
        ctx.set_default_timeout(5000)

        def guard(route):
            req = route.request
            u = urlsplit(req.url)
            if u.scheme + "://" + u.netloc not in origins or (
                req.url == rule["submit"] and req.method == "POST"
            ):
                return route.abort()
            route.continue_()

        ctx.route("**/*", guard)
        ctx.route_web_socket("**/*", lambda ws: ws.close())
        page = ctx.new_page()
        gate = time.monotonic() + timeout
        try:
            page.goto(rule["form"], wait_until="domcontentloaded", timeout=20000)
            selector = "form[id=" + json.dumps(rule["form_id"]) + "]"
            while time.monotonic() < gate:
                if not active():
                    return live.Outcome(
                        "interruption", "Employer run is no longer authorized."
                    )
                if (
                    page.url == rule["form"]
                    and page.locator(selector).count() == 1
                    and not page.locator(
                        'input[type=password],input[autocomplete=one-time-code],iframe[src*="captcha" i]'
                    ).count()
                ):
                    break
                page.wait_for_timeout(450)
            else:
                return live.Outcome(
                    "interruption",
                    "Employer sign-in timed out. Reopen the employer browser to continue.",
                )
            parsed = live.prepare_form(
                httpx.Response(200, text=page.content()), rule, snap
            )
            if isinstance(parsed, live.Outcome):
                return parsed
            fields, files = parsed
            # Carry only cookies applicable to this contract into the in-memory, same-origin HTTP client.
            # Never persist browser state or copy identity-provider cookies to other origins.
            with session_client() as c:
                for cookie in ctx.cookies(
                    [rule["form"], rule["submit"], rule["confirmation"]]
                ):
                    c.cookies.set(
                        cookie["name"],
                        cookie["value"],
                        domain=target.hostname,
                        path=cookie["path"],
                    )
                preview = show_review(browser, rule, fields, files)
                ctx.close()
                if not automatic:
                    prepared()
                    while time.monotonic() < gate and active() and not approved():
                        preview.wait_for_timeout(250)
                    if not approved():
                        return live.Outcome(
                            "interruption",
                            "Employer session ended before application approval.",
                        )
                return live.dispatch(c, rule, fields, files, {}, authorize)
        finally:
            browser.close()
