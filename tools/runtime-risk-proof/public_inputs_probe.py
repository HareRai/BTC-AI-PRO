"""One bounded public contract/funding fingerprint probe, no live strategy."""
import json
import time
from urllib.parse import urlencode
from urllib.request import build_opener, Request
from live_public_probe import NoRedirect
from app.archive import now
from app.strategy.config import contract
from public_fields import check_fields

BASE="https://open-api.bingx.com/openApi/swap/v2/quote/"
NAMES=("contracts","premiumIndex","fundingRate")


def check():
    report={"mode":"real public host-only","publish":False,"checks":[]}
    for name in NAMES:
        started=now()
        entry={"endpoint":name}
        report["checks"].append(entry)
        try:
            params={"symbol":"BTC-USDT"}
            if name=="fundingRate":
                params["limit"]=10
            url=BASE+name+"?"+urlencode(params)
            with build_opener(NoRedirect()).open(Request(url,headers={"Accept":"application/json"}),timeout=6) as resp:
                entry["http"]=resp.status
                raw=resp.read(524289)
            entry["duration_ms"]=now()-started
            if len(raw)>524288 or entry["duration_ms"]>12000:
                raise ValueError("response bound")
            obj=json.loads(raw)
            entry["business_code"]=obj.get("code")
            if type(obj.get("code")) is not int or obj["code"]!=0:
                raise ValueError("business code")
            data=obj["data"]
            if name=="contracts":
                # The public list can contain other symbols; the original contract
                # checker selects exactly one BTC-USDT row and checks its rules.
                spec=contract(data,now())
                entry["field_check"]=all(spec.get(k) is not None for k in ("tick","step","min_value"))
                assert entry["field_check"]
            else:
                check_fields(name,data)
                entry["field_check"]=True
        except Exception as exc:
            entry["error"]=type(exc).__name__
            entry["reason"]=str(exc)[:100]
            break
        time.sleep(2.5)
    print(json.dumps(report,ensure_ascii=False))
    return int(not (len(report["checks"])==3 and all(x.get("field_check") for x in report["checks"])))


if __name__=="__main__":
    raise SystemExit(check())
