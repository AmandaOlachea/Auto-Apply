"""Local-only fictional hiring portal. Run separately from the personal-data API."""

import html
import os
import re
import secrets
import sqlite3
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse

from .adapters import REGISTRY

portal = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
ROOT = Path(os.getenv("PORTAL_DATA", ".data/portal"))
ROOT.mkdir(parents=True, exist_ok=True)
SCENARIOS = {
    "standard",
    "conditional",
    "sensitive",
    "multi",
    "auth",
    "mfa",
    "captcha",
    "identity",
    "validation",
    "uncertain",
    "network",
    "expired",
    "unknown",
    "choices",
}


def receipt_db():
    c = sqlite3.connect(ROOT / "receipts.sqlite")
    c.execute(
        "CREATE TABLE IF NOT EXISTS receipts (token TEXT PRIMARY KEY, receipt TEXT NOT NULL UNIQUE)"
    )
    return c


def valid(token, scenario):
    if not re.fullmatch("[a-f0-9]{48}", token) or scenario not in SCENARIOS:
        raise HTTPException(404)


def page(body):
    return HTMLResponse(
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Fictional employer application</title><style>body{font:16px system-ui;background:#f4f6fa;color:#162231;max-width:650px;margin:4rem auto;padding:1rem}main{background:white;padding:2rem;border:1px solid #ccd4de;border-radius:10px}label{display:block;margin:1rem 0}input:not([type=checkbox]):not([type=radio]),select,textarea{display:block;margin-top:.4rem;padding:.5rem;width:90%}button{background:#214e42;color:white;padding:.7rem 1rem;border:0;border-radius:4px}</style><main><small>LOCAL SIMULATION · FICTIONAL EMPLOYER</small>"""
        + body
        + "</main></html>"
    )


@portal.get("/form/{adapter}/{scenario}/{token}")
def form(adapter: str, scenario: str, token: str, step: int = 1):
    valid(token, scenario)
    if adapter not in ("generic", "greenhouse", "lever", "ashby", "workday"):
        raise HTTPException(404)
    base = f"/form/{adapter}/{scenario}/{token}"
    if scenario in ("auth", "mfa", "captcha", "identity", "expired", "network"):
        if scenario == "network":
            raise HTTPException(503)
        return page(
            f'<h1>Interruption</h1><p data-interruption="{scenario}">{scenario.upper()} requires attention.</p>'
        )
    basic = '<label>Full name<input autocomplete="name" name="name" required></label><label>Email address<input type="email" name="email" required></label>'
    upload = (
        '<label>Résumé<input name="resume" type="file" accept=".docx" required></label>'
    )
    extra = ""
    if scenario == "conditional":
        extra = '<label>Preferred contact method<select name="method" onchange="document.getElementById(\'timing\').hidden=false"><option value="">Choose</option><option>Email</option></select></label><div id="timing" hidden><label>Preferred contact window<input name="custom" required></label></div>'
    if scenario in ("sensitive", "unknown"):
        extra = (
            "<label>"
            + (
                "Voluntary self-identification"
                if scenario == "sensitive"
                else "Describe your preferred collaboration style"
            )
            + '<input name="custom" required></label>'
        )
    if scenario == "choices":
        extra = '<fieldset><legend>Preferred work arrangement</legend><label><input type="radio" name="arrangement" value="remote" required>Remote</label><label><input type="radio" name="arrangement" value="hybrid">Hybrid</label></fieldset><label><input type="checkbox" name="updates">Receive application updates</label>'
    contract = REGISTRY[adapter]
    basic = basic.replace("Full name", contract.name_label).replace(
        "Email address", contract.email_label
    )
    upload = upload.replace("Résumé", contract.resume_label)
    if scenario == "multi" and step == 1:
        return page(
            f"<h1>Contact details</h1><form onsubmit=\"sessionStorage.setItem('contact',JSON.stringify(Object.fromEntries(new FormData(this))));location.href='{base}?step=2';return false\">{basic}<button>{contract.next_button}</button></form>"
        )
    if scenario == "multi":
        basic = """<input type="hidden" name="name" id="fullname"><input type="hidden" name="email" id="mail"><script>const saved=JSON.parse(sessionStorage.getItem('contact')||'{}');document.querySelector('#fullname').value=saved.name||'';document.querySelector('#mail').value=saved.email||'';</script>"""
    if scenario == "validation":
        extra = '<p role="alert">Employer validation requires a correction.</p>'
    return page(
        f'<h1>{html.escape(adapter.title())} application</h1><form method="post" action="{base}" enctype="multipart/form-data">{basic}{upload}{extra}<button>{contract.submit_button}</button></form>'
    )


@portal.post("/form/{adapter}/{scenario}/{token}")
async def submit(adapter: str, scenario: str, token: str, request: Request):
    valid(token, scenario)
    fields = await request.form(max_part_size=5 * 1024 * 1024)
    if (
        scenario
        in {"auth", "captcha", "identity", "mfa", "expired", "network", "validation"}
        or not fields.get("resume")
        or (not fields.get("name") or not fields.get("email"))
        or (
            scenario == "choices"
            and fields.get("arrangement") not in ("remote", "hybrid")
        )
        or (
            scenario in {"conditional", "sensitive", "unknown"}
            and not fields.get("custom")
        )
    ):
        raise HTTPException(422, "Required fields are incomplete.")
    with receipt_db() as c:
        c.execute(
            "INSERT OR IGNORE INTO receipts VALUES (?,?)",
            (token, "SIM-" + secrets.token_hex(8).upper()),
        )
        receipt = c.execute(
            "SELECT receipt FROM receipts WHERE token=?", (token,)
        ).fetchone()[0]
    if scenario == "uncertain":
        return page("<h1>Connection interrupted</h1>")
    return page(
        f'<h1>Application received</h1><p data-receipt="{receipt}">{receipt}</p>'
    )


@portal.get("/receipt/{token}")
def lookup(token: str):
    if not re.fullmatch("[a-f0-9]{48}", token):
        raise HTTPException(404)
    with receipt_db() as c:
        row = c.execute(
            "SELECT receipt FROM receipts WHERE token=?", (token,)
        ).fetchone()
    return {"receipt": row[0] if row else None}


@portal.get("/receipt/{token}/confirmation")
def receipt_page(token: str):
    receipt = lookup(token)["receipt"]
    if not receipt:
        raise HTTPException(404)
    return page(
        f'<h1>Application received</h1><p id="reference">{html.escape(receipt)}</p>'
    )


@portal.get("/health")
def health():
    return {"status": "ok"}
