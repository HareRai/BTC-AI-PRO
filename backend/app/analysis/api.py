from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request

from ..market import Invalid
from ..routes import period, service
from .service import Engine

router = APIRouter(prefix="/api/v1/analysis")
engine = Engine()


@router.get("/config")
def config():
    return engine.config()


@router.get("/health")
def health(request: Request):
    c = service(request)
    report = engine.run(c)
    return dict(
        analysis_validity=report["analysis_validity"],
        as_of=report["as_of"],
        missing=report["missing"],
        quality=c.status(),
        metrics=engine.metrics(),
        algorithm_version=report["algorithm_version"],
        config_version=report["config_version"],
    )


@router.get("/multi")
def multi(request: Request, as_of: int | None = Query(None, gt=0)):
    try:
        return engine.run(service(request), as_of=as_of)
    except Invalid as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/{section}")
def single(
    request: Request,
    section: Literal["frame", "indicators", "structure", "zones", "divergences", "regime", "chart"],
    interval: str,
    as_of: int | None = Query(None, gt=0),
):
    try:
        data = engine.run(service(request), period(interval), as_of, section == "chart")
    except Invalid as exc:
        raise HTTPException(422, str(exc)) from exc
    if section in ("frame", "chart"):
        return data
    selected = {
        "indicators": {"indicators"},
        "structure": {"market_structure"},
        "zones": {"support_zones", "resistance_zones"},
        "divergences": {"divergences"},
        "regime": {"market_regime", "trend", "volatility"},
    }
    exclude = set().union(*selected.values()) - selected[section]
    return {k: v for k, v in data.items() if k not in exclude}
