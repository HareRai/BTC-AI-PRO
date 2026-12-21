"""One worker per instance. Poll independently from client traffic."""

import asyncio
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from .ai.api import close_state, create_state
from .ai.api import router as ai_router
from .analysis.api import router as analysis_router
from .backtest.api import router as backtests
from .backtest.jobs import Queue
from .collector import Collector
from .market import quote
from .monitor.api import router as monitor_router
from .monitor.service import Monitor
from .routes import router
from .storage import database, record
from .strategy.api import router as strategy_router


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
        collector = Collector(engine)
        if not collector.start():
            collector.close()
            raise RuntimeError("collector already active")
        app.state.collector = collector
        app.state.strategies = Monitor(collector)
        create_state(app, engine)
        app.state.strategies.start()
        queue = Queue()
        try:
            queue.start()
            yield
        finally:
            await close_state(app)
            if queue.thread.is_alive():
                await asyncio.to_thread(queue.close)
            await asyncio.to_thread(app.state.strategies.close)
            await asyncio.to_thread(collector.close)
            engine.dispose()

    def active():
        if feed is not None:
            return live.snapshot()
        x = api.state.collector.item("price")
        if x["state"] not in ("live", "delayed"):
            raise HTTPException(503, x["state"], headers={"Cache-Control": "no-store"})
        return Ticker(**(quote(x["data"], now()) | {"received": x["received"]}))

    api = FastAPI(title="BTC AI Pro", version="0.7.0", lifespan=lifespan)

    @api.get("/health")
    def health(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return {"status": "up", "version": "0.7.0"}

    @api.get("/ready")
    def ready(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return {"status": "live", "time": active().time}

    @api.get("/api/v1/market/ticker")
    def ticker(response: Response) -> Ticker:
        response.headers["Cache-Control"] = "no-store"
        return active()

    @api.middleware("http")
    async def no_cache(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    api.include_router(router)
    api.include_router(analysis_router)
    api.include_router(strategy_router)
    api.include_router(backtests)
    api.include_router(monitor_router)
    api.include_router(ai_router)
    return api


app = create_app()
