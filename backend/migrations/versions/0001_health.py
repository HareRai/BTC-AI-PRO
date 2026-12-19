"""Store only the most recent connection event, never use it as a live price."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.create_table(
        "feed_health",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("observed_ms", sa.BigInteger, nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
    )


def downgrade():
    op.drop_table("feed_health")
