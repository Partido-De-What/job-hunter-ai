"""Store Gmail reply metadata and the local review queue."""

import sqlalchemy as sa
from alembic import op

revision = "0005_application_replies"
down_revision = "0004_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "application_replies",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("mailbox", sa.String(320), nullable=False),
        sa.Column("message_id", sa.String(100), nullable=False),
        sa.Column("thread_id", sa.String(100)),
        sa.Column("job_id", sa.Integer, sa.ForeignKey("jobs.id")),
        sa.Column("received_at", sa.DateTime, nullable=False),
        sa.Column("discovered_at", sa.DateTime, nullable=False),
        sa.Column("sender", sa.String(320)),
        sa.Column("subject", sa.String(500)),
        sa.Column("kind", sa.String(30)),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("confirmed", sa.Boolean, nullable=False),
        sa.UniqueConstraint("mailbox", "message_id", name="uq_application_reply_message"),
    )
    for column in ("job_id", "state", "thread_id", "discovered_at"):
        op.create_index(f"ix_application_replies_{column}", "application_replies", [column])


def downgrade() -> None:
    raise RuntimeError("Downgrade is disabled to protect your data. Restore a .bak file instead.")
