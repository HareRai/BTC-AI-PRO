"""Persist BTC-USDT candles without changing the health table."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.create_table(
        "market_candles",
        sa.Column("exchange", sa.String(16), primary_key=True),
        sa.Column("symbol", sa.String(16), primary_key=True),
        sa.Column("interval", sa.String(4), primary_key=True),
        sa.Column("open_ms", sa.BigInteger, primary_key=True),
        *[
            sa.Column(k, sa.Text, nullable=False)
            for k in ("open", "high", "low", "close", "volume")
        ],
        sa.Column("closed", sa.Boolean, nullable=False),
        sa.Column("received_ms", sa.BigInteger, nullable=False),
    )


def downgrade():
    op.drop_table("market_candles")
