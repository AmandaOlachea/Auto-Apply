"""Encrypted, portable personal-workspace backups. Restore only into an empty migrated database."""

import argparse
import base64
import getpass
import gzip
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import func, select, text
from app import db

MAGIC = b"AUTOAPPLY-BACKUP-1\n"
SKIP = {"sessions", "auth_throttles", "employer_authorizations"}


def crypt(password, salt):
    if len(password) < 16:
        raise ValueError("Use a backup passphrase of at least 16 characters.")
    return AESGCM(
        hashlib.scrypt(
            password.encode(),
            salt=salt,
            n=2**15,
            r=8,
            p=1,
            dklen=32,
            maxmem=64 * 1024**2,
        )
    )


def encode(v):
    if isinstance(v, bytes):
        return {"_binary": base64.b64encode(v).decode("ascii")}
    raise TypeError(type(v).__name__)


def decode(v):
    if set(v) == {"_binary"}:
        return base64.b64decode(v["_binary"], validate=True)
    return v


def archive(target, password, portal_dir):
    if target.exists():
        raise ValueError("Choose a new backup file.")
    db.key()
    with db.engine.connect() as c:
        if db.engine.dialect.name == "postgresql":
            c = c.execution_options(isolation_level="REPEATABLE READ")
        else:
            c.exec_driver_sql("BEGIN")
        version = c.scalar(text("SELECT version_num FROM alembic_version"))
        tables = {
            t.name: [dict(r) for r in c.execute(t.select()).mappings()]
            for t in db.meta.sorted_tables
            if t.name not in SKIP
        }
    receipts = []
    portal = portal_dir / "receipts.sqlite"
    if portal.exists():
        with sqlite3.connect(portal) as c:
            receipts = c.execute("SELECT token,receipt FROM receipts").fetchall()
    payload = {
        "revision": version,
        "tables": tables,
        "key": (db.DATA / "master.key").read_bytes(),
        "receipts": receipts,
    }
    raw = gzip.compress(json.dumps(payload, default=encode).encode())
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    data = MAGIC + salt + nonce + crypt(password, salt).encrypt(nonce, raw, MAGIC)
    with os.fdopen(
        os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
    ) as f:
        f.write(data)
    return len(tables)


def suspend_restored_delivery(c):
    """An archive cannot attest to employer activity that happened after its creation."""
    for row in c.execute(db.settings.select()).mappings().all():
        opts = dict(row["options"])
        if opts.get("live") or opts.get("notification_channel", "off") != "off":
            opts.update(
                live=False,
                mode="assisted",
                auto_queue=False,
                automatic_opt_in=False,
                notification_channel="off",
            )
            c.execute(
                db.settings.update()
                .where(db.settings.c.id == row["id"])
                .values(options=opts)
            )
    pending = (
        "queued",
        "preparing",
        "ready to submit",
        "submitting",
        "awaiting approval",
        "awaiting user input",
        "paused",
        "failed",
    )
    for app in (
        c.execute(
            db.apps.select().where(
                db.apps.c.live == True, db.apps.c.status.in_(pending)
            )
        )
        .mappings()
        .all()
    ):
        aid = app["id"]
        c.execute(
            db.attempts.update()
            .where(db.attempts.c.application_id == aid, db.attempts.c.phase != "done")
            .values(phase="cancelled")
        )
        c.execute(
            db.reviews.update()
            .where(db.reviews.c.application_id == aid)
            .values(resolved=True)
        )
        c.execute(
            db.apps.update()
            .where(db.apps.c.id == aid)
            .values(status="submission uncertain", approved_revision=0)
        )
        message = "Restored from backup. Verify activity since the backup in your employer account before continuing."
        db.insert(
            c,
            db.events,
            application_id=aid,
            status="submission uncertain",
            message=message,
        )
        db.insert(
            c,
            db.reviews,
            application_id=aid,
            kind="reconcile",
            prompt=message,
            resolved=False,
        )


def restore(source, password, portal_dir):
    data = source.read_bytes()
    if not data.startswith(MAGIC):
        raise ValueError("Invalid archive.")
    frame = data[len(MAGIC) :]
    raw = crypt(password, frame[:16]).decrypt(frame[16:28], frame[28:], MAGIC)
    payload = json.loads(gzip.decompress(raw), object_hook=decode)
    portal_dir.mkdir(parents=True, exist_ok=True)
    portal = portal_dir / "receipts.sqlite"
    keyfile = db.DATA / "master.key"
    if portal.exists() or keyfile.exists():
        raise ValueError("Use a fresh private-data and receipt directory.")
    # Validate the complete authenticated payload before creating target artifacts.
    db.Fernet(payload["key"])
    with db.transaction() as c:
        if (
            c.scalar(text("SELECT version_num FROM alembic_version"))
            != payload["revision"]
        ):
            raise ValueError("Restore with the matching release and migrate afterward.")
        if any(
            c.scalar(select(func.count()).select_from(t)) for t in db.meta.sorted_tables
        ):
            raise ValueError("Restore requires an empty database.")
        key_created = False
        portal_created = False
        try:
            for t in db.meta.sorted_tables:
                values = payload["tables"].get(t.name, [])
                if not values:
                    continue
                c.execute(t.insert(), values)
                if db.engine.dialect.name == "postgresql" and "id" in t.c:
                    c.execute(
                        text(
                            "SELECT setval(pg_get_serial_sequence(:name,'id'), :value, true)"
                        ),
                        {"name": t.name, "value": max(x["id"] for x in values)},
                    )
            suspend_restored_delivery(c)
            with os.fdopen(
                os.open(keyfile, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
            ) as fp:
                key_created = True
                fp.write(payload["key"])
            fd = os.open(portal, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
            portal_created = True
            with sqlite3.connect(portal) as sc:
                sc.execute(
                    "CREATE TABLE receipts (token TEXT PRIMARY KEY, receipt TEXT NOT NULL UNIQUE)"
                )
                sc.executemany("INSERT INTO receipts VALUES (?,?)", payload["receipts"])
            c.commit()
        except BaseException:
            if key_created:
                keyfile.unlink(missing_ok=True)
            if portal_created:
                portal.unlink(missing_ok=True)
            raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("operation", choices=["backup", "restore"])
    p.add_argument("archive", type=Path)
    p.add_argument(
        "--portal-dir",
        type=Path,
        default=Path(os.getenv("PORTAL_DATA", ".data/portal")),
    )
    p.add_argument("--passphrase-file", type=Path)
    a = p.parse_args()
    password = (
        a.passphrase_file.read_text().strip()
        if a.passphrase_file
        else getpass.getpass("Backup passphrase: ")
    )
    if a.operation == "backup":
        archive(a.archive, password, a.portal_dir)
    else:
        restore(a.archive, password, a.portal_dir)
    print(a.operation.capitalize() + " complete.")


if __name__ == "__main__":
    main()
