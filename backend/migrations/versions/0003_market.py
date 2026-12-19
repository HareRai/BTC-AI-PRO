"""BTC-USDT only, UTC milliseconds."""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.execute("ALTER TABLE market_candles ADD COLUMN end_ms INTEGER")
    op.execute("ALTER TABLE market_candles ADD COLUMN quality TEXT NOT NULL DEFAULT 'pending'")
    op.execute("""CREATE VIEW candles AS SELECT interval i,open_ms t,
        json_object('interval',interval,'symbol',symbol,'time',open_ms,'end',end_ms,
        'open',open,'high',high,'low',low,'close',close,'volume',volume,'closed',json('true'),
        'updated',received_ms,'source','BingX REST','quality',quality) body
        FROM market_candles WHERE exchange='BingX' AND symbol='BTC-USDT'
        AND closed=1 AND quality='confirmed'""")
    op.execute("CREATE TABLE disputed(i TEXT,t INTEGER,PRIMARY KEY(i,t))")
    op.execute(
        "CREATE TABLE events(id INTEGER PRIMARY KEY, at INTEGER NOT NULL,kind TEXT NOT NULL,body TEXT NOT NULL)"
    )
    op.execute("CREATE INDEX event_kind ON events(kind,at)")
    for name, key in [
        ("snapshots", "name TEXT"),
        ("funding", "t INTEGER"),
        ("interest", "t INTEGER"),
        ("progress", "job TEXT"),
        ("collector", "name TEXT"),
    ]:
        op.execute(f"CREATE TABLE {name}({key} PRIMARY KEY, body TEXT NOT NULL)")


def downgrade():
    op.execute("DROP VIEW candles")
    op.execute("ALTER TABLE market_candles DROP COLUMN end_ms")
    op.execute("ALTER TABLE market_candles DROP COLUMN quality")
    for table in (
        "disputed",
        "events",
        "snapshots",
        "funding",
        "interest",
        "progress",
        "collector",
    ):
        op.execute(f"DROP TABLE {table}")
