"""Historical work queue. Only committed runs are visible to report readers."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.execute("""CREATE TABLE backtest_run(
        id TEXT PRIMARY KEY, signature TEXT NOT NULL, data_version TEXT NOT NULL,
        commit_sha TEXT NOT NULL, config TEXT NOT NULL, state TEXT NOT NULL,
        created INTEGER NOT NULL, started INTEGER, finished INTEGER, progress TEXT,
        error TEXT, report TEXT, checksum TEXT,
        CHECK (state!='已完成' OR (report IS NOT NULL AND checksum IS NOT NULL))
    )""")
    op.execute("CREATE INDEX bt_recent ON backtest_run(created DESC,id)")
    op.execute("CREATE UNIQUE INDEX bt_dedup ON backtest_run(signature) WHERE finished IS NULL")
    op.execute("""CREATE TABLE backtest_row(
        run_id TEXT NOT NULL REFERENCES backtest_run(id) ON DELETE CASCADE,
        kind TEXT NOT NULL, seq INTEGER NOT NULL, at INTEGER NOT NULL,
        name TEXT, side INTEGER, body TEXT NOT NULL, PRIMARY KEY(run_id,kind,seq)
    ) WITHOUT ROWID""")
    op.execute("CREATE INDEX bt_trade ON backtest_row(run_id,kind,name,side,at)")


def downgrade():
    op.execute("DROP TABLE backtest_row")
    op.execute("DROP TABLE backtest_run")
