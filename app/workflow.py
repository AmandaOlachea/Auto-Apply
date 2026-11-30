import secrets
from sqlalchemy import func, select
from . import db
from .domain import pack, unpack, match


def profile(c, uid):
    p = db.first(c, db.profiles, db.profiles.c.user_id == uid)
    return {**unpack(db.unseal(p["details"])), "verified": p["verified"]}


def allfacts(c, uid):
    return [
        dict(
            id=f["id"],
            kind=f["kind"],
            text=db.unseal(f["content"]).decode(),
            attributes=unpack(db.unseal(f["attributes"])) if f["attributes"] else {},
            verified=f["verified"],
            source=f["source"],
        )
        for f in db.rows(c, db.facts, db.facts.c.user_id == uid)
    ]


def criteria(c, uid):
    return db.first(c, db.prefs, db.prefs.c.user_id == uid)["criteria"]


def rank(c, uid, source=None):
    p = profile(c, uid)
    fs = allfacts(c, uid)
    pref = criteria(c, uid)
    scope = db.jobs.c.user_id == uid
    if source is not None:
        board_jobs = select(db.origins.c.job_id).where(db.origins.c.user_id == uid, db.origins.c.source == source)
        scope &= db.jobs.c.id.in_(board_jobs)
    for j in db.rows(c, db.jobs, scope):
        analysis = match(j, p if p["verified"] else {}, fs, pref)
        old = db.first(c, db.matches, db.matches.c.job_id == j["id"])
        values = dict(score=analysis["score"], analysis=analysis)
        if old:
            c.execute(
                db.matches.update().where(db.matches.c.id == old["id"]).values(**values)
            )
        else:
            db.insert(c, db.matches, user_id=uid, job_id=j["id"], **values)


def transition(c, aid, status, message):
    c.execute(db.apps.update().where(db.apps.c.id == aid).values(status=status))
    db.insert(c, db.events, application_id=aid, status=status, message=message)
    if status == "submitted":
        app = db.first(c, db.apps, db.apps.c.id == aid)
        db.insert(
            c,
            db.notes,
            user_id=app["user_id"],
            confirmed_application_id=aid,
            message="Application confirmation is available.",
        )


def review(c, app, kind, prompt, *, notify=True):
    status = "awaiting approval" if kind == "approval" else "awaiting user input"
    db.insert(c, db.reviews, application_id=app["id"], kind=kind, prompt=prompt)
    if notify:
        db.insert(c, db.notes, user_id=app["user_id"], message=prompt)
    transition(c, app["id"], status, prompt)


def request_attempt(c, aid, phase):
    db.insert(
        c, db.attempts, application_id=aid, phase=phase, token=secrets.token_hex(24)
    )


def lock_user(c, uid):
    c.execute(
        select(db.users.c.id).where(db.users.c.id == uid).with_for_update()
    ).first()


def owned(c, table, uid, item_id):
    row = db.first(c, table, (table.c.id == item_id) & (table.c.user_id == uid))
    if not row:
        raise ValueError("Record unavailable.")
    return row


def materials(c, uid, job, vid):
    if job["expired"]:
        raise ValueError("This posting has expired.")
    p = profile(c, uid)
    if not p["verified"] or not p.get("name") or not p.get("email"):
        raise ValueError(
            "Verify your name and contact email in Candidate Profile first."
        )
    q = db.versions.join(db.resumes)
    sel = (
        select(db.versions)
        .select_from(q)
        .where(db.resumes.c.user_id == uid)
        .order_by(db.versions.c.id.desc())
    )
    if vid:
        sel = sel.where(db.versions.c.id == vid)
    version = c.execute(sel).mappings().first()
    if not version:
        raise ValueError("Upload and select a résumé first.")
    fs = [
        f
        for f in allfacts(c, uid)
        if f["verified"]
        and (
            not f["source"].startswith("Résumé version ")
            or f["source"] == f"Résumé version {version['id']}"
        )
    ]
    if not fs:
        raise ValueError(
            "Verify at least one candidate fact before preparing materials."
        )
    fs.sort(
        key=lambda f: (f["text"].lower() not in job["description"].lower(), f["kind"])
    )
    lines = [f["text"] for f in fs]
    snap = {
        "name": p["name"],
        "email": p["email"],
        "job": job["title"],
        "employer": job["employer"],
        "version": version["id"],
        "facts": fs,
        "resume": lines,
        "cover": f"Dear {job['employer']} hiring team,\n\nI am applying for the {job['title']} position. My background includes the following verified experience.\n\n"
        + "\n".join(lines[:4])
        + f"\n\nThank you for your consideration.\n{p['name']}",
        "answers": {},
        "scenario": job["details"].get("scenario") or "conditional",
        "adapter": job["source"].split(":")[0],
        "simulation": True,
        "review_notes": db.first(c, db.matches, db.matches.c.job_id == job["id"])[
            "analysis"
        ].get("questions", []),
    }
    opts = db.first(c, db.settings, db.settings.c.user_id == uid)["options"]
    if opts.get("live") and not job["demo"]:
        from .live import routes

        if db.first(c, db.users, db.users.c.id == uid)["demo"]:
            raise ValueError("Use a personal account for employer submissions.")
        snap["listing"] = {
            k: job[k] for k in ("source", "url", "external_id", "employer")
        }
        if not routes(snap["listing"]):
            raise ValueError(
                "No verified employer or board route is configured for this job."
            )
        snap["simulation"] = False
    return snap


