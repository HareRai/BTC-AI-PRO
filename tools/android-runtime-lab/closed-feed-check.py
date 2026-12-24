"""Deterministic negative mutation tests for the same mobile adapter."""
import copy
from closed_feed import analyze, confirmed_period
from app.archive import boundary
from app.market import Invalid, STEPS

AT = 1796083237000


def fresh():
    periods = {}
    for interval, step in STEPS.items():
        end = boundary(interval, AT)
        rows = []
        for j in range(240):
            q = 100 + j / 10 + (j % 17) / 5
            rows.append({"time":end - (240-j) * step, "open": str(q), "high": str(q+1),
                         "low":str(q-1), "close":str(q), "volume":100+j%17})
        periods[interval] = [
            dict(end=end, requested=AT-8000, received=AT-7000, rows=rows),
            dict(end=end, requested=AT-4000, received=AT-3000, rows=copy.deepcopy(rows))]
    return {"at": AT, "periods": periods}


def selftest():
    base=fresh()
    view=analyze(base)
    assert len(view["periods"]) == 8 and all(p["ready"] for p in view["periods"].values()), view
    assert view["publish"] is False and view["strategy"] == "未开放"
    assert len(view["assessment"]) == 6
    assert all({x["side"] for x in row["sides"]} == {1,-1} for row in view["assessment"])
    assert not any(k in side for row in view["assessment"] for side in row["sides"]
                   for k in ("entry","stop","targets","quantity"))
    pair=copy.deepcopy(base["periods"]["1m"])
    pair[1]["rows"].append(pair[1]["rows"][-1]|{"time":pair[1]["end"]})
    kept=confirmed_period("1m",pair,AT)
    assert len(kept)==240  # a forming tail is discarded, not treated as confirmed
    checks = {
        "quote changed": lambda d: d[1]["rows"][-1].update(volume=999),
        "latest missing": lambda d: d[1]["rows"].pop(),
        "duplicate": lambda d: d[1]["rows"].append(d[1]["rows"][-1]),
        "future": lambda d: d[1]["rows"].append(d[1]["rows"][-1]|{"time":d[1]["end"]+60000}),
        "crossed close": lambda d: d[0].update(requested=d[0]["end"]-1),
        "requests overlap": lambda d: d[1].update(requested=d[0]["received"]),
        "wrong symbol": lambda d: d[1]["rows"][-1].update(symbol="ETH-USDT"),
        "absurd OHLC": lambda d: d[1]["rows"][-1].update(high=10000),
    }
    for name, mutate in checks.items():
        p=copy.deepcopy(base["periods"]["1m"])
        mutate(p)
        try:
            confirmed_period("1m",p,AT)
        except Invalid:
            pass
        else:
            raise AssertionError(name)
    # Synthetic reconstruction of the 09:20:07 device receipt. Same
    # independently read pair is valid before the close and stale after it.
    rollover=boundary("5m", AT)+STEPS["5m"]
    at=rollover+7000
    end=rollover-STEPS["5m"]
    rows=[dict(time=end-(240-j)*STEPS["5m"],open="100",high="101",
               low="99",close="100",volume="10") for j in range(240)]
    five=[dict(end=end,requested=at-16000,received=at-15000,rows=rows),
          dict(end=end,requested=at-13000,received=at-12000,rows=copy.deepcopy(rows))]
    assert len(confirmed_period("5m",five,at-11000))==240
    try:
        confirmed_period("5m",five,at)
    except Invalid as e:
        assert "收盘边界已变化" in str(e)
    else:
        raise AssertionError("5m rollover must not reuse a previously valid pair")
    late=analyze(dict(base,at=AT+60000))
    assert not late["periods"]["1m"]["ready"] and not late["publish"]
    assert late["gate"] and all(side["state"]=="未评估"
         for row in late["assessment"] for side in row["sides"])
    partial=copy.deepcopy(base)
    partial["periods"]["1m"]=[]
    partial["failures"]={"1m":"网络异常或超时"}
    hint=analyze(partial)
    assert not hint["periods"]["1m"]["ready"] and hint["gate"] and "网络异常或超时" in hint["periods"]["1m"]["reason"]
    partial["failures"]={"1m":"行情额度已用尽，主动停止读取"}
    hint=analyze(partial)
    assert not hint["periods"]["1m"]["ready"] and hint["gate"] and "行情额度已用尽，主动停止读取" in hint["periods"]["1m"]["reason"]
    partial["failures"]={"1m":"伪造成功"}
    hint=analyze(partial)
    assert not hint["periods"]["1m"]["ready"] and hint["gate"] and "伪造成功" not in hint["periods"]["1m"]["reason"]
    print(f"8 periods accepted; {len(checks)+2} invalid cases rejected; strategy publication disabled; failure hints remain fail-closed.")


if __name__=="__main__":
    selftest()
