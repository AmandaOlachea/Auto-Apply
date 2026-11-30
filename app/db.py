"""Relational storage shared by API, scheduler and isolated workstation runner."""

import os
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)

DATA = Path(os.getenv("AUTOAPPLY_DATA", ".data")).resolve()
DATA.mkdir(parents=True, exist_ok=True)
URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA / 'autoapply.db'}")
if os.getenv("DATABASE_PASSWORD_FILE"):
    from sqlalchemy.engine import URL as ConnectionURL

    URL = ConnectionURL.create(
        "postgresql+psycopg",
        username="autoapply",
        password=Path(os.environ["DATABASE_PASSWORD_FILE"]).read_text().strip(),
        host="db",
        database="autoapply",
    ).render_as_string(hide_password=False)
engine = create_engine(
    URL,
    pool_pre_ping=True,
    **(
        {"connect_args": {"timeout": 25, "check_same_thread": False}}
        if URL.startswith("sqlite")
        else {}
    ),
)
if URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def pragmas(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def key():
    path = DATA / "master.key"
    if path.exists():
        return Fernet(path.read_bytes())
    tmp = DATA / (".key-" + secrets.token_hex(12))
    with os.fdopen(
        os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
    ) as handle:
        handle.write(Fernet.generate_key())
    try:
        try:
            os.link(tmp, path)
        except FileExistsError:
            pass
    finally:
        tmp.unlink()
    return Fernet(path.read_bytes())


def seal(value):
    return key().encrypt(value)


def unseal(value):
    return key().decrypt(value)


meta = MetaData()


def ident():
    return Column("id", Integer, primary_key=True)


def ref(name, table, nullable=False):
    return Column(
        name,
        Integer,
        ForeignKey(table + ".id", ondelete="CASCADE"),
        nullable=nullable,
        index=True,
    )


def field(name, typ=Text, **kw):
    return Column(name, typ, nullable=False, **kw)


def owner():
    return ref("user_id", "users")


def created():
    return field("created", String(32), default=now)


def unique(*names):
    return UniqueConstraint(*names)


users = Table(
    "users",
    meta,
    ident(),
    field("email", String(254), unique=True),
    field("password"),
    field("demo", Boolean, default=False),
    created(),
)
sessions = Table(
    "sessions",
    meta,
    field("digest", String(64), primary_key=True),
    owner(),
    field("csrf"),
    field("expires", Float),
)
throttles = Table(
    "auth_throttles",
    meta,
    field("bucket", String(64), primary_key=True),
    field("hits", Integer),
    field("since", Float),
)
profiles = Table(
    "candidate_profiles",
    meta,
    ident(),
    owner(),
    field("details", LargeBinary),
    field("verified", Boolean),
    unique("user_id"),
)
facts = Table(
    "candidate_facts",
    meta,
    ident(),
    owner(),
    field("kind", String(40)),
    field("content", LargeBinary),
    Column("attributes", LargeBinary),
    field("verified", Boolean),
    field("source"),
    created(),
)
resumes = Table("resumes", meta, ident(), owner(), field("name"), created())
versions = Table(
    "resume_versions",
    meta,
    ident(),
    ref("resume_id", "resumes"),
    field("seq", Integer),
    field("filename"),
    field("document", LargeBinary),
    field("text", LargeBinary),
    field("digest"),
    created(),
    unique("resume_id", "seq"),
)
answers = Table(
    "answer_templates",
    meta,
    ident(),
    owner(),
    field("question"),
    field("answer", LargeBinary),
    field("classification"),
    field("source"),
    field("reusable", Boolean),
    field("updated"),
    unique("user_id", "question"),
)
prefs = Table(
    "search_preferences",
    meta,
    ident(),
    owner(),
    field("criteria", JSON),
    unique("user_id"),
)
searches = Table(
    "saved_searches",
    meta,
    ident(),
    owner(),
    field("name"),
    field("criteria", JSON),
    created(),
)
sources = Table(
    "job_sources",
    meta,
    ident(),
    owner(),
    field("kind"),
    field("board"),
    field("interval_minutes", Integer),
    field("next_run", Float),
    field("enabled", Boolean),
    unique("user_id", "kind", "board"),
)
runs = Table(
    "search_history",
    meta,
    ident(),
    owner(),
    field("source"),
    field("result"),
    created(),
)
jobs = Table(
    "jobs",
    meta,
    ident(),
    owner(),
    field("identity", String(64)),
    field("title"),
    field("employer"),
    field("category"),
    field("location"),
    field("workplace"),
    field("description"),
    field("url"),
    field("source"),
    field("external_id"),
    field("details", JSON),
    field("expired", Boolean, default=False),
    field("demo", Boolean, default=False),
    created(),
    unique("user_id", "identity"),
)
origins = Table(
    "job_origins",
    meta,
    ident(),
    owner(),
    ref("job_id", "jobs"),
    field("source", String(600)),
    field("source_key", String(64)),
    field("url"),
    field("expired", Boolean),
    field("last_seen"),
    unique("user_id", "source", "source_key"),
)
matches = Table(
    "job_matches",
    meta,
    ident(),
    owner(),
    ref("job_id", "jobs"),
    field("score", Integer),
    field("analysis", JSON),
    unique("user_id", "job_id"),
)
apps = Table(
    "applications",
    meta,
    ident(),
    owner(),
    ref("job_id", "jobs"),
    field("status"),
    field("priority", Integer, default=0),
    field("snapshot", LargeBinary),
    field("revision", Integer, default=1),
    field("approved_revision", Integer, default=0),
    field("receipt", String(100), default=""),
    field("demo", Boolean),
    field("live", Boolean, default=False),
    created(),
    unique("user_id", "job_id"),
)
employer_auth = Table(
    "employer_authorizations",
    meta,
    ident(),
    ref("application_id", "applications"),
    field("route", String(64)),
    field("payload", LargeBinary),
    field("expires", Float),
    unique("application_id"),
)
attempts = Table(
    "application_attempts",
    meta,
    ident(),
    ref("application_id", "applications"),
    field("token", String(64), unique=True),
    field("phase"),
    field("lease", Float, default=0),
    field("reason", default=""),
    created(),
)
events = Table(
    "application_events",
    meta,
    ident(),
    ref("application_id", "applications"),
    field("status"),
    field("message"),
    created(),
)
usage = Table(
    "application_answers",
    meta,
    ident(),
    ref("application_id", "applications"),
    ref("template_id", "answer_templates"),
    created(),
)
browsers = Table(
    "browser_sessions",
    meta,
    ident(),
    ref("attempt_id", "application_attempts"),
    field("stage"),
    Column("image", LargeBinary),
    Column("capture_source", LargeBinary),
    field("next_capture", Float, default=0),
    created(),
)
reviews = Table(
    "review_requests",
    meta,
    ident(),
    ref("application_id", "applications"),
    field("kind"),
    field("prompt"),
    field("resolved", Boolean, default=False),
    created(),
)
posting_links = Table(
    "posting_links",
    meta,
    ident(),
    owner(),
    field("url"),
    field("status"),
    field("lease", Float),
    created(),
    unique("user_id", "url"),
)
Index("ix_posting_links_status_lease", posting_links.c.status, posting_links.c.lease)

notes = Table(
    "notifications",
    meta,
    ident(),
    owner(),
    ref("confirmed_application_id", "applications", nullable=True),
    field("message"),
    field("read", Boolean, default=False),
    created(),
)
interviews = Table(
    "interviews",
    meta,
    ident(),
    owner(),
    ref("application_id", "applications"),
    field("kind"),
    field("scheduled"),
    field("memo", LargeBinary),
    created(),
)
settings = Table(
    "system_settings", meta, ident(), owner(), field("options", JSON), unique("user_id")
)
providers = Table(
    "ai_provider_settings",
    meta,
    ident(),
    owner(),
    field("config", JSON),
    Column("credential", LargeBinary),
    unique("user_id"),
)
tokens = Table(
    "ai_usage_records",
    meta,
    ident(),
    owner(),
    field("provider"),
    field("units", Integer),
    field("cost", Float),
    created(),
)
audit = Table("audit_logs", meta, ident(), owner(), field("action"), created())
reminders = Table(
    "followup_reminders",
    meta,
    ident(),
    owner(),
    ref("application_id", "applications"),
    field("due", String(32)),
    field("sent", Boolean, default=False),
    created(),
)
mailboxes = Table(
    "email_connections",
    meta,
    ident(),
    owner(),
    Column("refresh_token", LargeBinary),
    field("oauth_state", String(64), default=""),
    Column("verifier", LargeBinary),
    field("expires", Float, default=0),
    field("session_digest", String(64), default=""),
    unique("user_id"),
)
messages = Table(
    "email_messages",
    meta,
    ident(),
    owner(),
    ref("application_id", "applications"),
    field("external_id", String(128)),
    field("classification"),
    field("subject", LargeBinary),
    field("applied", Boolean, default=False),
    created(),
    unique("user_id", "external_id"),
)
deliveries = Table(
    "notification_deliveries",
    meta,
    ident(),
    ref("notification_id", "notifications"),
    field("status"),
    created(),
    unique("notification_id"),
)
Index("ix_jobs_user_date", jobs.c.user_id, jobs.c.created)
Index("ix_queue_claim", attempts.c.phase, attempts.c.lease)
Index("ix_app_status", apps.c.user_id, apps.c.status)


def rows(conn, table, where, order=None):
    query = table.select().where(where)
    return [
        dict(r)
        for r in conn.execute(
            query.order_by(order if order is not None else table.c.id)
        ).mappings()
    ]


def first(conn, table, where):
    return conn.execute(table.select().where(where)).mappings().first()


def insert(conn, table, **values):
    return conn.execute(table.insert().values(**values)).inserted_primary_key[0]


@contextmanager
def transaction():
    # Serialize SQLite writers before reading policy counters. PostgreSQL uses row locks.
    with engine.connect() as conn:
        if engine.dialect.name == "sqlite":
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