def create_application(c, uid, jid, vid):
    lock_user(c, uid)
    job = owned(c, db.jobs, uid, jid)
    existing = db.first(
        c, db.apps, (db.apps.c.user_id == uid) & (db.apps.c.job_id == jid)
    )
    if existing:
        return existing["id"]
    snap = materials(c, uid, job, vid)
    opts = db.first(c, db.settings, db.settings.c.user_id == uid)["options"]
    aid = db.insert(
        c,
        db.apps,
        user_id=uid,
        job_id=jid,
        status="queued",
        snapshot=db.seal(pack(snap)),
        demo=job["demo"],
        live=not snap["simulation"],
    )
    for status in (
        "discovered",
        "evaluated",
        "recommended"
        if db.first(c, db.matches, db.matches.c.job_id == jid)["analysis"][
            "recommendation"
        ]
        == "apply"
        else "evaluated",
        "queued",
    ):
        if status == "evaluated" and db.first(
            c,
            db.events,
            (db.events.c.application_id == aid) & (db.events.c.status == "evaluated"),
        ):
            continue
        db.insert(
            c, db.events, application_id=aid, status=status, message=status.capitalize()
        )
    if opts["mode"] == "manual":
        transition(c, aid, "ready to submit", "Materials prepared for manual use.")
    else:
        request_attempt(c, aid, "prepare")
    return aid


def enforce_policy(c, app, automatic):
    uid = app["user_id"]
    lock_user(c, uid)
    job = owned(c, db.jobs, uid, app["job_id"])
    p = profile(c, uid)
    facts = allfacts(c, uid)
    analysis = match(job, p if p["verified"] else {}, facts, criteria(c, uid))
    if job["expired"] or analysis["disqualifiers"]:
        raise ValueError("Job exclusions or eligibility require review.")
    snap = unpack(db.unseal(app["snapshot"]))
    if not p["verified"] or any(p.get(k) != snap[k] for k in ("name", "email")):
        raise ValueError("The prepared contact details require a fresh review.")
    verified = {f["id"]: f["text"] for f in facts if f["verified"]}
    if any(verified.get(f["id"]) != f["text"] for f in snap["facts"]):
        raise ValueError(
            "A prepared résumé fact has changed. Regenerate materials before approval."
        )
    for question, tid in snap.get("reused_templates", {}).items():
        template = db.first(
            c, db.answers, (db.answers.c.id == tid) & (db.answers.c.user_id == uid)
        )
        if (
            not template
            or not template["reusable"]
            or template["question"] != question
            or db.unseal(template["answer"]).decode() != snap["answers"][question]
        ):
            raise ValueError(
                "A reusable answer has changed. Regenerate the application before approving."
            )
    if (
        automatic
        and snap.get("simulation", True)
        and (
            snap["adapter"] == "workday"
            or snap["scenario"] not in ("standard", "choices", "conditional", "multi")
        )
    ):
        raise ValueError("This simulation requires human approval.")
    opts = db.first(c, db.settings, db.settings.c.user_id == uid)["options"]
    if automatic and (
        opts["mode"] != "automatic"
        or not opts["automatic_opt_in"]
        or analysis["recommendation"] != "apply"
        or analysis["score"] < criteria(c, uid)["threshold"]
    ):
        raise ValueError("Automatic submission policy requires human review.")
    if app["live"]:
        from .live import routes, fingerprint

        if snap.get("listing") != {
            k: job[k] for k in ("source", "url", "external_id", "employer")
        }:
            raise ValueError(
                "This listing changed after preparation. Review its destination."
            )
        if not opts.get("live") or snap.get("selected_route") not in [
            fingerprint(r) for r in routes(snap["listing"])
        ]:
            raise ValueError(
                "Live authorization or the reviewed destination has changed."
            )
    if opts["mode"] == "manual":
        raise ValueError("Manual mode is enabled.")
    day = db.now()[:10]
    count = c.scalar(
        select(func.count(func.distinct(db.events.c.application_id)))
        .select_from(db.events.join(db.apps))
        .where(
            db.apps.c.user_id == uid,
            db.events.c.status == "submitting",
            db.events.c.created >= day,
            db.apps.c.id != app["id"],
        )
    )
    reserved = c.scalar(
        select(func.count())
        .select_from(db.apps)
        .where(
            db.apps.c.user_id == uid,
            db.apps.c.status == "ready to submit",
            db.apps.c.approved_revision > 0,
            db.apps.c.id != app["id"],
        )
    )
    if count + reserved >= opts["daily_limit"]:
        raise ValueError("Daily application limit reached.")


def approve(c, app, automatic=False):
    enforce_policy(c, app, automatic)
    if app["status"] != "awaiting approval":
        raise ValueError("Application is not awaiting approval.")
    c.execute(
        db.reviews.update()
        .where(
            db.reviews.c.application_id == app["id"], db.reviews.c.kind == "approval"
        )
        .values(resolved=True)
    )
    c.execute(
        db.apps.update()
        .where(db.apps.c.id == app["id"])
        .values(approved_revision=app["revision"])
    )
    transition(
        c,
        app["id"],
        "ready to submit",
        "Approved for employer submission."
        if app["live"]
        else "Approved for simulated submission.",
    )
    if not db.first(
        c,
        db.attempts,
        (db.attempts.c.application_id == app["id"])
        & (db.attempts.c.phase == "running_desktop"),
    ):
        request_attempt(c, app["id"], "auto_submit" if automatic else "submit")
