"""Isolated append-only AI evidence; never mutates market or strategy tables."""

from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade():
    op.execute("""CREATE TABLE ai_snapshot (
      id TEXT PRIMARY KEY, at INTEGER NOT NULL, expires INTEGER NOT NULL, body TEXT NOT NULL)""")
    op.execute("CREATE INDEX ai_snapshot_time ON ai_snapshot(at)")
    op.execute("""CREATE TRIGGER ai_snapshot_immutable BEFORE UPDATE ON ai_snapshot
      BEGIN SELECT RAISE(ABORT,'immutable AI snapshot'); END""")
    op.execute("""CREATE TABLE ai_report (
      seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
      snapshot TEXT NOT NULL REFERENCES ai_snapshot(id), at INTEGER NOT NULL,
      kind TEXT NOT NULL CHECK(kind IN ('local','mock','openai')), body TEXT NOT NULL)""")
    op.execute("CREATE INDEX ai_report_time ON ai_report(at)")
    op.execute("""CREATE TABLE ai_job (
      id TEXT PRIMARY KEY, snapshot TEXT NOT NULL REFERENCES ai_snapshot(id), at INTEGER NOT NULL,
      expires INTEGER NOT NULL, state TEXT NOT NULL CHECK(state IN ('running','complete','cancelled','failed')),
      provider TEXT NOT NULL, model TEXT, policy TEXT NOT NULL, report TEXT REFERENCES ai_report(id),
      reason TEXT, cancel INTEGER NOT NULL DEFAULT 0,
      reserve INTEGER NOT NULL DEFAULT 0, charged INTEGER NOT NULL DEFAULT 0, unknown INTEGER NOT NULL DEFAULT 0,
      input_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0,
      duration_ms INTEGER NOT NULL DEFAULT 0, sent INTEGER NOT NULL DEFAULT 0)""")
    op.execute("CREATE INDEX ai_job_meter ON ai_job(provider,at)")
    op.execute("CREATE INDEX ai_job_expiry ON ai_job(expires,state)")


def downgrade():
    op.execute("DROP TABLE ai_job")
    op.execute("DROP TABLE ai_report")
    op.execute("DROP TABLE ai_snapshot")
