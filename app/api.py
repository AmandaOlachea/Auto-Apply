import os
import base64
import csv
import io
import re
import time
from pathlib import Path
from fastapi import Body, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from . import auth, db, discovery, providers
from .domain import (
    DEFAULT_PREFS,
    FACT_TYPES,
    LIMIT,
    PROFILE_FIELDS,
    docx_bytes,
    pack,
    unpack,
)
from .service import analytics, get_state, save_upload
from .workflow import (
    approve,
    allfacts,
    create_application,
    lock_user,
    owned,
    rank,
    request_attempt,
    transition,
)

api = FastAPI(title="AutoApply", docs_url=None, redoc_url=None, openapi_url=None)
from .mail_routes import router as mail_router
from .limits import BodyLimit

api.include_router(mail_router)
api.add_middleware(BodyLimit)
BASE = "/api/v1"


@api.middleware("http")
async def headers(request, call_next):
    size = request.headers.get("content-length", "0")
    if not size.isdigit() or int(size) > LIMIT + 100_000:
        return JSONResponse({"detail": "Request is too large."}, 413)
    if (
        request.method not in ("GET", "HEAD")
        and request.headers.get("sec-fetch-site") == "cross-site"
    ):
        return JSONResponse({"detail": "Cross-site request denied."}, 403)
    res = await call_next(request)
    res.headers["Cache-Control"] = "no-store"
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Referrer-Policy"] = "no-referrer"
    return res


@api.exception_handler(ValueError)
async def invalid(_, exc):
    return JSONResponse({"detail": str(exc)[:250]}, 422)


@api.exception_handler(IntegrityError)
async def conflict(_, exc):
    return JSONResponse({"detail": "Conflicting record. Refresh and retry."}, 409)


@api.get(BASE + "/health")
def health():
    with db.engine.connect() as c:
        c.execute(select(db.users.c.id).limit(1))
    from .health import service_status

    return {
        "database": "ready",
        "worker": service_status("worker", 240),
        "scheduler": service_status("scheduler", 180),
        "submission": "verified employer routes available"
        if os.getenv("AUTOAPPLY_ENABLE_LIVE") == "1"
        else "local simulator only",
        "storage": db.engine.dialect.name,
    }


@api.post(BASE + "/auth/{action}")
def login(
    action: str, request: Request, response: Response, b: dict = Body(default={})
):
    if action == "logout":
        s = auth.identity(request)
        with db.transaction() as c:
            c.execute(db.sessions.delete().where(db.sessions.c.digest == s["digest"]))
        response.delete_cookie("autoapply_session", path="/")
        return {"ok": True}
    if action not in ("register", "login", "demo"):
        raise HTTPException(404)
    if (
        request.headers.get("content-type", "").split(";")[0].strip()
        != "application/json"
    ):
        raise HTTPException(415, "Send a JSON request.")
    return auth.auth_request(request, response, action, b)


@api.get(BASE + "/state")
def state(request: Request):
    s = auth.identity(request)
    with db.engine.connect() as c:
        return {**get_state(c, s["user_id"]), "csrf": s["csrf"]}


def bounded(v, limit=2000):
    return str(v or "").strip()[:limit]


def validate_prefs(v):
    p = {**DEFAULT_PREFS}
    for k in (
        "titles",
        "industries",
        "locations",
        "workplaces",
        "excluded_employers",
        "excluded_categories",
        "employment_types",
        "experience_levels",
    ):
        x = v.get(k, [])
        if not isinstance(x, list) or len(x) > 100:
            raise ValueError("Preferences require short lists.")
        p[k] = [bounded(i, 120) for i in x if bounded(i, 120)]
    for k, hi in (("salary_min", 10000000), ("threshold", 100), ("max_age_days", 3650)):
        p[k] = max(0, min(hi, int(v.get(k, p[k]))))
    p["relocate"] = v.get("relocate") is True
    w = v.get("weights", p["weights"])
    p["weights"] = {
        k: max(0, min(100, int(w.get(k, n)))) for k, n in p["weights"].items()
    }
    if not sum(p["weights"].values()):
        raise ValueError("At least one scoring weight must be positive.")
    return p


def ensure_job(c, uid, id):
    return owned(c, db.jobs, uid, id)


