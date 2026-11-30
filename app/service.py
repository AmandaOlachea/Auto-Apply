import hashlib
import os
from collections import Counter
from sqlalchemy import select
from . import db, live
from .providers import config as provider_config
from .discovery import demo_records, ingest
from .domain import DEFAULT_OPTIONS, DEFAULT_PREFS, docx_bytes, pack
from .workflow import allfacts, criteria, profile, rank


def save_upload(c, uid, filename, data, rid=None):
    from .extract import isolated_parse

    text, items = isolated_parse(filename, data)
    if rid:
        if not db.first(
            c, db.resumes, (db.resumes.c.id == rid) & (db.resumes.c.user_id == uid)
        ):
            raise ValueError("Résumé unavailable.")
    else:
        rid = db.insert(c, db.resumes, user_id=uid, name=filename[:180])
    old = db.rows(c, db.versions, db.versions.c.resume_id == rid)
    digest = hashlib.sha256(data).hexdigest()
    for v in old:
        if v["digest"] == digest:
            return v["id"]
    vid = db.insert(
        c,
        db.versions,
        resume_id=rid,
        seq=len(old) + 1,
        filename=filename[:180],
        document=db.seal(data),
        text=db.seal(text.encode()),
        digest=digest,
    )
    for item in items:
        db.insert(
            c,
            db.facts,
            user_id=uid,
            kind=item["kind"],
            content=db.seal(item["text"].encode()),
            source=f"Résumé version {vid}",
            verified=False,
        )
    return vid


def initialize(c, uid, demo=False):
    details = (
        {
            "name": "Alex Morgan",
            "email": "alex@example.invalid",
            "location": "Portland, OR",
            "experience_level": "mid",
        }
        if demo
        else {}
    )
    db.insert(
        c, db.profiles, user_id=uid, details=db.seal(pack(details)), verified=demo
    )
    pref = {**DEFAULT_PREFS}
    if demo:
        pref.update(
            titles=["Application Developer", "Database Engineer", "Technical Analyst"],
            workplaces=["remote", "hybrid"],
            salary_min=85000,
        )
    db.insert(c, db.prefs, user_id=uid, criteria=pref)
    db.insert(c, db.settings, user_id=uid, options=DEFAULT_OPTIONS)
    model = os.getenv("AUTOAPPLY_LOCAL_MODEL") if not demo else None
    db.insert(
        c,
        db.providers,
        user_id=uid,
        config=provider_config(
            {"kind": "ollama", "model": model, "timeout": 30} if model else {}
        ),
    )
    if demo:
        source = docx_bytes(
            "Alex Morgan",
            [
                "Skills: Python, SQL, TypeScript, Research",
                "Employment: Application developer at fictional Juniper Workshop",
                "Education: BSc in Information Systems",
            ],
        )
        save_upload(c, uid, "Alex-Morgan.docx", source)
        c.execute(
            db.facts.update().where(db.facts.c.user_id == uid).values(verified=True)
        )
        ingest(c, uid, demo_records(), "demo", True)
        rank(c, uid)
        db.insert(
            c,
            db.notes,
            user_id=uid,
            message="Your fictional workspace is ready. Select a match to try the review workflow.",
        )


