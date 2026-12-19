"""One worker per instance. Poll independently from client traffic."""

import asyncio
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from .market import Market, quote
from .storage import database, record


def now() -> int:
    return time.time_ns() // 1_000_000


class Ticker(BaseModel):
    symbol: str
    source: str
    price: str
    time: int
    received: int


class Feed:
    def __init__(self):
        self.latest: Ticker | None = None
        self.state = "starting"

    def snapshot(self) -> Ticker:
        sample = self.latest
        if sample is None:
            raise HTTPException(503, self.state, headers={"Cache-Control": "no-store"})
        if not -5000 <= now() - sample.time <= 15000:
            raise HTTPException(503, "stale", headers={"Cache-Control": "no-store"})
        return sample

    def poll(self, market, engine):
        try:
            sample = Ticker(**quote(market.get("price"), now()))
            state = "live"
        except (ValueError, httpx.HTTPError):
            sample = None
            state = "unavailable"
        try:
            record(engine, now(), state)
        except SQLAlchemyError:
            sample = None
            state = "storage"
        self.latest = sample
        self.state = state


def create_app(feed: Feed | None = None) -> FastAPI:
    live = feed or Feed()

    @asynccontextmanager
    async def lifespan(app):
        if feed is not None:
            yield
            return
        engine = database()
        stop = asyncio.Event()
        with httpx.Client(timeout=6) as client:
            market = Market(client)

            async def monitor():
                while not stop.is_set():
                    await asyncio.to_thread(live.poll, market, engine)
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=5 if live.latest else 15)
                    except TimeoutError:
                        pass

            task = asyncio.create_task(monitor())
            try:
                yield
            finally:
                stop.set()
                await task
                engine.dispose()

    api = FastAPI(title="BTC AI Pro", version="0.1.0", lifespan=lifespan)

    @api.get("/health")
    def health(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return {"status": "up", "version": "0.1.0"}

    @api.get("/ready")
    def ready(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return {"status": "live", "time": live.snapshot().time}

    @api.get("/api/v1/market/ticker")
    def ticker(response: Response) -> Ticker:
        response.headers["Cache-Control"] = "no-store"
        return live.snapshot()

    return api


app = create_app()
