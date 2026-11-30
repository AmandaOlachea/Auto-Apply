"""Follow-up reminders."""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "followup_reminders",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "application_id",
            sa.Integer,
            sa.ForeignKey("applications.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("due", sa.String(32), nullable=False),
        sa.Column("sent", sa.Boolean, nullable=False),
        sa.Column("created", sa.String(32), nullable=False),
    )


def downgrade():
    op.drop_table("followup_reminders")
