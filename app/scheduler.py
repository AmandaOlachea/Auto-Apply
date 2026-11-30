"""Periodic public discovery and private screenshot retention."""

import time
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, or_
from . import db, discovery
from .workflow import rank, lock_user


STARTER_BOARDS = (
    ("greenhouse", "recidiviz"),
    ("greenhouse", "donorschoose"),
    ("greenhouse", "codeforamerica"),
    ("greenhouse", "propublica"),
    ("greenhouse", "givewell"),
    ("greenhouse", "givedirectly"),
    ("ashby", "neon"),
    ("ashby", "mux"),
    ("greenhouse", "udemy"),
    ("ashby", "clerk"),
    ("greenhouse", "calendly"),
    ("greenhouse", "khanacademy"),
    ("greenhouse", "netlify"),
    ("greenhouse", "airtable"),
    ("ashby", "railway"),
    ("ashby", "zapier"),
    ("ashby", "posthog"),
    ("greenhouse", "cockroachlabs"),
    ("ashby", "resend"),
    ("greenhouse", "codepath"),
    ("greenhouse", "squarespace"),
    ("greenhouse", "betterment"),
    ("greenhouse", "flatironhealth"),
    ("ashby", "linear"),
    ("ashby", "webflow"),
    ("greenhouse", "launchdarkly"),
    ("greenhouse", "coursera"),
    ("greenhouse", "newrelic"),
    ("ashby", "render"),
    ("greenhouse", "datacamp"),
    ("ashby", "sentry"),
    ("greenhouse", "mixpanel"),
    ("lever", "includedhealth"),
    ("ashby", "docker"),
    ("greenhouse", "pagerduty"),
    ("greenhouse", "fastly"),
    ("greenhouse", "dropbox"),
    ("ashby", "modal"),
    ("greenhouse", "duolingo"),
    ("greenhouse", "recordedfuture"),
    ("ashby", "vanta"),
    ("ashby", "1password"),
    ("ashby", "supabase"),
    ("greenhouse", "vercel"),
    ("ashby", "cursor"),
    ("greenhouse", "justworks"),
    ("ashby", "langchain"),
    ("lever", "spotify"),
    ("greenhouse", "asana"),
    ("ashby", "elevenlabs"),
    ("greenhouse", "twilio"),
    ("greenhouse", "intercom"),
    ("greenhouse", "grafanalabs"),
    ("ashby", "plaid"),
    ("greenhouse", "robinhood"),
    ("ashby", "notion"),
    ("ashby", "ramp"),
    ("greenhouse", "fivetran"),
    ("greenhouse", "affirm"),
    ("greenhouse", "gitlab"),
    ("lever", "zoox"),
    ("greenhouse", "sentinellabs"),
    ("greenhouse", "toast"),
    ("lever", "palantir"),
)


def preload_boards():
    with db.transaction() as c:
        owners = c.scalars(select(db.users.c.id).where(db.users.c.demo == False).order_by(db.users.c.id)).all()
        for uid in owners:
            query = select(db.sources.c.kind, db.sources.c.board).where(db.sources.c.user_id == uid)
            if set(STARTER_BOARDS).issubset(set(c.execute(query))):
                continue
            lock_user(c, uid)
            existing = set(c.execute(query))
            start = time.time()
            for index, (kind, board) in enumerate(STARTER_BOARDS):
                if (kind, board) not in existing:
                    db.insert(c, db.sources, user_id=uid, kind=kind, board=board,
                              interval_minutes=1440, next_run=start + index * 5, enabled=True)


