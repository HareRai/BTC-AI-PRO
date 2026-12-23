"""Bind a recoverable client request to its existing private AI job."""

from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade():
    op.execute("""CREATE TABLE ai_request (
      id TEXT PRIMARY KEY NOT NULL,
      job TEXT NOT NULL REFERENCES ai_job(id) ON DELETE CASCADE)""")
    op.execute("CREATE INDEX ai_request_job ON ai_request(job)")


def downgrade():
    op.execute("DROP TABLE ai_request")
