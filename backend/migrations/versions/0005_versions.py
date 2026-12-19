"""Track changes transactionally. Publish only after a subsequent committed read."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.execute("""CREATE TABLE analysis_versions(
        id INTEGER PRIMARY KEY,i TEXT NOT NULL,t INTEGER NOT NULL,state TEXT NOT NULL,
        payload TEXT,seen INTEGER, retired INTEGER)""")
    op.execute("CREATE INDEX analysis_time ON analysis_versions(i,t,seen)")
    op.execute(
        "CREATE UNIQUE INDEX current_version ON analysis_versions(i,t) WHERE retired IS NULL"
    )
    op.execute(
        "CREATE INDEX unpublished ON analysis_versions(seen) WHERE seen IS NULL AND retired IS NULL"
    )
    op.execute(
        "INSERT INTO analysis_versions(i,t,state,payload) SELECT i,t,state,payload FROM inventory"
    )
    op.execute("CREATE TABLE analysis_dirty(i TEXT,t INTEGER,PRIMARY KEY(i,t))")
    for table, key, stamp in (("market_candles", "interval", "open_ms"), ("disputed", "i", "t")):
        for action in ("insert", "update", "delete"):
            ref = "OLD" if action == "delete" else "NEW"
            op.execute(f"""CREATE TRIGGER watch_{table}_{action} AFTER {action} ON {table}
                BEGIN
                INSERT INTO analysis_dirty VALUES ({ref}.{key},{ref}.{stamp}) ON CONFLICT DO NOTHING;
                UPDATE analysis_versions SET retired=(CAST(strftime('%s','now') AS INTEGER)*1000+CAST(substr(strftime('%f','now'),4,3) AS INTEGER))
                WHERE i={ref}.{key} AND t={ref}.{stamp} AND retired IS NULL;
                END""")


def downgrade():
    for table in ("market_candles", "disputed"):
        for action in ("insert", "update", "delete"):
            op.execute(f"DROP TRIGGER watch_{table}_{action}")
    op.execute("DROP TABLE analysis_dirty")
    op.execute("DROP TABLE analysis_versions")
