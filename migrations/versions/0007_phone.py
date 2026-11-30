"""Durable job-link intake and owner-scoped confirmation notifications."""

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "posting_links",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("lease", sa.Float, nullable=False),
        sa.Column("created", sa.String(32), nullable=False),
        sa.UniqueConstraint("user_id", "url"),
    )
    op.create_index("ix_posting_links_user_id", "posting_links", ["user_id"])
    op.create_index(
        "ix_posting_links_status_lease", "posting_links", ["status", "lease"]
    )
    # A nullable column with a NULL default is valid on both SQLite and PostgreSQL.
    op.execute(
        "ALTER TABLE notifications ADD COLUMN confirmed_application_id INTEGER REFERENCES applications(id) ON DELETE CASCADE"
    )
    op.create_index(
        "ix_notifications_confirmed_application_id",
        "notifications",
        ["confirmed_application_id"],
    )


def downgrade():
    op.drop_index(
        "ix_notifications_confirmed_application_id", table_name="notifications"
    )
    op.drop_column("notifications", "confirmed_application_id")
    op.drop_table("posting_links")
