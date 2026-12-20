"""Private single-owner database. Journal entries and publications are append-only."""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.execute("CREATE TABLE strategy_config(version TEXT PRIMARY KEY,body TEXT NOT NULL)")
    op.execute(
        "CREATE TABLE strategy_candidate(id TEXT PRIMARY KEY,at INTEGER NOT NULL,body TEXT NOT NULL)"
    )
    op.execute("""CREATE TABLE strategy_ticket(id TEXT PRIMARY KEY, signal INTEGER NOT NULL UNIQUE,
              expires INTEGER NOT NULL, body TEXT NOT NULL)""")
    op.execute("CREATE INDEX ticket_expiry ON strategy_ticket(expires)")
    op.execute("""CREATE TABLE strategy_event(seq INTEGER PRIMARY KEY,ticket TEXT NOT NULL REFERENCES strategy_ticket(id),
              at INTEGER NOT NULL,state TEXT NOT NULL,note TEXT NOT NULL)""")
    op.execute("CREATE INDEX journal ON strategy_event(ticket,seq)")
    for table in ("strategy_ticket", "strategy_event", "strategy_config", "strategy_candidate"):
        for action in ("UPDATE", "DELETE"):
            op.execute(f"""CREATE TRIGGER protect_{table}_{action} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT,'immutable'); END""")
    # SQLite REPLACE otherwise bypasses delete triggers with recursive_triggers off.
    op.execute("""CREATE TRIGGER no_replace BEFORE INSERT ON strategy_ticket
        WHEN EXISTS(SELECT 1 FROM strategy_ticket WHERE id=NEW.id OR signal=NEW.signal)
        BEGIN SELECT RAISE(ABORT,'duplicate'); END""")
    op.execute("""CREATE TRIGGER no_event_replace BEFORE INSERT ON strategy_event
        WHEN EXISTS(SELECT 1 FROM strategy_event WHERE seq=NEW.seq)
        BEGIN SELECT RAISE(ABORT,'duplicate'); END""")


def downgrade():
    for table in ("strategy_event", "strategy_ticket", "strategy_candidate", "strategy_config"):
        op.execute("DROP TABLE " + table)
