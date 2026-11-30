"""Explicit read-only Gmail OAuth. The classifier accepts mock and Gmail message envelopes."""

import base64
import hashlib
import hmac
import os
import re
import secrets
import time
from urllib.parse import urlencode
import httpx
from . import db
from .workflow import owned, transition

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
TOKEN = "https://oauth2.googleapis.com/token"
API = "https://gmail.googleapis.com/gmail/v1/users/me/messages"


def classify(text):
    t = text.casefold()
    for kind, words in (
        ("rejected", ("regret", "unfortunately", "other candidates")),
        ("interview requested", ("interview", "schedule a conversation")),
        ("offer received", ("offer letter", "offer of employment", "job offer")),
        (
            "confirmation",
            (
                "received your application",
                "application confirmation",
                "application received",
            ),
        ),
    ):
        if any(w in t for w in words):
            return kind
    return "recruiter response"


def oauth_config():
    cid = os.getenv("GMAIL_CLIENT_ID", "")
    secret = os.getenv("GMAIL_CLIENT_SECRET", "")
    redirect = os.getenv(
        "GMAIL_REDIRECT_URI", "http://127.0.0.1:8787/api/v1/mail/callback"
    )
    if not cid or not secret:
        raise ValueError(
            "The operator must configure the Gmail OAuth client first. Mock email is available."
        )
    return {"client_id": cid, "client_secret": secret, "redirect_uri": redirect}


def begin(c, session):
    cfg = oauth_config()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(60)
    values = dict(
        oauth_state=hashlib.sha256(state.encode()).hexdigest(),
        verifier=db.seal(verifier.encode()),
        expires=time.time() + 600,
        session_digest=session["digest"],
    )
    row = db.first(c, db.mailboxes, db.mailboxes.c.user_id == session["user_id"])
    if row:
        c.execute(
            db.mailboxes.update().where(db.mailboxes.c.id == row["id"]).values(**values)
        )
    else:
        db.insert(c, db.mailboxes, user_id=session["user_id"], **values)
    ch = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(
        dict(
            client_id=cfg["client_id"],
            redirect_uri=cfg["redirect_uri"],
            response_type="code",
            scope=SCOPE,
            access_type="offline",
            prompt="consent",
            state=state,
            code_challenge=ch,
            code_challenge_method="S256",
        )
    )


def exchange(c, session, state, code):
    cfg = oauth_config()
    row = db.first(c, db.mailboxes, db.mailboxes.c.user_id == session["user_id"])
    if (
        not row
        or row["expires"] <= time.time()
        or row["session_digest"] != session["digest"]
        or not hmac.compare_digest(
            row["oauth_state"], hashlib.sha256(state.encode()).hexdigest()
        )
    ):
        raise ValueError("OAuth session expired or invalid.")
    with httpx.Client(timeout=10, trust_env=False) as client:
        reply = client.post(
            TOKEN,
            data={
                **cfg,
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": db.unseal(row["verifier"]).decode(),
            },
        )
        if reply.status_code != 200:
            raise ValueError("Gmail authorization failed.")
        token = reply.json().get("refresh_token")
    if not token:
        raise ValueError("Gmail did not return an offline authorization.")
    c.execute(
        db.mailboxes.update()
        .where(db.mailboxes.c.id == row["id"])
        .values(
            refresh_token=db.seal(token.encode()),
            verifier=None,
            expires=0,
            oauth_state="",
            session_digest="",
        )
    )


def stage(c, uid, aid, external_id, subject, snippet):
    old = db.first(
        c,
        db.messages,
        (db.messages.c.external_id == external_id) & (db.messages.c.user_id == uid),
    )
    if old:
        return old["id"]
    return db.insert(
        c,
        db.messages,
        user_id=uid,
        application_id=aid,
        external_id=external_id,
        classification=classify(subject + " " + snippet),
        subject=db.seal(subject[:250].encode()),
        applied=False,
    )


def fetch_for_application(c, uid, aid):
    a = owned(c, db.apps, uid, aid)
    j = owned(c, db.jobs, uid, a["job_id"])
    mailbox = db.first(c, db.mailboxes, db.mailboxes.c.user_id == uid)
    if not mailbox or not mailbox["refresh_token"]:
        raise ValueError("Connect a read-only mailbox first.")
    cfg = oauth_config()
    employer = re.sub(r"[^\w .-]", " ", j["employer"])[:100]
    with httpx.Client(timeout=8, trust_env=False) as client:
        r = client.post(
            TOKEN,
            data={
                "client_id": cfg["client_id"],
                "client_secret": cfg["client_secret"],
                "refresh_token": db.unseal(mailbox["refresh_token"]).decode(),
                "grant_type": "refresh_token",
            },
        )
        r.raise_for_status()
        headers = {"Authorization": "Bearer " + r.json()["access_token"]}
        r = client.get(
            API,
            params={"q": f'newer_than:90d "{employer}"', "maxResults": 10},
            headers=headers,
        )
        r.raise_for_status()
        for item in r.json().get("messages", []):
            mid = item["id"]
            if not re.fullmatch("[a-zA-Z0-9_-]{1,128}", mid):
                continue
            m = client.get(
                API + "/" + mid,
                params={"format": "metadata", "metadataHeaders": "Subject"},
                headers=headers,
            )
            m.raise_for_status()
            data = m.json()
            subject = next(
                (
                    h["value"]
                    for h in data.get("payload", {}).get("headers", [])
                    if h["name"].lower() == "subject"
                ),
                "Message",
            )
            stage(c, uid, aid, mid, subject, data.get("snippet", ""))
    return {"message": "Mailbox results are ready for review."}


def apply_message(c, uid, mid):
    m = owned(c, db.messages, uid, mid)
    a = owned(c, db.apps, uid, m["application_id"])
    if m["applied"]:
        return
    if not a["receipt"]:
        raise ValueError("Review association with a confirmed application first.")
    c.execute(db.messages.update().where(db.messages.c.id == mid).values(applied=True))
    status = m["classification"]
    if status != "confirmation":
        transition(c, a["id"], status, "Reviewed correspondence.")
    db.insert(
        c,
        db.interviews,
        user_id=uid,
        application_id=a["id"],
        kind=status,
        scheduled="",
        memo=m["subject"],
    )
