"""Leased application worker. Simulation and opted-in employer transports are separate."""

import os
import re
import time
from urllib.parse import urlsplit
import httpx
from playwright.sync_api import sync_playwright
from sqlalchemy import select
from . import db, live
from .adapters import REGISTRY
from .domain import docx_bytes, pack, unpack
from .workflow import approve, enforce_policy, lock_user, review, transition

PORTAL = os.getenv("SIMULATOR_URL", "http://127.0.0.1:8792").rstrip("/")
if (
    urlsplit(PORTAL).hostname not in ("127.0.0.1", "simulator", "localhost")
    or urlsplit(PORTAL).scheme != "http"
    or urlsplit(PORTAL).path
):
    raise RuntimeError("Use the dedicated local simulator origin.")


def confirmed(token):
    data = httpx.get(f"{PORTAL}/receipt/{token}", timeout=4, trust_env=False).json()
    receipt = data.get("receipt") or ""
    return receipt if re.fullmatch("SIM-[0-9A-F]{16}", receipt) else ""


def run_browser(snap, token, submitting):
    with sync_playwright() as pw:
        options = {"headless": True}
        if os.getenv("BROWSER_EXECUTABLE"):
            options["executable_path"] = os.environ["BROWSER_EXECUTABLE"]
        browser = pw.chromium.launch(**options)
        ctx = browser.new_context(service_workers="block", accept_downloads=False)
        ctx.set_default_timeout(int(os.getenv("BROWSER_TIMEOUT_MS", "10000")))
        contract = REGISTRY.get(snap.get("adapter"), REGISTRY["generic"])
        adapter = contract.name
        scenario = snap["scenario"]
        if not re.fullmatch("[a-z]+", scenario):
            raise ValueError("Unsupported fixture")
        url = f"{PORTAL}/form/{adapter}/{scenario}/{token}"

        def guard(route):
            req = route.request
            same = req.url.split("?")[0] == url
            if same and (req.method == "GET" or (req.method == "POST" and submitting)):
                route.continue_()
            else:
                route.abort()

        ctx.route("**/*", guard)
        page = ctx.new_page()

        def result(stage, detail=""):
            try:
                image = page.screenshot(timeout=4000)
            except Exception:
                image = None
            return stage, detail, image

        try:
            response = page.goto(url, wait_until="domcontentloaded")
            if not response or response.status >= 400:
                return result("failed", "Simulator unavailable or posting expired.")
            interrupt = page.locator("[data-interruption]")
            if interrupt.count():
                return result(
                    "interruption", interrupt.get_attribute("data-interruption")
                )
            for _ in range(4):
                for label, value in (
                    (contract.name_label, snap["name"]),
                    (contract.email_label, snap["email"]),
                ):
                    field = page.get_by_label(label, exact=True)
                    if field.count():
                        field.fill(value)
                upload = page.get_by_label(contract.resume_label, exact=True)
                if upload.count():
                    upload.set_input_files(
                        {
                            "name": "tailored-resume.docx",
                            "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            "buffer": docx_bytes(snap["name"], snap["resume"]),
                        }
                    )
                method = page.get_by_label("Preferred contact method")
                if method.count():
                    method.select_option(label="Email")
                for field in page.locator("input,select,textarea").all():
                    if not field.is_visible() or field.get_attribute("name") in (
                        "name",
                        "email",
                        "resume",
                        "method",
                    ):
                        continue
                    label = field.evaluate(
                        "el => el.labels?.[0]?.textContent.trim() || el.name"
                    )
                    typ = field.get_attribute("type")
                    if typ == "radio":
                        question = field.evaluate(
                            "el=>el.closest('fieldset')?.querySelector('legend')?.textContent.trim() || el.name"
                        )
                        value = snap["answers"].get(question)
                        if value is None:
                            return result("question", question)
                        if value.casefold() in (
                            label.casefold(),
                            (field.get_attribute("value") or "").casefold(),
                        ):
                            field.check()
                        continue
                    value = snap["answers"].get(label)
                    if value is None:
                        return result("question", label)
                    typ = field.get_attribute("type")
                    if typ == "checkbox":
                        if value.casefold() not in ("yes", "no"):
                            return result(
                                "validation", "Checkbox response must be Yes or No."
                            )
                        field.set_checked(value.casefold() == "yes")
                    elif field.evaluate("el=>el.tagName") == "SELECT":
                        field.select_option(label=value)
                    else:
                        field.fill(value)
                if page.get_by_role("alert").count():
                    return result(
                        "validation", "Employer validation requires correction."
                    )
                if not page.locator("form").evaluate("f=>f.checkValidity()"):
                    return result("validation", "Required fields are incomplete.")
                step = page.get_by_role("button", name=contract.next_button, exact=True)
                if step.count():
                    step.click()
                    continue
                if not submitting:
                    return result("prepared", "Supported fields completed.")
                page.get_by_role(
                    "button", name=contract.submit_button, exact=True
                ).click()
                receipt = page.locator("[data-receipt]")
                if not receipt.count():
                    return result("uncertain", "Confirmation was not displayed.")
                visible = receipt.get_attribute("data-receipt")
                if visible and visible == confirmed(token):
                    return result("submitted", visible)
                return result("uncertain", "Receipt verification incomplete.")
            return result("failed", "Maximum form steps exceeded.")
        finally:
            browser.close()


