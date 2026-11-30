"""Retry confirmation image creation independently of application submission."""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "browser_sessions", sa.Column("capture_source", sa.LargeBinary, nullable=True)
    )
    op.add_column(
        "browser_sessions",
        sa.Column("next_capture", sa.Float, nullable=False, server_default="0"),
    )


def downgrade():
    op.drop_column("browser_sessions", "next_capture")
    op.drop_column("browser_sessions", "capture_source")
