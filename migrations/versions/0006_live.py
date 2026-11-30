from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "applications",
        sa.Column("live", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "employer_authorizations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "application_id",
            sa.Integer,
            sa.ForeignKey("applications.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("route", sa.String(64), nullable=False),
        sa.Column("payload", sa.LargeBinary, nullable=False),
        sa.Column("expires", sa.Float, nullable=False),
    )


def downgrade():
    op.drop_table("employer_authorizations")
    op.drop_column("applications", "live")
