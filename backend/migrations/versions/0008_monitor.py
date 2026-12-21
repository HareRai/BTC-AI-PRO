"""Monitoring journal. Existing events are history, never replay them as new alerts."""

from alembic import op

revision = "0008"
down_revision = "0007"

DDL = """
CREATE TABLE monitor_config (name TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE monitor_run (id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL, duration REAL NOT NULL, outcome TEXT NOT NULL, reason TEXT NOT NULL, quality TEXT NOT NULL);
CREATE INDEX monitor_time ON monitor_run(at);
CREATE TABLE monitor_signal (seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, at INTEGER NOT NULL, kind TEXT NOT NULL, ticket TEXT REFERENCES strategy_ticket(id), body TEXT NOT NULL);
CREATE INDEX signal_ticket ON monitor_signal(ticket);
CREATE TABLE monitor_risk (id INTEGER PRIMARY KEY, code TEXT NOT NULL, level INTEGER NOT NULL, at INTEGER NOT NULL, recovered INTEGER, ticket TEXT REFERENCES strategy_ticket(id), body TEXT NOT NULL);
CREATE UNIQUE INDEX incident_open ON monitor_risk(code) WHERE recovered IS NULL AND ticket IS NULL;
CREATE UNIQUE INDEX ticket_incident ON monitor_risk(ticket,code) WHERE recovered IS NULL AND ticket IS NOT NULL;

CREATE INDEX risk_time ON monitor_risk(at);
CREATE TABLE price_rule (id TEXT PRIMARY KEY, created INTEGER NOT NULL, body TEXT NOT NULL, enabled INTEGER NOT NULL, removed INTEGER, previous TEXT, sample INTEGER, last_fire INTEGER, revision INTEGER DEFAULT 1);
CREATE TABLE price_hit (id INTEGER PRIMARY KEY, rule TEXT NOT NULL REFERENCES price_rule(id), at INTEGER NOT NULL, value TEXT NOT NULL, body TEXT NOT NULL, UNIQUE(rule,at));
CREATE TABLE price_point (source TEXT, at INTEGER, value TEXT NOT NULL, PRIMARY KEY(source,at)) WITHOUT ROWID;
CREATE INDEX price_expiry ON price_point(at);
CREATE TABLE monitor_event (seq INTEGER PRIMARY KEY REFERENCES strategy_event(seq), settings TEXT NOT NULL);
CREATE TABLE delivery (id INTEGER PRIMARY KEY AUTOINCREMENT, identity TEXT NOT NULL UNIQUE, category TEXT NOT NULL, topic TEXT NOT NULL, title TEXT NOT NULL, level INTEGER NOT NULL, score REAL, target TEXT, created INTEGER NOT NULL, expires INTEGER NOT NULL, state TEXT NOT NULL, tries INTEGER DEFAULT 0, due INTEGER NOT NULL, reason TEXT, sent INTEGER, seen INTEGER);
CREATE INDEX delivery_due ON delivery(state,due);
CREATE INDEX delivery_topic ON delivery(topic,created);
CREATE INDEX delivery_inbox ON delivery(state,seen,id);
CREATE INDEX inbox_sent ON delivery(sent,id) WHERE state='server_sent' AND seen IS NULL;
CREATE INDEX inbox_category ON delivery(category,id) WHERE state='server_sent';
CREATE INDEX inbox_order ON delivery(id) WHERE state='server_sent';
CREATE TABLE delivery_attempt(id INTEGER PRIMARY KEY, message INTEGER NOT NULL REFERENCES delivery(id) ON DELETE CASCADE, at INTEGER NOT NULL, state TEXT NOT NULL, reason TEXT);
CREATE INDEX attempt_message ON delivery_attempt(message,id)
"""


def upgrade():
    for statement in DDL.strip().split(";"):
        op.execute(statement)
    op.execute("""CREATE TRIGGER dispatch_strategy AFTER INSERT ON strategy_event BEGIN
    INSERT INTO monitor_event VALUES(NEW.seq,coalesce((SELECT body FROM monitor_config WHERE name='preferences'),'{}'));
    END""")
    for action in ("UPDATE", "DELETE"):
        op.execute(f"""CREATE TRIGGER immutable_signal_{action} BEFORE {action} ON monitor_signal
          BEGIN SELECT RAISE(ABORT,'immutable signal'); END""")
    op.execute("""CREATE TRIGGER unique_signal BEFORE INSERT ON monitor_signal
        WHEN EXISTS(SELECT 1 FROM monitor_signal WHERE id=NEW.id OR seq=NEW.seq)
        BEGIN SELECT RAISE(ABORT,'duplicate signal'); END""")


def downgrade():
    op.execute("DROP TRIGGER dispatch_strategy")
    for table in (
        "delivery_attempt",
        "delivery",
        "monitor_event",
        "price_point",
        "price_hit",
        "price_rule",
        "monitor_risk",
        "monitor_signal",
        "monitor_run",
        "monitor_config",
    ):
        op.execute("DROP TABLE " + table)
