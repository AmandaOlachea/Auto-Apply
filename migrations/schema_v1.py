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
)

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
    return field("created", String(32), default=str)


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
    created(),
    unique("user_id", "job_id"),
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
notes = Table(
    "notifications",
    meta,
    ident(),
    owner(),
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
Index("ix_jobs_user_date", jobs.c.user_id, jobs.c.created)
Index("ix_queue_claim", attempts.c.phase, attempts.c.lease)
Index("ix_app_status", apps.c.user_id, apps.c.status)

metadata = meta
