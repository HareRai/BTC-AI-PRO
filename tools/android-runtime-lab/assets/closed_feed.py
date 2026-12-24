"""Experimental read-only K-line adapter. Never publishes a strategy."""
import json
from types import SimpleNamespace

from app.archive import Archive, boundary, equal
from app.market import Invalid, STEPS
from app.strategy.config import DEFAULT as STRATEGY, NAMES
from app.strategy.signals import check_frames, detect
import app.analysis.service as svc

SOURCE = "BingX REST"
MIN_ROWS = 200
MAX_ROWS = 500
READ_FAILURES = frozenset({"网络异常或超时", "行情接口限流，已暂停读取", "行情额度已用尽，主动停止读取", "行情HTTP响应异常",
                           "行情响应异常", "收盘边界已变化", "读取时间上限", "读取已取消"})


def confirmed_period(period, pair, cutoff):
    if not isinstance(pair, list) or len(pair) != 2:
        raise Invalid("缺少双次观察")
    first, second = pair
    previous_received = 0
    end = boundary(period, cutoff)
    all_rows = []
    for page in (first, second):
        requested, received = page["requested"], page["received"]
        if (type(requested) is not int or type(received) is not int
            or not previous_received < requested <= received <= cutoff
            or received - requested > 12000 or cutoff - requested > 120000
            or page.get("end") != end or boundary(period, requested) != end
            or boundary(period, received) != end):
            raise Invalid("收盘边界已变化或请求时间无效")
        rows = page["rows"]
        if not isinstance(rows, list) or not MIN_ROWS <= len(rows) <= MAX_ROWS:
            raise Invalid("K 线数量不足或异常")
        verified = Archive.verified(None, period, rows, requested, received)
        # BingX can include the forming candle even with an explicit endTime.
        # Accept only one such tail, and never copy it into confirmed history.
        forming = sum(r.get("time") == end for r in rows)
        if (forming > 1 or len(verified) < MIN_ROWS or len(verified) != len(rows) - forming
            or verified[-1]["end"] != end
            or verified[0]["time"] != end - len(verified) * STEPS[period]):
            raise Invalid("未收盘、重复、缺口或最新 K 线未确认")
        previous_received = received
        all_rows.append(verified)
    before, after = all_rows
    if (len(before) != len(after)
        or any(a["time"] != b["time"] or not equal(a, b) for a, b in zip(before, after))):
        raise Invalid("两次 K 线数据不一致")
    return [("confirmed", json.dumps(r, allow_nan=False), second["received"]) for r in after]


def analyze(payload):
    at, pairs = payload["at"], payload["periods"]
    if type(at) is not int or at < 1_500_000_000_000 or not isinstance(pairs, dict):
        raise Invalid("时间或行情结构无效")
    failures = payload.get("failures")
    if not isinstance(failures, dict):
        failures = {}
    records = {}
    reasons = {}
    for period in STEPS:
        try:
            records[period] = confirmed_period(period, pairs.get(period), at)
        except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
            records[period] = []
            reason = str(exc) if isinstance(exc, Invalid) else "行情结构异常"
            hint = failures.get(period)
            if reason == "缺少双次观察" and isinstance(hint, str) and hint in READ_FAILURES:
                reason += " · " + hint
            reasons[period] = reason
    previous = svc.capture
    try:
        svc.capture = lambda *_: (at, at, records)
        view = svc.Engine().run(SimpleNamespace(db=SimpleNamespace(engine=None)), as_of=at, plot=True)
    finally:
        svc.capture = previous
    # This is REST-only closed-bar observation, not a live WS collector snapshot.
    # Do not relabel the original engine's historical mode or call live publication.
    gate = check_frames(view, at, STRATEGY, "历史观察", "历史", svc.DEFAULT.version)
    trace = {}
    found = [] if gate else detect(view, STRATEGY, trace)
    assessment = []
    for name in NAMES:
        sides = []
        for side in (1,-1):
            if gate:
                sides.append({"side":side,"state":"未评估","reason":gate})
                continue
            s = next((x for x in found if x["name"]==name and x["side"]==side),None)
            if s:
                sides.append({"side":side,"state":"候选" if s["confirmed"] else "未确认",
                              "reason":"收盘条件候选，未完成实时风控" if s["confirmed"] else s["condition"]})
                continue
            refusal=trace.get(name,{}).get(side)
            sides.append({"side":side,"state":"拒绝" if refusal else "未评估",
                          "reason":refusal["reason"] if refusal else "没有对应评估证据"})
        assessment.append({"name":name,"sides":sides})
    result = {}
    for period, frame in view["frames"].items():
        trend = frame.get("trend") or {}
        indicator = frame.get("indicators") or {}
        ready = bool(frame["analysis_validity"]) and period not in reasons
        result[period] = {
            "ready": ready, "size": len(records[period]),
            "close_time": frame.get("latest_confirmed_candle_time") if ready else None,
            "trend": trend.get("direction") if ready else None,
            "rsi": indicator.get("rsi") if ready else None,
            "reason": None if ready else reasons.get(period, "指标数据不足"),
        }
    return {"source": SOURCE, "as_of": at, "expires": boundary("1m", at) + STEPS["1m"],
            "periods": result, "assessment": assessment, "gate": gate,
            "strategy": "未开放", "publish": False}
