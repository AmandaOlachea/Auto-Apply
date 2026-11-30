"""Durable, owner-scoped imports of individual public job postings."""

import re
import http.client
import ipaddress
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from sqlalchemy import select
from . import db, discovery
from .workflow import lock_user, rank


def canonical(value):
    if (
        not isinstance(value, str)
        or len(value) > 1800
        or any(c.isspace() or ord(c) < 32 for c in value)
    ):
        raise ValueError("Paste public posting links, one per line.")
    u = urlsplit(value)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.password
        or u.port not in (None, 443)
    ):
        raise ValueError("Use public HTTPS posting links.")
    if "\\" in value or u.hostname == "localhost" or u.hostname.endswith(".localhost"):
        raise ValueError("Use a public job site.")
    try:
        address = ipaddress.ip_address(u.hostname)
    except ValueError:
        address = None
    if address and not address.is_global:
        raise ValueError("Use a public job site.")
    params = parse_qsl(u.query, keep_blank_values=True)
    if any(
        re.search("token|password|secret|signature|credential|authorization", k, re.I)
        for k, _ in params
    ):
        raise ValueError(
            "Use a public listing URL without sign-in or invitation credentials."
        )
    params = [
        (k, v)
        for k, v in params
        if not k.lower().startswith("utm_")
        and k.lower()
        not in {"source", "gh_src", "lever-source", "ref", "fbclid", "gclid"}
    ]
    host = f"[{u.hostname}]" if ":" in u.hostname else u.hostname.lower()
    return urlunsplit(("https", host, u.path.rstrip("/") or "/", urlencode(params), ""))


def enqueue(c, uid, raw):
    if not isinstance(raw, str) or len(raw) > 45025:
        raise ValueError("Paste up to 25 public posting links.")
    lines = [v.strip() for v in raw.splitlines() if v.strip()]
    if not 1 <= len(lines) <= 25:
        raise ValueError("Paste between 1 and 25 posting links.")
    urls = set()
    for line in lines:
        url = canonical(line)
        if url in urls or db.first(
            c,
            db.posting_links,
            (db.posting_links.c.user_id == uid) & (db.posting_links.c.url == url),
        ):
            continue
        db.insert(c, db.posting_links, user_id=uid, url=url, status="queued", lease=0)
        urls.add(url)
    return len(urls)


def resolve(url):
    u = urlsplit(url)
    kinds = {
        "boards.greenhouse.io": "greenhouse",
        "job-boards.greenhouse.io": "greenhouse",
        "jobs.lever.co": "lever",
        "jobs.ashbyhq.com": "ashby",
    }
    kind = kinds.get(u.hostname)
    if not kind:
        return "url", discovery.direct(url)
    path = (
        r"/([\w-]{1,100})/jobs/(\d+)"
        if kind == "greenhouse"
        else r"/([\w-]{1,100})/([\w-]{1,150})(?:/apply|/application)?"
    )
    match = re.fullmatch(path, u.path, re.ASCII)
    if not match:
        raise ValueError("Expected a single public job posting.")
    slug, ident = match.groups()
    records = [
        r for r in discovery.board(kind, slug, ident) if str(r["external_id"]) == ident
    ]
    if len(records) != 1:
        raise ValueError("Listing unavailable.")
    return f"{kind}:{slug}", records


def process_next():
    available = (db.posting_links.c.status.in_(("queued", "reading"))) & (
        db.posting_links.c.lease <= time.time()
    )
    with db.transaction() as c:
        row = (
            c.execute(
                select(db.posting_links)
                .where(available)
                .order_by(db.posting_links.c.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            .mappings()
            .first()
        )
        if not row:
            return False
        lease = time.time() + 120
        c.execute(
            db.posting_links.update()
            .where(db.posting_links.c.id == row["id"])
            .values(status="reading", lease=lease)
        )
    try:
        source, records = resolve(row["url"])
        for item in records:
            discovery.normalize(item, source)
    except (ValueError, OSError, KeyError, TypeError, http.client.HTTPException):
        source, records = "", []
    with db.transaction() as c:
        lock_user(c, row["user_id"])
        current = (db.posting_links.c.id == row["id"]) & (
            db.posting_links.c.lease == lease
        )
        updated = c.execute(
            db.posting_links.update()
            .where(current)
            .values(status="imported" if records else "needs details", lease=0)
        )
        if updated.rowcount and records:
            discovery.ingest(c, row["user_id"], records, source)
            rank(c, row["user_id"])
    return True
