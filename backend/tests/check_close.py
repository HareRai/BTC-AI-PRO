"""Opt-in live probe. Schedule one real request immediately before the UTC minute."""

import time

from app.archive import boundary, now
from app.audit import log
from app.collector import Collector
from app.storage import database

c = Collector(database())
try:
    assert not c.db.coverage("1m")["physical"]["count"]
    end = boundary("1m", now()) + 60000
    if end - now() < 1000:
        end += 60000
    log(target=end)
    time.sleep(max(0, (end - now() - 100) / 1000))
    c.reconcile("1m")
    events = c.db.read("SELECT body FROM events WHERE kind='crossed_close'")
    last = c.db.recent("1m", now(), 1)[0]
    log(crossings=events, last=last)
    assert events and events[0]["requested"] < end <= events[0]["received"]
    assert last["end"] == end and events[0]["received"] <= last["requested"] <= last["updated"]
    with c.db.engine.connect() as conn:
        count, bad = conn.exec_driver_sql("""SELECT count(*),sum(requested_ms<end_ms OR
            requested_ms IS NULL OR received_ms<requested_ms) FROM market_candles""").one()
    log(stored=count, invalid=bad)
    assert count and not bad
finally:
    c.close()