def cycle():
    from .health import heartbeat

    heartbeat("scheduler")
    with db.transaction() as c:
        row = (
            c.execute(
                select(db.sources)
                .where(
                    db.sources.c.enabled == True, db.sources.c.next_run <= time.time()
                )
                .order_by(db.sources.c.next_run)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            .mappings()
            .first()
        )
        if row:
            c.execute(
                db.sources.update()
                .where(db.sources.c.id == row["id"])
                .values(next_run=time.time() + row["interval_minutes"] * 60)
            )
    if row:
        try:
            records = discovery.board(row["kind"], row["board"])
            with db.transaction() as c:
                lock_user(c, row["user_id"])
                discovery.ingest(
                    c,
                    row["user_id"],
                    records,
                    row["kind"] + ":" + row["board"],
                    refresh=True,
                )
                rank(c, row["user_id"], source=row["kind"] + ":" + row["board"])
        except Exception as exc:
            with db.transaction() as c:
                db.insert(
                    c,
                    db.runs,
                    user_id=row["user_id"],
                    source=row["kind"],
                    result="Refresh failed: " + type(exc).__name__,
                )
    with db.transaction() as c:
        c.execute(db.sessions.delete().where(db.sessions.c.expires < time.time()))
        c.execute(
            db.employer_auth.delete().where(db.employer_auth.c.expires < time.time())
        )
        c.execute(db.throttles.delete().where(db.throttles.c.since < time.time() - 900))
        for setting in c.execute(select(db.settings)).mappings():
            cutoff = (
                datetime.now(timezone.utc)
                - timedelta(days=setting["options"]["retention_days"])
            ).isoformat(timespec="seconds")
            attempts = (
                select(db.attempts.c.id)
                .join(db.apps)
                .where(db.apps.c.user_id == setting["user_id"])
            )
            c.execute(
                db.browsers.update()
                .where(
                    db.browsers.c.attempt_id.in_(attempts),
                    db.browsers.c.created < cutoff,
                )
                .values(image=None, capture_source=None)
            )
        for reminder in c.execute(
            select(db.reminders)
            .where(db.reminders.c.sent == False, db.reminders.c.due <= db.now())
            .with_for_update(skip_locked=True)
        ).mappings():
            db.insert(
                c,
                db.notes,
                user_id=reminder["user_id"],
                message="Follow up on application #"
                + str(reminder["application_id"])
                + ".",
            )
            c.execute(
                db.reminders.update()
                .where(db.reminders.c.id == reminder["id"])
                .values(sent=True)
            )
    from .posting_links import process_next

    processed = process_next()
    queue_matches()
    deliver_notification()
    return bool(row) or processed


def queue_matches():
    """Ranked intake independent of submission permission. Skip existing applications."""
    from sqlalchemy import func
    from .workflow import create_application
    from .live import routes

    with db.engine.connect() as c:
        owners = [
            r["user_id"]
            for r in c.execute(select(db.settings)).mappings()
            if r["options"].get("auto_queue")
        ]
    for uid in owners:
        with db.transaction() as c:
            lock_user(c, uid)
            opts = db.first(c, db.settings, db.settings.c.user_id == uid)["options"]
            if not opts.get("auto_queue") or opts["mode"] == "manual":
                continue
            used = c.scalar(
                select(func.count())
                .select_from(db.apps)
                .where(db.apps.c.user_id == uid, db.apps.c.created >= db.now()[:10])
            )
            slots = max(0, opts["daily_limit"] - used)
            if not slots:
                continue
            pending = select(db.apps.c.job_id).where(db.apps.c.user_id == uid)
            matches = (
                c.execute(
                    select(db.jobs, db.matches.c.analysis)
                    .join(db.matches, db.matches.c.job_id == db.jobs.c.id)
                    .where(
                        db.jobs.c.user_id == uid,
                        db.jobs.c.expired == False,
                        ~db.jobs.c.id.in_(pending),
                    )
                    .order_by(db.matches.c.score.desc(), db.jobs.c.id)
                )
                .mappings()
                .all()
            )
            for job in matches:
                if (
                    job["analysis"]["recommendation"] != "apply"
                    or job["analysis"]["disqualifiers"]
                ):
                    continue
                if opts.get("live") and (job["demo"] or not routes(job)):
                    continue
                try:
                    create_application(c, uid, job["id"], None)
                except ValueError:
                    continue
                slots -= 1
                if not slots:
                    break


def deliver_notification():
    from .notifications import deliver, available

    with db.transaction() as c:
        connected = {
            s["user_id"]: s["options"]
            for s in c.execute(select(db.settings)).mappings()
            if available(s["options"].get("notification_channel"))
        }
        if not connected:
            return
        n = (
            c.execute(
                select(db.notes)
                .where(
                    db.notes.c.user_id.in_(list(connected)),
                    or_(
                        *[
                            (db.notes.c.user_id == uid)
                            & (db.notes.c.id > opts.get("notify_after", 0))
                            for uid, opts in connected.items()
                        ]
                    ),
                    ~db.notes.c.id.in_(select(db.deliveries.c.notification_id)),
                )
                .order_by(db.notes.c.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            .mappings()
            .first()
        )
        if not n:
            return
        did = db.insert(c, db.deliveries, notification_id=n["id"], status="sending")
    try:
        deliver(
            connected[n["user_id"]]["notification_channel"],
            confirmed=n["confirmed_application_id"] is not None,
        )
        status = "delivered"
    except Exception:
        status = "unconfirmed"
    with db.transaction() as c:
        c.execute(
            db.deliveries.update()
            .where(db.deliveries.c.id == did)
            .values(status=status)
        )


if __name__ == "__main__":
    next_preload = 0
    while True:
        try:
            if time.monotonic() >= next_preload:
                preload_boards()
                next_preload = time.monotonic() + 60
            active = cycle()
        except Exception as e:
            print("Scheduler retry:", type(e).__name__, flush=True)
            active = False
        time.sleep(2 if active else 60)
