import os

from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Engine


def database() -> Engine:
    return create_engine(URL.create("sqlite", database=os.getenv("BTC_DB", "btc.db")))


def record(engine: Engine, ms: int, state: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text("INSERT OR REPLACE INTO feed_health (id,observed_ms,state) VALUES (1,:ms,:state)"),
            dict(ms=ms, state=state),
        )