@api.post(BASE + "/resumes")
async def upload(
    request: Request, file: UploadFile = File(), resume_id: int | None = None
):
    uid = auth.identity(request)["user_id"]
    data = await file.read(LIMIT + 1)
    with db.transaction() as c:
        lock_user(c, uid)
        try:
            vid = save_upload(c, uid, Path(file.filename or "").name, data, resume_id)
        except ValueError:
            raise
        except Exception:
            raise ValueError("Unable to extract text from this document.")
        db.insert(c, db.audit, user_id=uid, action="resume.upload")
        return {"version": vid}


@api.get(BASE + "/versions/{vid}/{view}")
def version(vid: int, view: str, request: Request):
    uid = auth.identity(request)["user_id"]
    with db.engine.connect() as c:
        v = (
            c.execute(
                select(db.versions)
                .join(db.resumes)
                .where(db.resumes.c.user_id == uid, db.versions.c.id == vid)
            )
            .mappings()
            .first()
        )
        if not v:
            raise HTTPException(404)
        if view == "text":
            return {"text": db.unseal(v["text"]).decode()}
        return Response(
            db.unseal(v["document"]),
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="resume-{vid}{Path(v["filename"]).suffix.lower()}"'
            },
        )


@api.get(BASE + "/applications/{aid}/{view}")
def details(aid: int, view: str, request: Request):
    uid = auth.identity(request)["user_id"]
    with db.engine.connect() as c:
        a = owned(c, db.apps, uid, aid)
        s = unpack(db.unseal(a["snapshot"]))
        if view == "details":
            grant = db.first(
                c, db.employer_auth, db.employer_auth.c.application_id == aid
            )
            if grant and grant["expires"] > time.time():
                data = unpack(db.unseal(grant["payload"]))
                if "user_code" in data:
                    s["verification"] = {
                        k: data[k] for k in ("verification", "user_code", "expires")
                    }
            if a["live"] and a["status"] == "awaiting user input":
                from . import handoff, live

                email = db.first(c, db.users, db.users.c.id == uid)["email"]
                s["remote_desktop_available"] = bool(handoff.remote_viewer(email))
                s["desktop_handoff"] = handoff.allowed(email) and any(
                    live.fingerprint(rule) == s.get("selected_route")
                    and rule.get("interactive_origins")
                    for rule in live.routes(s["listing"])
                )
            if a["live"] and db.first(
                c,
                db.attempts,
                (db.attempts.c.application_id == aid)
                & db.attempts.c.phase.in_(
                    ("desktop_auto", "desktop_review", "running_desktop")
                ),
            ):
                from .handoff import remote_viewer

                user = db.first(c, db.users, db.users.c.id == uid)
                s["worker_desktop"] = remote_viewer(user["email"])
            return s
        if view not in ("resume", "cover"):
            raise HTTPException(404)
        content = docx_bytes(
            s["name"], s["resume"] if view == "resume" else s["cover"].splitlines()
        )
        return Response(
            content,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="{view}-{aid}.docx"'
            },
        )


@api.get(BASE + "/screenshots/{sid}")
def screenshot(sid: int, request: Request):
    uid = auth.identity(request)["user_id"]
    with db.engine.connect() as c:
        chain = db.browsers.join(
            db.attempts, db.browsers.c.attempt_id == db.attempts.c.id
        ).join(db.apps, db.attempts.c.application_id == db.apps.c.id)
        row = c.execute(
            select(db.browsers.c.image)
            .select_from(chain)
            .where(db.browsers.c.id == sid, db.apps.c.user_id == uid)
        ).first()
        if not row or not row[0]:
            raise HTTPException(404)
        return Response(db.unseal(row[0]), media_type="image/png")


@api.get(BASE + "/analytics")
def report(
    request: Request,
    start: str = "",
    end: str = "",
    origin: str = "all",
    fmt: str = "json",
):
    uid = auth.identity(request)["user_id"]
    with db.engine.connect() as c:
        result = analytics(get_state(c, uid), start, end, origin)
    if fmt != "csv":
        return result
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["metric", "group", "value"])
    for key, value in result.items():
        for group, count in value.items() if isinstance(value, dict) else [("", value)]:
            safe = (
                "'" + group
                if str(group).startswith(("=", "-", "+", "@", "\t", "\r"))
                else group
            )
            writer.writerow([key, safe, count])
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=autoapply-analytics.csv"},
    )