def finish(c, app, attempt, stage, detail, image=None):
    aid = app["id"]
    c.execute(
        db.attempts.update()
        .where(db.attempts.c.id == attempt["id"])
        .values(phase="done", reason=stage)
    )
    capture_id = db.insert(
        c,
        db.browsers,
        attempt_id=attempt["id"],
        stage=stage,
        image=db.seal(image) if image else None,
    )
    if stage == "submitted":
        c.execute(db.apps.update().where(db.apps.c.id == aid).values(receipt=detail))
        transition(
            c,
            aid,
            "submitted",
            (
                "Employer receipt verified: "
                if app["live"]
                else "Simulator receipt verified: "
            )
            + detail,
        )
    elif stage == "prepared":
        notes = unpack(db.unseal(app["snapshot"])).get("review_notes", [])
        prompt = " ".join(
            notes
            + [
                "Review the completed form and approve employer submission."
                if app["live"]
                else "Review the completed form and approve simulated submission."
            ]
        )
        automatic = (
            db.first(c, db.settings, db.settings.c.user_id == app["user_id"])[
                "options"
            ]["mode"]
            == "automatic"
        )
        review(c, app, "approval", prompt, notify=not automatic)
        if automatic:
            try:
                approve(c, db.first(c, db.apps, db.apps.c.id == aid), True)
            except ValueError:
                db.insert(c, db.notes, user_id=app["user_id"], message=prompt)
    elif stage == "question":
        # Explicit exact-question approval is required even for sensitive fields.
        tpl = db.first(
            c,
            db.answers,
            (db.answers.c.user_id == app["user_id"])
            & (db.answers.c.question == detail)
            & (db.answers.c.reusable == True),
        )
        if tpl and tpl["classification"] in (
            "Verified factual answer",
            "User-approved reusable answer",
        ):
            snap = unpack(db.unseal(app["snapshot"]))
            snap["answers"][detail] = db.unseal(tpl["answer"]).decode()
            snap.setdefault("reused_templates", {})[detail] = tpl["id"]
            c.execute(
                db.apps.update()
                .where(db.apps.c.id == aid)
                .values(
                    snapshot=db.seal(pack(snap)),
                    revision=app["revision"] + 1,
                    approved_revision=0,
                )
            )
            db.insert(c, db.usage, application_id=aid, template_id=tpl["id"])
            transition(c, aid, "queued", "Applied a verified exact-question answer.")
            from .workflow import request_attempt

            request_attempt(c, aid, "prepare")
        else:
            review(c, app, stage, detail)
    elif stage in ("interruption", "sign-in", "validation"):
        review(c, app, stage, detail)
    elif stage == "uncertain":
        transition(c, aid, "submission uncertain", detail)
        db.insert(
            c,
            db.reviews,
            application_id=aid,
            kind="reconcile",
            prompt="Check employer application history. Automatic retry is locked."
            if app["live"]
            else "Check simulator receipt before retrying.",
            resolved=False,
        )
        db.insert(
            c,
            db.notes,
            user_id=app["user_id"],
            message="Submission outcome requires review.",
        )
    else:
        transition(c, aid, "failed", detail)
        db.insert(
            c,
            db.notes,
            user_id=app["user_id"],
            message="Browser session failed. See the application timeline.",
        )

    return capture_id


