import hashlib
import hmac
import os
import re
import secrets
import time
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException
from . import db
from .service import initialize

ph = PasswordHasher()
DUMMY = ph.hash(secrets.token_hex(16))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def rate(c, bucket, limit=12):
    k = digest(bucket)
    if db.engine.dialect.name == "postgresql":
        from sqlalchemy import text

        c.execute(
            text("SELECT pg_advisory_xact_lock(:bucket)"), {"bucket": int(k[:15], 16)}
        )
    row = db.first(c, db.throttles, db.throttles.c.bucket == k)
    t = time.time()
    if row and row["since"] > t - 900 and row["hits"] >= limit:
        raise HTTPException(429, "Try again later.")
    if row:
        c.execute(
            db.throttles.update()
            .where(db.throttles.c.bucket == k)
            .values(
                hits=row["hits"] + 1 if row["since"] > t - 900 else 1,
                since=row["since"] if row["since"] > t - 900 else t,
            )
        )
    else:
        db.insert(c, db.throttles, bucket=k, hits=1, since=t)


def auth_request(request, response, action, body):
    with db.transaction() as c:
        rate(c, (request.client.host if request.client else "local") + action)
    with db.transaction() as c:
        demo = action == "demo"
        if demo and os.getenv("ENABLE_DEMO", "1") != "1":
            raise HTTPException(403, "Demo is disabled.")
        email = (
            ("demo-" + secrets.token_hex(8) + "@example.invalid")
            if demo
            else str(body.get("email", "")).strip().lower()
        )
        pw = secrets.token_urlsafe(30) if demo else str(body.get("password", ""))
        if (
            not re.fullmatch(r"[^@\s]{1,100}@[^@\s]{1,120}\.[^@\s]{1,32}", email)
            or not 12 <= len(pw) <= 256
        ):
            raise ValueError("Enter an email and a password of 12–256 characters.")
        u = db.first(c, db.users, db.users.c.email == email)
        if action in ("register", "demo"):
            if not demo and db.engine.dialect.name == "postgresql":
                from sqlalchemy import text

                c.execute(text("SELECT pg_advisory_xact_lock(79136482)"))
            if (
                not demo
                and os.getenv("ALLOW_REGISTRATION", "1") != "1"
                and c.execute(
                    db.users.select().where(db.users.c.demo == False).limit(1)
                ).first()
            ):
                raise HTTPException(403, "Registration is closed.")
            if u:
                raise ValueError("Unable to create this account.")
            uid = db.insert(c, db.users, email=email, password=ph.hash(pw), demo=demo)
            initialize(c, uid, demo)
        elif action == "login":
            try:
                ok = ph.verify(u["password"] if u else DUMMY, pw)
            except VerifyMismatchError:
                ok = False
            if not ok or not u:
                raise HTTPException(401, "Invalid sign-in details.")
            uid = u["id"]
        else:
            raise HTTPException(404)
        token = secrets.token_urlsafe(48)
        csrf = secrets.token_urlsafe(32)
        db.insert(
            c,
            db.sessions,
            digest=digest(token),
            user_id=uid,
            csrf=csrf,
            expires=time.time() + 86400,
        )
        response.set_cookie(
            "autoapply_session",
            token,
            httponly=True,
            samesite="strict",
            secure=os.getenv("SECURE_COOKIES", "0") == "1",
            max_age=86400,
            path="/",
        )
        db.insert(c, db.audit, user_id=uid, action=action)
        return {"csrf": csrf}


def identity(request):
    with db.engine.connect() as c:
        s = db.first(
            c,
            db.sessions,
            (
                db.sessions.c.digest
                == digest(request.cookies.get("autoapply_session", ""))
            )
            & (db.sessions.c.expires > time.time()),
        )
    if not s:
        raise HTTPException(401, "Please sign in.")
    if request.method not in ("GET", "HEAD") and not hmac.compare_digest(
        request.headers.get("x-csrf-token", ""), s["csrf"]
    ):
        raise HTTPException(403, "Refresh this page and try again.")
    return s