def get_state(c, uid):
    own = lambda t: db.rows(c, t, t.c.user_id == uid)
    user = db.first(c, db.users, db.users.c.id == uid)
    resumes = own(db.resumes)
    versions = (
        c.execute(
            select(
                db.versions.c.id,
                db.versions.c.resume_id,
                db.versions.c.seq,
                db.versions.c.filename,
                db.versions.c.created,
            )
            .join(db.resumes)
            .where(db.resumes.c.user_id == uid)
            .order_by(db.versions.c.id.desc())
        )
        .mappings()
        .all()
    )
    jobs = own(db.jobs)
    matches = {m["job_id"]: m["analysis"] for m in own(db.matches)}
    provenance = {}
    for origin in own(db.origins):
        provenance.setdefault(origin["job_id"], []).append(origin["source"])
    jobs = [
        {
            **j,
            "sources": provenance.get(j["id"], [j["source"]]),
            "match": matches.get(j["id"]),
        }
        for j in jobs
    ]
    applications = []
    arows = c.execute(
        select(
            db.apps.c.id,
            db.apps.c.job_id,
            db.apps.c.status,
            db.apps.c.priority,
            db.apps.c.receipt,
            db.apps.c.demo,
            db.apps.c.live,
            db.apps.c.created,
            db.apps.c.revision,
        )
        .where(db.apps.c.user_id == uid)
        .order_by(db.apps.c.priority.desc(), db.apps.c.id.desc())
    ).mappings()
    for a in arows:
        applications.append(dict(a))
    owned_apps = select(db.apps.c.id).where(db.apps.c.user_id == uid)
    sessions = (
        c.execute(
            select(
                db.browsers.c.id,
                db.browsers.c.stage,
                db.browsers.c.created,
                db.browsers.c.image.is_not(None).label("capture"),
                db.browsers.c.capture_source.is_not(None).label("capture_pending"),
                db.attempts.c.application_id,
            )
            .select_from(db.browsers.join(db.attempts))
            .where(db.attempts.c.application_id.in_(owned_apps))
            .order_by(db.browsers.c.id.desc())
        )
        .mappings()
        .all()
    )
    templates = [
        {
            **a,
            "answer": db.unseal(a["answer"]).decode(),
            "used": len(db.rows(c, db.usage, db.usage.c.template_id == a["id"])),
        }
        for a in own(db.answers)
    ]
    ps = own(db.providers)[0]
    mailbox = db.first(c, db.mailboxes, db.mailboxes.c.user_id == uid)
    emails = [
        {**m, "subject": db.unseal(m["subject"]).decode()} for m in own(db.messages)
    ]
    return dict(
        reminders=own(db.reminders),
        mailConnected=bool(mailbox and mailbox["refresh_token"]),
        mailConfigured=bool(__import__("os").getenv("GMAIL_CLIENT_ID")),
        emails=emails,
        user={"email": user["email"], "demo": user["demo"]},
        profile=profile(c, uid),
        facts=allfacts(c, uid),
        preferences=criteria(c, uid),
        saved=own(db.searches),
        sources=own(db.sources),
        postingLinks=own(db.posting_links),
        searchHistory=own(db.runs),
        jobs=jobs,
        applications=applications,
        resumes=resumes,
        versions=[dict(v) for v in versions],
        answers=templates,
        sessions=[dict(v) for v in sessions],
        events=db.rows(c, db.events, db.events.c.application_id.in_(owned_apps)),
        reviews=db.rows(c, db.reviews, db.reviews.c.application_id.in_(owned_apps)),
        notifications=own(db.notes),
        interviews=[
            {**i, "memo": db.unseal(i["memo"]).decode()} for i in own(db.interviews)
        ],
        options=own(db.settings)[0]["options"],
        liveAvailable=live.enabled(),
        provider={**ps["config"], "has_key": bool(ps["credential"])},
        aiUsage=own(db.tokens),
    )


def analytics(state, start="", end="", origin="all"):
    def in_range(x):
        return (not start or x["created"][:10] >= start) and (
            not end or x["created"][:10] <= end
        )

    def included(x):
        return origin == "all" or (origin == "demo") == bool(x["demo"])

    byid = {j["id"]: j for j in state["jobs"]}
    jobs = [j for j in byid.values() if in_range(j) and included(j)]
    allowed = {a["id"] for a in state["applications"] if included(a)}
    apps = [a for a in state["applications"] if in_range(a) and included(a)]
    events = [
        e for e in state["events"] if e["application_id"] in allowed and in_range(e)
    ]
    count = lambda *statuses: len(
        {e["application_id"] for e in events if e["status"] in statuses}
    )
    submitted = count("submitted")
    confirmed_ids = {e["application_id"] for e in events if e["status"] == "submitted"}
    employer_submitted = sum(
        a["id"] in confirmed_ids and bool(a.get("live")) for a in state["applications"]
    )
    failed = count("failed")
    prepared = count("awaiting approval", "ready to submit")
    total = submitted + failed
    return dict(
        discovered=len(jobs),
        qualified=sum(j["match"]["recommendation"] == "apply" for j in jobs),
        prepared=prepared,
        submitted=submitted,
        employer_submitted=employer_submitted,
        simulated_submitted=submitted - employer_submitted,
        review=sum(
            a["status"]
            in ("awaiting user input", "awaiting approval", "submission uncertain")
            for a in apps
        ),
        responses=count(
            "interview requested", "rejected", "offer received", "recruiter response"
        ),
        interviews=count("interview requested"),
        offers=count("offer received"),
        success_rate=round(100 * submitted / total) if total else None,
        failure_rate=round(100 * failed / total) if total else None,
        minutes_saved=prepared * 10,
        employer=dict(Counter(byid[a["job_id"]]["employer"] for a in apps)),
        category=dict(Counter(byid[a["job_id"]]["category"] for a in apps)),
        source=dict(Counter(byid[a["job_id"]]["source"] for a in apps)),
        over_time=dict(sorted(Counter(a["created"][:10] for a in apps).items())),
        missing=dict(Counter(skill for j in jobs for skill in j["match"]["missing"])),
        failures=dict(
            Counter(
                s["stage"]
                for s in state["sessions"]
                if s["application_id"] in allowed
                and in_range(s)
                and s["stage"] in ("failed", "validation", "interruption", "uncertain")
            )
        ),
    )