def tick():
    from .health import heartbeat

    from .confirmation import render_pending, source

    heartbeat("worker")
    if render_pending(PORTAL):
        return True
    with db.transaction() as c:
        eligible = db.attempts.c.phase.in_(
            [
                "prepare",
                "submit",
                "auto_submit",
                "running_prepare",
                "running_submit",
                "device_poll",
                "running_poll",
                "desktop_auto",
                "desktop_review",
                "running_desktop",
            ]
        ) & (db.attempts.c.lease <= time.time())
        candidate = c.execute(
            select(db.attempts.c.id, db.apps.c.user_id)
            .join(db.apps)
            .where(eligible)
            .order_by(db.apps.c.priority.desc(), db.attempts.c.id)
            .limit(1)
        ).first()
        if not candidate:
            return False
        lock_user(c, candidate.user_id)
        row = (
            c.execute(
                select(db.attempts)
                .where(db.attempts.c.id == candidate.id, eligible)
                .with_for_update(skip_locked=True)
            )
            .mappings()
            .first()
        )
        if not row:
            return False
        app = db.first(c, db.apps, db.apps.c.id == row["application_id"])
        if row["phase"] == "running_desktop":
            c.execute(
                db.reviews.update()
                .where(
                    db.reviews.c.application_id == app["id"],
                    db.reviews.c.kind == "approval",
                )
                .values(resolved=True)
            )
            finish(
                c,
                app,
                row,
                "interruption",
                "The desktop session closed before submission. Open a new employer browser.",
            )
            return True
        if row["phase"] == "running_submit":
            finish(c, app, row, "uncertain", "Worker interrupted during submission.")
            return True
        polling = row["phase"] in ("device_poll", "running_poll")
        if not (polling and app["status"] == "awaiting user input") and app[
            "status"
        ] not in ("queued", "preparing", "ready to submit"):
            c.execute(
                db.attempts.update()
                .where(db.attempts.c.id == row["id"])
                .values(phase="cancelled")
            )
            return True
        desktop = row["phase"] in ("desktop_auto", "desktop_review")
        automatic = row["phase"] in ("auto_submit", "desktop_auto")
        submitting = desktop or row["phase"] in ("submit", "auto_submit")
        if app["live"]:
            if desktop:
                from .handoff import allowed

                if not allowed(
                    db.first(c, db.users, db.users.c.id == app["user_id"])["email"]
                ):
                    finish(
                        c,
                        app,
                        row,
                        "interruption",
                        "This worker desktop is unavailable for the account.",
                    )
                    return True
            opts = db.first(c, db.settings, db.settings.c.user_id == app["user_id"])[
                "options"
            ]
            if not live.enabled() or not opts.get("live") or opts["mode"] == "manual":
                finish(
                    c,
                    app,
                    row,
                    "interruption",
                    "Employer execution is disabled in Settings or deployment.",
                )
                return True
        if submitting:
            try:
                if app["approved_revision"] != app["revision"]:
                    raise ValueError("Approval expired.")
                enforce_policy(c, app, automatic)
            except ValueError as e:
                finish(c, app, row, "interruption", str(e))
                return True
        token = row["token"]
        lease = time.time() + (360 if desktop else 180)
        c.execute(
            db.attempts.update()
            .where(db.attempts.c.id == row["id"])
            .values(
                phase="running_desktop"
                if desktop
                else (
                    "running_poll"
                    if polling
                    else ("running_submit" if submitting else "running_prepare")
                ),
                lease=lease,
            )
        )
        if not polling:
            transition(
                c,
                app["id"],
                "submitting" if submitting and not desktop else "preparing",
                "Employer form processing started."
                if app["live"]
                else "Simulated browser started.",
            )
        snap = unpack(db.unseal(app["snapshot"]))
        if app["live"]:
            grant = db.first(
                c, db.employer_auth, db.employer_auth.c.application_id == app["id"]
            )
            if grant and grant["route"] == snap.get("selected_route"):
                snap["employer_auth"] = unpack(db.unseal(grant["payload"]))
    capture_id = None
    outcome = None
    try:
        if app["live"]:
            if desktop:
                from .handoff import run

                def authorized():
                    with db.transaction() as c:
                        lock_user(c, app["user_id"])
                        current = db.first(c, db.apps, db.apps.c.id == app["id"])
                        if (
                            not current
                            or current["revision"] != app["revision"]
                            or current["approved_revision"] != app["revision"]
                            or current["status"] not in ("preparing", "ready to submit")
                        ):
                            return False
                        try:
                            enforce_policy(c, current, automatic)
                        except ValueError:
                            return False
                        claimed = c.execute(
                            db.attempts.update()
                            .where(
                                db.attempts.c.id == row["id"],
                                db.attempts.c.phase == "running_desktop",
                                db.attempts.c.lease == lease,
                            )
                            .values(phase="running_submit")
                        )
                        if not claimed.rowcount:
                            return False
                        transition(
                            c,
                            app["id"],
                            "submitting",
                            "Dispatching the approved employer form.",
                        )
                        return True

                def active():
                    with db.engine.connect() as c:
                        current = db.first(c, db.apps, db.apps.c.id == app["id"])
                        return (
                            current
                            and current["status"]
                            in ("preparing", "awaiting approval", "ready to submit")
                            and live.enabled()
                        )

                def prepared():
                    with db.transaction() as c:
                        lock_user(c, app["user_id"])
                        current = db.first(c, db.apps, db.apps.c.id == app["id"])
                        if not current or current["status"] != "preparing":
                            raise ValueError("Application paused.")
                        c.execute(
                            db.apps.update()
                            .where(db.apps.c.id == app["id"])
                            .values(approved_revision=0)
                        )
                        review(
                            c,
                            current,
                            "approval",
                            "Review the private preview of the employer form, then approve here.",
                        )

                def approved():
                    with db.engine.connect() as c:
                        current = db.first(c, db.apps, db.apps.c.id == app["id"])
                        return (
                            current
                            and current["status"] == "ready to submit"
                            and current["approved_revision"] == app["revision"]
                        )

                outcome = run(snap, automatic, authorized, active, prepared, approved)
            elif polling and "code" not in snap.get("employer_auth", {}):
                outcome = live.Outcome(
                    "interruption",
                    "Employer sign-in expired. Start verification again.",
                )
            else:

                def confirm_dispatch():
                    with db.transaction() as c:
                        lock_user(c, app["user_id"])
                        current = db.first(c, db.apps, db.apps.c.id == app["id"])
                        claimed = db.first(
                            c,
                            db.attempts,
                            (db.attempts.c.id == row["id"])
                            & (db.attempts.c.phase == "running_submit")
                            & (db.attempts.c.lease == lease),
                        )
                        if (
                            not claimed
                            or not current
                            or current["status"] != "submitting"
                            or current["approved_revision"] != current["revision"]
                            or current["revision"] != app["revision"]
                        ):
                            return False
                        try:
                            enforce_policy(c, current, automatic)
                        except ValueError:
                            return False
                        return True

                outcome = live.execute(snap, submitting, polling, confirm_dispatch)
            stage, detail, img = outcome.stage, outcome.message, None
        else:
            stage, detail, img = run_browser(snap, token, submitting)
    except Exception as exc:
        stage, detail, img = (
            ("uncertain" if submitting else "failed"),
            "Browser execution interrupted (" + type(exc).__name__ + ").",
            None,
        )
    with db.transaction() as c:
        lock_user(c, app["user_id"])
        active = db.first(
            c,
            db.attempts,
            (db.attempts.c.id == row["id"])
            & (db.attempts.c.lease == lease)
            & db.attempts.c.phase.in_(
                ["running_prepare", "running_submit", "running_poll", "running_desktop"]
            ),
        )
        if active:
            app = db.first(c, db.apps, db.apps.c.id == row["application_id"])
            if desktop:
                c.execute(
                    db.reviews.update()
                    .where(
                        db.reviews.c.application_id == app["id"],
                        db.reviews.c.kind == "approval",
                    )
                    .values(resolved=True)
                )
            if outcome:
                stored = unpack(db.unseal(app["snapshot"]))
                if outcome.selected and stage != "submitted":
                    stored["selected_route"] = outcome.selected
                    for dest in live.routes(stored["listing"]):
                        if live.fingerprint(dest) == outcome.selected:
                            stored["destination"] = dest["form"]
                    c.execute(
                        db.apps.update()
                        .where(db.apps.c.id == app["id"])
                        .values(snapshot=db.seal(pack(stored)))
                    )
                if stage in ("device", "device_wait", "authorized"):
                    c.execute(
                        db.employer_auth.delete().where(
                            db.employer_auth.c.application_id == app["id"]
                        )
                    )
                    db.insert(
                        c,
                        db.employer_auth,
                        application_id=app["id"],
                        route=stored["selected_route"],
                        payload=db.seal(pack(outcome.auth)),
                        expires=outcome.auth["expires"],
                    )
                    if stage == "authorized":
                        c.execute(
                            db.reviews.update()
                            .where(
                                db.reviews.c.application_id == app["id"],
                                db.reviews.c.kind == "employer MFA",
                            )
                            .values(resolved=True)
                        )
                        c.execute(
                            db.attempts.update()
                            .where(db.attempts.c.id == row["id"])
                            .values(phase="prepare", lease=0)
                        )
                        transition(
                            c,
                            app["id"],
                            "queued",
                            "Employer authorization confirmed. Resuming preparation.",
                        )
                    else:
                        c.execute(
                            db.attempts.update()
                            .where(db.attempts.c.id == row["id"])
                            .values(phase="device_poll", lease=outcome.auth["next"])
                        )
                        if stage == "device":
                            review(c, app, "employer MFA", detail)
                    return True
                if polling:
                    c.execute(
                        db.reviews.update()
                        .where(
                            db.reviews.c.application_id == app["id"],
                            db.reviews.c.kind == "employer MFA",
                        )
                        .values(resolved=True)
                    )
                if stage in (
                    "submitted",
                    "uncertain",
                    "failed",
                    "interruption",
                    "sign-in",
                ):
                    c.execute(
                        db.employer_auth.delete().where(
                            db.employer_auth.c.application_id == app["id"]
                        )
                    )
            capture_id = finish(c, app, row, stage, detail, img)
            if stage == "submitted" and img is None:
                payload = (
                    source(outcome.confirmation_page, outcome.receipt_element)
                    if outcome and outcome.confirmation_page
                    else source()
                )
                c.execute(
                    db.browsers.update()
                    .where(db.browsers.c.id == capture_id)
                    .values(capture_source=payload)
                )
    if capture_id and stage == "submitted" and img is None:
        render_pending(PORTAL, capture_id)
    return True


if __name__ == "__main__":
    while True:
        try:
            if not tick():
                time.sleep(1)
        except KeyboardInterrupt:
            break
        except Exception as exc:
            print("Worker retry:", type(exc).__name__, flush=True)
            time.sleep(3)