@api.get(BASE + "/export")
def export(request: Request, scope: str = "account"):
    uid = auth.identity(request)["user_id"]
    with db.engine.connect() as c:
        s = get_state(c, uid)
        if scope == "profile":
            data = {"profile": s["profile"], "facts": s["facts"]}
        else:
            data = s
            data["materials"] = [
                unpack(db.unseal(v["snapshot"]))
                for v in db.rows(c, db.apps, db.apps.c.user_id == uid)
            ]
            data["documents"] = [
                {
                    "id": v["id"],
                    "data": base64.b64encode(
                        db.unseal(
                            db.first(c, db.versions, db.versions.c.id == v["id"])[
                                "document"
                            ]
                        )
                    ).decode(),
                }
                for v in s["versions"]
            ]
    return Response(
        pack(data),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=autoapply-export.json"},
    )


@api.post(BASE + "/actions/{action}")
def command(action: str, request: Request, b: dict = Body(default={})):
    uid = auth.identity(request)["user_id"]
    with db.transaction() as c:
        lock_user(c, uid)
        try:
            result = execute(c, uid, action, b)
        except (KeyError, TypeError, OverflowError):
            raise ValueError("Required fields are missing or invalid.")
        if action != "delete-account":
            db.insert(c, db.audit, user_id=uid, action=action[:80])
        return result or {"ok": True}


