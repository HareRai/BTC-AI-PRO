"""Online acceptance. Use a dedicated migrated empty database, never the service DB."""

import time

import httpx
from fastapi.testclient import TestClient

from app.archive import boundary, equal, now
from app.audit import log
from app.collector import Collector
from app.main import Feed, create_app
from app.market import BASE, STEPS, SYMBOL, bars
from app.storage import database


def compare():
    engine = database()
    c = Collector(engine)
    app = create_app(Feed())
    app.state.collector = c
    with TestClient(app) as client:
        for i, step in STEPS.items():
            end = boundary(i, now()) - step
            start = end - step * (502 if i == "1m" else 12)
            report = c.db.download(c.rest, i, start, end)
            assert not report["gaps"]
            assert c.db.download(c.rest, i, start, end) == report
            path = f"/api/v1/market/klines?interval={i}&limit=6"
            first = client.get(path).json()
            second = client.get(path + "&before=" + str(first["next"])).json()
            saved = second["history"] + first["history"]
            official = bars(
                c.rest.get(
                    "klines", interval=i, startTime=end - step * 12, endTime=end - 1, limit=12
                ),
                i,
                now(),
            )
            assert len(saved) == len(official) == 12
            assert all(
                a["closed"] and a["time"] == b["time"] and equal(a, b)
                for a, b in zip(saved, official, strict=True)
            )
            log(**report, matched=len(saved), apiPages=2)
    c.close()
    engine.dispose()


def interest():
    with httpx.Client(timeout=12) as client:
        for v in ("v2", "v3"):
            r = client.get(BASE + v + "/quote/openInterest", params={"symbol": SYMBOL})
            obj = r.json()
            data = obj.get("data") or {}
            if isinstance(data, list):
                data = next((item for item in data if item.get("symbol") == SYMBOL), {})
            log(
                version=v,
                status=r.status_code,
                code=obj.get("code"),
                fields=sorted(data),
                symbol=data.get("symbol"),
                sampleTime=data.get("time"),
                unit=data.get("unit"),
                raw=data.get("openInterest"),
            )
            time.sleep(4)


if __name__ == "__main__":
    interest()
    compare()
