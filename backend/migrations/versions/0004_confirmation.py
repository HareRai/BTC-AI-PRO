"""Require post-close request evidence and quarantine disputed rows."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute("DROP VIEW candles")
    op.execute("ALTER TABLE market_candles ADD COLUMN requested_ms INTEGER")
    # Pre-upgrade rows lack request evidence. Keep the raw data for comparison,
    # but do not trust old progress markers or invent timestamps.
    op.execute("""UPDATE market_candles SET quality=CASE WHEN EXISTS
        (SELECT 1 FROM disputed WHERE i=interval AND t=open_ms)
        THEN 'disputed' ELSE 'pending' END WHERE exchange='BingX' AND symbol='BTC-USDT'""")
    op.execute("""CREATE VIEW inventory AS SELECT interval i, open_ms t,
        CASE WHEN d.t IS NOT NULL THEN 'disputed'
             WHEN quality='confirmed' AND closed=1 AND requested_ms>=end_ms
                  AND received_ms>=requested_ms THEN 'confirmed'
             ELSE 'pending' END state,
        json_object('interval',interval,'symbol',symbol,'time',open_ms,'end',end_ms,
        'open',open,'high',high,'low',low,'close',close,'volume',volume,
        'closed',json(CASE WHEN closed THEN 'true' ELSE 'false' END),
        'requested',requested_ms,'updated',received_ms,'source','BingX REST') payload
        FROM market_candles m LEFT JOIN disputed d ON d.i=m.interval AND d.t=m.open_ms
        WHERE exchange='BingX' AND symbol='BTC-USDT'""")
    op.execute("""CREATE VIEW candles AS SELECT i,t,json_set(payload,'$.quality',state) body
        FROM inventory WHERE state='confirmed'""")


def downgrade():
    op.execute("DROP VIEW candles")
    op.execute("DROP VIEW inventory")
    op.execute("ALTER TABLE market_candles DROP COLUMN requested_ms")
    op.execute("""CREATE VIEW candles AS SELECT interval i,open_ms t,
        json_object('interval',interval,'symbol',symbol,'time',open_ms,'end',end_ms,
        'open',open,'high',high,'low',low,'close',close,'volume',volume,'closed',json('true'),
        'updated',received_ms,'source','BingX REST','quality',quality) body
        FROM market_candles WHERE exchange='BingX' AND symbol='BTC-USDT'
        AND closed=1 AND quality='confirmed'
        AND NOT EXISTS (SELECT 1 FROM disputed WHERE i=interval AND t=open_ms)""")
