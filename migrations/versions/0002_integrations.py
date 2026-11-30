"""Private read-only mailbox, message deduplication and generic notification delivery."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def pk():
    return sa.Column("id", sa.Integer, primary_key=True)


def ref(name, target):
    return sa.Column(
        name,
        sa.Integer,
        sa.ForeignKey(target + ".id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


def col(name, type):
    return sa.Column(name, type, nullable=False)


def upgrade():
    op.create_table(
        "email_connections",
        pk(),
        ref("user_id", "users"),
        sa.Column("refresh_token", sa.LargeBinary),
        col("oauth_state", sa.String(64)),
        sa.Column("verifier", sa.LargeBinary),
        col("expires", sa.Float),
        col("session_digest", sa.String(64)),
        sa.UniqueConstraint("user_id"),
    )
    op.create_table(
        "email_messages",
        pk(),
        ref("user_id", "users"),
        ref("application_id", "applications"),
        col("external_id", sa.String(128)),
        col("classification", sa.Text),
        col("subject", sa.LargeBinary),
        col("applied", sa.Boolean),
        col("created", sa.String(32)),
        sa.UniqueConstraint("user_id", "external_id"),
    )
    op.create_table(
        "notification_deliveries",
        pk(),
        ref("notification_id", "notifications"),
        col("status", sa.Text),
        col("created", sa.String(32)),
        sa.UniqueConstraint("notification_id"),
    )


def downgrade():
    for name in ("notification_deliveries", "email_messages", "email_connections"):
        op.drop_table(name)