def execute(c, uid, action, b):
    if action in ("profile", "import-profile"):
        p = b.get("profile", b)
        data = {k: bounded(p.get(k), 500) for k in PROFILE_FIELDS}
        verified = p.get("verified") is True and action == "profile"
        if verified and (
            not data["name"]
            or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", data["email"])
        ):
            raise ValueError("A name and valid email are required for verification.")
        c.execute(
            db.profiles.update()
            .where(db.profiles.c.user_id == uid)
            .values(details=db.seal(pack(data)), verified=verified)
        )
        if action == "import-profile":
            for f in b.get("facts", [])[:250]:
                execute(c, uid, "fact", {**f, "id": 0, "verified": False})
        rank(c, uid)
    elif action == "about-me":
        text = b.get("text")
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 24000:
            raise ValueError("Enter up to 24,000 characters of background.")
        paragraphs = list(
            dict.fromkeys(p.strip() for p in re.split(r"\n\s*\n", text) if p.strip())
        )
        if len(paragraphs) > 60 or any(len(p) > 2000 for p in paragraphs):
            raise ValueError("Use up to 60 paragraphs of 2,000 characters each.")
        existing = {f["text"] for f in allfacts(c, uid) if f["kind"] == "background"}
        for paragraph in paragraphs:
            if paragraph not in existing:
                db.insert(
                    c,
                    db.facts,
                    user_id=uid,
                    kind="background",
                    content=db.seal(paragraph.encode()),
                    attributes=db.seal(pack({})),
                    verified=False,
                    source="About me",
                )
        if b.get("approve_intro") is True:
            if len(text.strip()) > 2000:
                raise ValueError(
                    "Use at most 2,000 characters for a reusable introduction."
                )
            execute(
                c,
                uid,
                "answer",
                dict(
                    question="Tell us about yourself",
                    answer=text.strip(),
                    source="About me",
                    classification="User-approved reusable answer",
                    reusable=True,
                ),
            )
        return {"added": len(set(paragraphs) - existing)}
    elif action == "fact":
        kind = b.get("kind")
        value = bounded(b.get("text"))
        if kind not in FACT_TYPES or not value:
            raise ValueError("Enter a valid fact and category.")
        attr_fields = {
            "background": [],
            "employment": ["employer", "role", "start", "end"],
            "education": ["institution", "degree", "field", "graduation"],
            "certification": ["issuer", "credential", "issued", "expires"],
            "skill": ["skill", "level"],
            "project": ["project", "role", "url"],
            "publication": ["title", "publisher", "date", "url"],
            "portfolio": ["title", "url"],
        }
        attributes = b.get("attributes", {})
        if not isinstance(attributes, dict):
            raise ValueError("Fact attributes must be structured fields.")
        attributes = {
            k: bounded(attributes[k], 300)
            for k in attr_fields[kind]
            if attributes.get(k)
        }
        fields = dict(
            kind=kind,
            content=db.seal(value.encode()),
            attributes=db.seal(pack(attributes)),
            verified=b.get("verified") is True,
        )
        if b.get("id"):
            row = owned(c, db.facts, uid, b["id"])
            c.execute(
                db.facts.update().where(db.facts.c.id == row["id"]).values(**fields)
            )
        else:
            db.insert(c, db.facts, user_id=uid, source="Manual entry", **fields)
        rank(c, uid)
    elif action == "interpret" or action == "test-provider":
        return providers.invoke(
            c, uid, bounded(b.get("text"), 2500), action == "test-provider"
        )
    elif action in ("preferences", "save-search"):
        p = validate_prefs(b.get("criteria", b))
        if action == "save-search":
            db.insert(
                c,
                db.searches,
                user_id=uid,
                name=bounded(b.get("name"), 90) or "Saved search",
                criteria=p,
            )
        else:
            c.execute(
                db.prefs.update().where(db.prefs.c.user_id == uid).values(criteria=p)
            )
            rank(c, uid)
    elif action == "queue-links":
        from .posting_links import enqueue

        added = enqueue(c, uid, b.get("links"))
        return {
            "message": f"{added} new links queued. Track them in Discover Jobs.",
            "added": added,
        }
    elif action == "retry-link":
        row = owned(c, db.posting_links, uid, int(b["id"]))
        if row["status"] != "needs details":
            raise ValueError("Only unresolved links can be retried.")
        c.execute(
            db.posting_links.update()
            .where(db.posting_links.c.id == row["id"])
            .values(status="queued", lease=0)
        )
    elif action == "import":
        kind = b.get("kind", "manual")
        if kind == "csv":
            items = list(csv.DictReader(io.StringIO(bounded(b.get("csv"), 750000))))
            if len(items) > 1500 or not items:
                raise ValueError("Import between 1 and 1,500 rows.")
        elif kind == "fixtures":
            items = discovery.demo_records()
        elif kind == "url":
            items = discovery.direct(bounded(b.get("url"), 1000))
        elif kind == "manual":
            if b.get("link_id"):
                link = owned(c, db.posting_links, uid, int(b["link_id"]))
                if link["status"] != "needs details":
                    raise ValueError("Refresh the link before editing its details.")
                b = {**b, "url": link["url"]}
                c.execute(
                    db.posting_links.update()
                    .where(db.posting_links.c.id == link["id"])
                    .values(status="imported")
                )
            items = [b]
        else:
            raise ValueError("Unsupported import type.")
        msg = discovery.ingest(c, uid, items, kind, kind == "fixtures")
        rank(c, uid)
        return {"message": msg}
    elif action in ("source", "refresh-source"):
        if action == "source":
            kind = bounded(b.get("kind"))
            slug = bounded(b.get("board"), 500)
            if kind not in ("greenhouse", "lever", "ashby", "direct"):
                raise ValueError("Unknown source.")
            minutes = max(15, min(10080, int(b.get("interval_minutes", 1440))))
            db.insert(
                c,
                db.sources,
                user_id=uid,
                kind=kind,
                board=slug,
                interval_minutes=minutes,
                next_run=time.time(),
                enabled=True,
            )
        else:
            item = owned(c, db.sources, uid, b["id"])
            records = discovery.board(item["kind"], item["board"])
            discovery.ingest(
                c, uid, records, item["kind"] + ":" + item["board"], refresh=True
            )
            rank(c, uid)
    elif action == "analyze-job":
        job = owned(c, db.jobs, uid, int(b["id"]))
        output = providers.invoke(
            c, uid, job["description"][:5000], task="requirements"
        )
        details = dict(job["details"])
        if output["provider"] not in ("fallback", "mock"):
            extracted = output["criteria"]
            details["skills"] = list(
                dict.fromkeys(details["skills"] + extracted.get("required_skills", []))
            )
            details["preferred"] = (
                ", ".join(extracted.get("preferred_skills", [])) or details["preferred"]
            )
        details["analysis_provider"] = output["provider"]
        c.execute(
            db.jobs.update().where(db.jobs.c.id == job["id"]).values(details=details)
        )
        rank(c, uid)
        return {
            "message": "Requirements analyzed with "
            + output["provider"]
            + " processing."
        }
    elif action == "answer":
        q = bounded(b.get("question"), 300)
        a = bounded(b.get("answer"))
        cls = b.get("classification", "Requires human review")
        if (
            not q
            or not a
            or cls
            not in (
                "Verified factual answer",
                "User-approved reusable answer",
                "AI-generated draft",
                "Requires human review",
            )
        ):
            raise ValueError("Enter a question, answer, and valid classification.")
        approved = cls in ("Verified factual answer", "User-approved reusable answer")
        old = db.first(
            c, db.answers, (db.answers.c.user_id == uid) & (db.answers.c.question == q)
        )
        values = dict(
            answer=db.seal(a.encode()),
            classification=cls,
            source=bounded(b.get("source") or "User", 100),
            reusable=approved and b.get("reusable") is True,
            updated=db.now(),
        )
        if old:
            c.execute(
                db.answers.update().where(db.answers.c.id == old["id"]).values(**values)
            )
        else:
            db.insert(c, db.answers, user_id=uid, question=q, **values)
    elif action == "queue":
        return {"id": create_application(c, uid, int(b["job_id"]), b.get("version_id"))}
    elif action == "application":
        return application_action(c, uid, b)
    elif action == "settings":
        mode = b.get("mode", "assisted")
        if mode not in ("manual", "assisted", "automatic") or (
            mode == "automatic" and b.get("automatic_opt_in") is not True
        ):
            raise ValueError("Automatic mode requires explicit opt-in.")
        channel = b.get("notification_channel", "off")
        if channel not in ("off", "email", "google_chat"):
            raise ValueError("Select email or Google Chat.")
        live = b.get("live") is True
        if live and (
            os.getenv("AUTOAPPLY_ENABLE_LIVE") != "1"
            or db.first(c, db.users, db.users.c.id == uid)["demo"]
        ):
            raise ValueError(
                "Live submission requires operator setup and a personal account."
            )
        if channel != "off" and db.first(c, db.users, db.users.c.id == uid)["demo"]:
            raise ValueError("External notifications require a personal account.")
        previous = db.first(c, db.settings, db.settings.c.user_id == uid)["options"]
        since = previous.get("notify_after", 0)
        if channel != previous.get("notification_channel", "off"):
            since = (
                c.scalar(
                    select(func.max(db.notes.c.id)).where(db.notes.c.user_id == uid)
                )
                or 0
            )
        options = dict(
            mode=mode,
            live=live,
            auto_queue=b.get("auto_queue") is True and mode != "manual",
            notification_channel=channel,
            notify_after=since,
            daily_limit=max(1, min(100, int(b.get("daily_limit", 5)))),
            automatic_opt_in=mode == "automatic",
            retention_days=max(1, min(365, int(b.get("retention_days", 30)))),
        )
        c.execute(
            db.settings.update()
            .where(db.settings.c.user_id == uid)
            .values(options=options)
        )
    elif action == "provider":
        cfg = providers.config(b)
        old = db.first(c, db.providers, db.providers.c.user_id == uid)["config"]
        values = {"config": cfg}
        if (old["kind"], old["base_url"]) != (cfg["kind"], cfg["base_url"]) or b.get(
            "clear_key"
        ) is True:
            values["credential"] = None
        if "key" in b and b["key"]:
            values["credential"] = db.seal(bounded(b["key"], 1000).encode())
        c.execute(
            db.providers.update().where(db.providers.c.user_id == uid).values(**values)
        )
    elif action == "read":
        c.execute(db.notes.update().where(db.notes.c.user_id == uid).values(read=True))
    elif action in ("interview", "mock-email"):
        a = owned(c, db.apps, uid, b["id"])
        if a["status"] not in (
            "submitted",
            "interview requested",
            "recruiter response",
            "offer received",
            "rejected",
        ):
            raise ValueError("Choose a confirmed application.")
        text = bounded(b.get("memo"))
        kind = (
            (
                "interview requested"
                if "interview" in text.lower()
                else "rejected"
                if "regret" in text.lower()
                else "offer received"
                if "offer" in text.lower()
                else "submitted"
                if "confirm" in text.lower()
                else "recruiter response"
            )
            if action == "mock-email"
            else "interview requested"
        )
        db.insert(
            c,
            db.interviews,
            user_id=uid,
            application_id=a["id"],
            kind=kind,
            scheduled=bounded(b.get("scheduled"), 60),
            memo=db.seal(text.encode()),
        )
        transition(
            c,
            a["id"],
            kind,
            "Mock correspondence classified."
            if action == "mock-email"
            else "Interview recorded.",
        )
        db.insert(c, db.notes, user_id=uid, message=kind.capitalize())
    elif action == "remind":
        from datetime import datetime, timezone

        a = owned(c, db.apps, uid, int(b["id"]))
        due = datetime.fromisoformat(str(b["due"]))
        if due.tzinfo is None:
            raise ValueError("Include a timezone for reminders.")
        db.insert(
            c,
            db.reminders,
            user_id=uid,
            application_id=a["id"],
            due=due.astimezone(timezone.utc).isoformat(timespec="seconds"),
        )
    elif action == "fetch-mail":
        from .mail import fetch_for_application
        import httpx

        try:
            return fetch_for_application(c, uid, int(b["id"]))
        except httpx.HTTPError:
            raise ValueError("The read-only mailbox request failed.")
    elif action == "apply-message":
        from .mail import apply_message

        apply_message(c, uid, int(b["id"]))
    elif action == "disconnect-mail":
        c.execute(db.mailboxes.delete().where(db.mailboxes.c.user_id == uid))
    elif action == "delete-account":
        if b.get("confirmation") != "DELETE":
            raise ValueError("Type DELETE to remove this account.")
        c.execute(db.users.delete().where(db.users.c.id == uid))
    else:
        raise HTTPException(404)


