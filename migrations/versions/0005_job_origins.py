"""Preserve multiple source attributions and independent expiry."""

import hashlib
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    table = op.create_table(
        "job_origins",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "job_id",
            sa.Integer,
            sa.ForeignKey("jobs.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("source", sa.String(600), nullable=False),
        sa.Column("source_key", sa.String(64), nullable=False),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("expired", sa.Boolean, nullable=False),
        sa.Column("last_seen", sa.Text, nullable=False),
        sa.UniqueConstraint("user_id", "source", "source_key"),
    )
    c = op.get_bind()
    for j in c.execute(
        sa.text(
            "select id,user_id,source,identity,external_id,url,expired,created from jobs order by id"
        )
    ).mappings():
        k = (
            hashlib.sha256(j["external_id"].encode()).hexdigest()
            if j["external_id"]
            else j["identity"]
        )
        # Preserve earlier versions with multiple URLs for the same external ID.
        exists = c.execute(
            sa.select(table.c.id).where(
                table.c.user_id == j["user_id"],
                table.c.source == j["source"],
                table.c.source_key == k,
            )
        ).first()
        c.execute(
            table.insert().values(
                user_id=j["user_id"],
                job_id=j["id"],
                source=j["source"],
                source_key=j["identity"] if exists else k,
                url=j["url"],
                expired=j["expired"],
                last_seen=j["created"],
            )
        )


def downgrade():
    op.drop_table("job_origins")
