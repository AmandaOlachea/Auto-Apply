"""Optional structured metadata for candidate records."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "candidate_facts", sa.Column("attributes", sa.LargeBinary, nullable=True)
    )


def downgrade():
    op.drop_column("candidate_facts", "attributes")
