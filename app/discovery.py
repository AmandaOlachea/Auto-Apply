"""Public listing readers. The transport pins a validated public address for every request."""

import hashlib
import html
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
from html.parser import HTMLParser
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
from . import db
from .domain import normalize


class PublicTLS(http.client.HTTPSConnection):
    def connect(self):
        addresses = socket.getaddrinfo(self.host, 443, type=socket.SOCK_STREAM)
        if not addresses or any(
            not ipaddress.ip_address(a[4][0]).is_global for a in addresses
        ):
            raise ValueError("Private network destinations are restricted.")
        sock = socket.create_connection((addresses[0][4][0], 443), timeout=self.timeout)
        self.sock = ssl.create_default_context().wrap_socket(
            sock, server_hostname=self.host
        )


def fetch(url):
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.password
        or u.port not in (None, 443)
    ):
        raise ValueError("Use a public HTTPS source on port 443.")
    conn = PublicTLS(u.hostname, timeout=8)
    try:
        conn.request(
            "GET",
            (u.path or "/") + ("?" + u.query if u.query else ""),
            headers={
                "User-Agent": "AutoApply/0.1 (public job discovery)",
                "Accept": "application/json,text/html,text/plain",
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Source returned HTTP {response.status}.")
        data = response.read(4_000_001)
        if len(data) > 4_000_000:
            raise ValueError("Source exceeded the size limit.")
        return data.decode("utf-8", "replace")
    finally:
        conn.close()


class JobScripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.capture = False
        self.payload = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.capture = dict(attrs).get("type") == "application/ld+json"

    def handle_endtag(self, tag):
        if tag == "script":
            self.capture = False

    def handle_data(self, data):
        if self.capture:
            self.payload.append(data)


def plain(value):
    return html.unescape(re.sub("<[^>]*>", " ", str(value or ""))).strip()


def direct(url):
    host = urlsplit(url).hostname
    if not host or host not in os.getenv("PERMITTED_EMPLOYERS", "").lower().split(","):
        raise ValueError("The operator must permit this employer domain first.")
    robots = RobotFileParser()
    robots.parse(fetch(f"https://{host}/robots.txt").splitlines())
    if not robots.can_fetch("AutoApply", url):
        raise ValueError("This employer disallows discovery.")
    parser = JobScripts()
    parser.feed(fetch(url))
    for block in parser.payload:
        data = json.loads(block)
        nodes = data if isinstance(data, list) else data.get("@graph", [data])
        for item in nodes:
            if item.get("@type") == "JobPosting":
                return [
                    dict(
                        title=item["title"],
                        employer=item["hiringOrganization"]["name"],
                        url=url,
                        description=plain(item.get("description")),
                        posted=item.get("datePosted"),
                        employment_type=item.get("employmentType"),
                    )
                ]
    raise ValueError("No supported JobPosting data. Use manual entry or CSV.")


def board(kind, slug, posting_id=None):
    if posting_id is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,150}", posting_id):
        raise ValueError("Invalid posting identifier.")
    if kind == "direct":
        return direct(slug)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", slug):
        raise ValueError("Enter a board identifier.")
    if kind == "greenhouse":
        data = json.loads(
            fetch(
                f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
                + ("/" + posting_id if posting_id else "?content=true")
            )
        )
        return [
            dict(
                title=j["title"],
                employer=slug,
                external_id=j["id"],
                location=j.get("location", {}).get("name"),
                description=plain(html.unescape(j.get("content", ""))),
                url=j["absolute_url"],
            )
            for j in ([data] if posting_id else data["jobs"])
        ]
    if kind == "lever":
        result = []
        for offset in range(0, 2500, 100):
            chunk = json.loads(
                fetch(
                    f"https://api.lever.co/v0/postings/{slug}"
                    + (
                        f"/{posting_id}?mode=json"
                        if posting_id
                        else f"?mode=json&skip={offset}&limit=100"
                    )
                )
            )
            for j in [chunk] if posting_id else chunk:
                c = j.get("categories", {})
                result.append(
                    dict(
                        title=j["text"],
                        employer=slug,
                        external_id=j["id"],
                        location=c.get("location"),
                        category=c.get("team"),
                        employment_type=c.get("commitment"),
                        workplace=j.get("workplaceType"),
                        description=j.get("descriptionPlain"),
                        url=j["hostedUrl"],
                    )
                )
            if posting_id or len(chunk) < 100:
                return result
        raise ValueError("Board exceeds the supported page limit.")
    if kind == "ashby":
        data = json.loads(
            fetch(
                f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"
            )
        )
        return [
            dict(
                title=j["title"],
                employer=slug,
                url=j["jobUrl"],
                external_id=urlsplit(j["jobUrl"]).path.rstrip("/").rsplit("/", 1)[-1],
                category=j.get("department"),
                location=j.get("location"),
                workplace=j.get("workplaceType"),
                description=j.get("descriptionPlain"),
                posted=j.get("publishedAt"),
                employment_type=j.get("employmentType"),
            )
            for j in data["jobs"]
            if j.get("isListed", True)
        ]
    raise ValueError("Unknown source.")


def ingest(c, uid, records, source, demo=False, refresh=False):
    seen = set()
    affected = set()
    added = 0
    for raw in records:
        item = normalize(raw, source)
        source_key = (
            hashlib.sha256(item["external_id"].encode()).hexdigest()
            if item["external_id"]
            else item["identity"]
        )
        seen.add(source_key)
        ow = (
            (db.origins.c.user_id == uid)
            & (db.origins.c.source == source)
            & (db.origins.c.source_key == source_key)
        )
        origin = db.first(c, db.origins, ow)
        existing = (
            db.first(c, db.jobs, db.jobs.c.id == origin["job_id"])
            if origin
            else db.first(
                c,
                db.jobs,
                (db.jobs.c.user_id == uid) & (db.jobs.c.identity == item["identity"]),
            )
        )
        if existing:
            jid = existing["id"]
            c.execute(
                db.jobs.update()
                .where(db.jobs.c.id == jid)
                .values(
                    **{
                        **item,
                        "identity": existing["identity"],
                        **(
                            {
                                k: existing[k]
                                for k in ("source", "external_id", "employer", "url")
                            }
                            if existing["source"] != source
                            else {}
                        ),
                    }
                )
            )
        else:
            jid = db.insert(c, db.jobs, user_id=uid, demo=demo, **item)
            added += 1
        values = dict(url=item["url"], expired=item["expired"], last_seen=db.now())
        if origin:
            c.execute(db.origins.update().where(ow).values(**values))
        else:
            db.insert(
                c,
                db.origins,
                user_id=uid,
                job_id=jid,
                source=source,
                source_key=source_key,
                **values,
            )
        affected.add(jid)
    if refresh:
        missing = (
            (db.origins.c.user_id == uid)
            & (db.origins.c.source == source)
            & ~db.origins.c.source_key.in_(seen)
        )
        affected.update(r["job_id"] for r in db.rows(c, db.origins, missing))
        c.execute(db.origins.update().where(missing).values(expired=True))
    for jid in affected:
        active = db.first(
            c,
            db.origins,
            (db.origins.c.job_id == jid) & (db.origins.c.expired == False),
        )
        c.execute(
            db.jobs.update().where(db.jobs.c.id == jid).values(expired=active is None)
        )
    msg = f"{added} added · {len(seen) - added} refreshed"
    db.insert(c, db.runs, user_id=uid, source=source, result=msg)
    return msg


DEMO_JOBS = [
    (
        "Northline Systems",
        "Application Developer",
        "Remote",
        "Engineering",
        "Python, SQL, TypeScript",
        95000,
        125000,
        "conditional",
    ),
    (
        "Cedar & Finch",
        "Database Engineer",
        "Hybrid",
        "Data",
        "SQL, PostgreSQL, Python",
        100000,
        132000,
        "standard",
    ),
    (
        "Meridian Research",
        "HCI Research Engineer",
        "Remote",
        "Research",
        "Python, Research, Prototyping",
        88000,
        113000,
        "multi",
    ),
    (
        "Fieldwork Studio",
        "Technical Analyst",
        "Hybrid",
        "Analytics",
        "SQL, Research, Tableau",
        85000,
        105000,
        "standard",
    ),
    (
        "Harborlight Labs",
        "Platform Engineer",
        "Remote",
        "Engineering",
        "Python, Kubernetes, Go",
        110000,
        145000,
        "sensitive",
    ),
    (
        "Mosswell Design",
        "UX Researcher",
        "Onsite",
        "Research",
        "Research, Figma",
        78000,
        98000,
        "standard",
    ),
]


def demo_records():
    return [
        dict(
            employer=o,
            title=t,
            workplace=w,
            location="Remote, US" if w == "Remote" else "Portland, OR",
            category=k,
            skills=s,
            salary_min=lo,
            salary_max=hi,
            scenario=sc,
            experience="mid",
            description=f"Join the {k.lower()} team at {o}. Build reliable tools with colleagues across product and design. The role calls for {s}.",
            url=f"https://careers.example.invalid/roles/{i}",
            external_id=str(i),
            employment_type="Full-time",
        )
        for i, (o, t, w, k, s, lo, hi, sc) in enumerate(DEMO_JOBS, 1)
    ]