def application_action(c, uid, b):
    a = owned(c, db.apps, uid, int(b["id"]))
    aid = a["id"]
    op = b.get("op")
    status = a["status"]
    openreviews = (db.reviews.c.application_id == aid) & (
        db.reviews.c.resolved == False
    )
    if op in ("cancel", "regenerate", "pause", "retry"):
        c.execute(
            db.employer_auth.delete().where(db.employer_auth.c.application_id == aid)
        )
    if op == "employer-browser":
        from . import handoff, live
        from .workflow import enforce_policy

        snap = unpack(db.unseal(a["snapshot"]))
        if (
            not a["live"]
            or not handoff.allowed(db.first(c, db.users, db.users.c.id == uid)["email"])
            or status != "awaiting user input"
            or b.get("revision") != a["revision"]
            or not db.first(
                c, db.reviews, openreviews & (db.reviews.c.kind == "sign-in")
            )
        ):
            raise ValueError("No desktop employer sign-in is pending.")
        if not any(
            live.fingerprint(r) == snap.get("selected_route")
            and r.get("interactive_origins")
            for r in live.routes(snap["listing"])
        ):
            raise ValueError("Desktop sign-in is unavailable for this route.")
        opts = db.first(c, db.settings, db.settings.c.user_id == uid)["options"]
        automatic = opts["mode"] == "automatic"
        enforce_policy(c, a, automatic)
        c.execute(db.reviews.update().where(openreviews).values(resolved=True))
        c.execute(
            db.apps.update()
            .where(db.apps.c.id == aid)
            .values(approved_revision=a["revision"])
        )
        transition(c, aid, "ready to submit", "Desktop employer sign-in requested.")
        request_attempt(c, aid, "desktop_auto" if automatic else "desktop_review")
    elif op == "approve":
        if b.get("revision") != a["revision"]:
            raise ValueError("Refresh the application before approving.")
        approve(c, a)
    elif op in ("respond", "draft"):
        r = db.first(c, db.reviews, openreviews & (db.reviews.c.kind == "question"))
        if not r or status != "awaiting user input":
            raise ValueError("No unanswered question.")
        if op == "draft" and (
            b.get("review_id") != r["id"] or b.get("revision") != a["revision"]
        ):
            raise ValueError("This review changed. Reopen the current question.")
        if ("review_id" in b and b["review_id"] != r["id"]) or (
            "revision" in b and b["revision"] != a["revision"]
        ):
            raise ValueError("This review changed. Reopen the current question.")
        snap = unpack(db.unseal(a["snapshot"]))
        if op == "draft":
            from .answer_drafts import draft

            return draft(c, uid, r["prompt"], snap["facts"], allfacts(c, uid))
        value = bounded(b.get("answer"))
        if not value:
            raise ValueError("Enter a response for this application.")
        snap["answers"][r["prompt"]] = value
        c.execute(
            db.apps.update()
            .where(db.apps.c.id == aid)
            .values(
                revision=a["revision"] + 1,
                approved_revision=0,
                snapshot=db.seal(pack(snap)),
            )
        )
        if b.get("remember") is True:
            execute(
                c,
                uid,
                "answer",
                {
                    "question": r["prompt"],
                    "answer": value,
                    "classification": "User-approved reusable answer",
                    "reusable": True,
                },
            )
            tpl = db.first(
                c,
                db.answers,
                (db.answers.c.user_id == uid) & (db.answers.c.question == r["prompt"]),
            )
            db.insert(c, db.usage, application_id=aid, template_id=tpl["id"])
        c.execute(db.reviews.update().where(openreviews).values(resolved=True))
        transition(c, aid, "queued", "User supplied an application-specific answer.")
        request_attempt(c, aid, "prepare")
    elif op == "regenerate":
        if status not in (
            "awaiting approval",
            "awaiting user input",
            "paused",
            "failed",
            "ready to submit",
        ):
            raise ValueError("Materials cannot be regenerated in this state.")
        from .workflow import materials

        job = owned(c, db.jobs, uid, a["job_id"])
        snap = materials(
            c,
            uid,
            job,
            b.get("version_id") or unpack(db.unseal(a["snapshot"]))["version"],
        )
        c.execute(
            db.attempts.update()
            .where(db.attempts.c.application_id == aid, db.attempts.c.phase != "done")
            .values(phase="cancelled")
        )
        c.execute(db.reviews.update().where(openreviews).values(resolved=True))
        c.execute(
            db.apps.update()
            .where(db.apps.c.id == aid)
            .values(
                snapshot=db.seal(pack(snap)),
                live=not snap["simulation"],
                revision=a["revision"] + 1,
                approved_revision=0,
            )
        )
        opts = db.first(c, db.settings, db.settings.c.user_id == uid)["options"]
        transition(
            c,
            aid,
            "ready to submit" if opts["mode"] == "manual" else "queued",
            "Materials rebuilt from current verified facts.",
        )
        if opts["mode"] != "manual":
            request_attempt(c, aid, "prepare")
    elif op == "reconcile":
        if status != "submission uncertain":
            raise ValueError("Only uncertain submissions can be reconciled.")
        if a["live"]:
            raise ValueError(
                "Check the employer’s application history for the existing receipt. This application is locked against resubmission."
            )
        from .worker import confirmed

        attempt = db.rows(c, db.attempts, db.attempts.c.application_id == aid)[-1]
        try:
            receipt = confirmed(attempt["token"])
        except Exception:
            receipt = ""
        if not receipt:
            raise ValueError("No confirmed receipt yet. Application remains uncertain.")
        c.execute(db.apps.update().where(db.apps.c.id == aid).values(receipt=receipt))
        c.execute(db.reviews.update().where(openreviews).values(resolved=True))
        from .confirmation import source

        db.insert(
            c,
            db.browsers,
            attempt_id=attempt["id"],
            stage="submitted",
            capture_source=source(),
        )
        transition(c, aid, "submitted", "Reconciled simulator receipt: " + receipt)
    elif op == "prioritize":
        c.execute(
            db.apps.update()
            .where(db.apps.c.id == aid)
            .values(priority=a["priority"] + 1)
        )
    elif op in ("pause", "cancel", "retry", "resume", "withdraw"):
        allowed = {
            "pause": (
                "queued",
                "preparing",
                "awaiting approval",
                "awaiting user input",
            ),
            "cancel": (
                "queued",
                "preparing",
                "awaiting approval",
                "awaiting user input",
                "paused",
                "ready to submit",
                "failed",
            ),
            "retry": ("failed", "awaiting user input"),
            "resume": ("paused",),
            "withdraw": ("submitted", "interview requested", "offer received"),
        }
        if status not in allowed[op]:
            raise ValueError("Action unavailable in this state.")
        if op == "retry" and db.first(
            c, db.reviews, openreviews & (db.reviews.c.kind == "question")
        ):
            raise ValueError("Answer the question before retrying.")
        c.execute(
            db.attempts.update()
            .where(db.attempts.c.application_id == aid, db.attempts.c.phase != "done")
            .values(phase="cancelled")
        )
        c.execute(db.reviews.update().where(openreviews).values(resolved=True))
        c.execute(
            db.apps.update().where(db.apps.c.id == aid).values(approved_revision=0)
        )
        new = {"pause": "paused", "cancel": "skipped", "withdraw": "withdrawn"}.get(
            op, "queued"
        )
        transition(c, aid, new, op.capitalize() + " recorded.")
        if new == "queued":
            request_attempt(c, aid, "prepare")
    else:
        raise ValueError("Unknown application action.")
