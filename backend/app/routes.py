from fastapi import APIRouter, HTTPException, Query, Request

from .analysis.config import DEFAULT
from .archive import boundary, now
from .collector import quality
from .market import STEPS, SYMBOL

router = APIRouter(prefix="/api/v1/market")


def service(request):
    c = getattr(request.app.state, "collector", None)
    if c is None:
        raise HTTPException(503, "unavailable")
    return c


def period(interval: str = Query(..., max_length=3)):
    if interval not in STEPS:
        raise HTTPException(422, "invalid_interval")
    return interval


def extra(c, i):
    x = c.forming.get(i)
    if not x or x["time"] != boundary(i, now()):
        return None
    return {**x, "freshness": quality(now() - x["updated"], 30000)}


@router.get("/overview")
def overview(request: Request):
    c = service(request)
    return dict(
        symbol=SYMBOL,
        quality=c.status(),
        **{k: c.item(k) for k in ("price", "ticker", "premiumIndex")},
        interest=interest(),
    )


@router.get("/quality")
def health(request: Request):
    return service(request).status()


@router.get("/open-interest")
def interest():
    return dict(
        data=None, state="unavailable", reason="持仓量单位尚未确认", unit=None, source="BingX REST"
    )


@router.get("/funding")
def funding(request: Request, limit: int = Query(10, ge=1, le=100)):
    c = service(request)
    return dict(
        current=c.item("premiumIndex"),
        history=c.db.read("SELECT body FROM funding ORDER BY t DESC LIMIT ?", limit),
        historical=True,
    )


@router.get("/depth")
def depth(request: Request):
    return service(request).item("depth")


@router.get("/trades")
def trades(request: Request):
    return service(request).item("trades")


@router.get("/coverage")
def coverage(request: Request, interval: str):
    return service(request).db.coverage(period(interval))


@router.get("/latest")
def latest(request: Request, interval: str):
    c = service(request)
    rows, window, _ = c.db.page(period(interval), now(), 2, version_window=DEFAULT.window)
    return dict(
        forming=extra(c, interval),
        closed=rows,
        window=window,
        data_version=window["data_version"],
        disputed=window["disputed"],
        quality=c.status(),
    )


@router.get("/klines")
def candles(
    request: Request,
    interval: str,
    before: int = Query(9000000000000, ge=1500000000000, le=9000000000000),
    limit: int = Query(120, ge=1, le=500),
):
    c = service(request)
    rows, window, cursor = c.db.page(period(interval), before, limit, version_window=DEFAULT.window)
    return dict(
        history=rows,
        forming=extra(c, interval) if before > now() else None,
        window=window,
        data_version=window["data_version"],
        gaps=window["gaps"],
        disputed=window["disputed"],
        next=cursor,
        quality=c.status(),
    )
