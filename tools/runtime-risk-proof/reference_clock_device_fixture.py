"""Large synthetic time-shifted Android timing fixture; no network or phone data."""
import json
import sys
from copy import deepcopy
from pathlib import Path
import reference_clock_check as lab
from app.market import STEPS
from reference_clock import assess_closed_only, assess

def packet_at(minute):
    # minute is the UTC minute containing the synthetic freeze at +19.05s.
    # Avoid crossing any >=5m boundary during the full REST window.
    assert minute % 60000 == 0 and (minute // 60000) % 5 != 0
    lab.BASE = minute - 60000
    p, r, e = lab.closed_only_fixture()
    assert p["wall"] == minute + 19050
    for period, pair in r.items():
        for read in pair:
            first = read["rows"][0]
            prefix = [dict(first, time=first["time"] - j * STEPS[period])
                      for j in range(102 if period == "1w" else 259, 0, -1)]
            read["rows"] = prefix + read["rows"]
    base = p["startWall"]
    extra = []
    for j in range(1918 - len(p["frames"])):
        delta = 500 + j * 35
        extra.append(dict(wall=base+delta, elapsed=p["startElapsed"]+delta,
            raw=json.dumps({"code":0,"dataType":"BTC-USDT@trade","data":[
                {"s":"BTC-USDT","p":"100","q":"1","t":str(20000+j),"T":base+delta-50}
            ]}, separators=(",",":"))))
    p["frames"].extend(extra)
    p["frames"].sort(key=lambda x:x["elapsed"])
    assert len(p["frames"]) == 1918
    result = assess_closed_only(p,r,e)
    assert result["closed_only"] and result["ws_uncertain"] == 238 and all(x["size"] == (342 if k == "1w" else 499) for k,x in result["periods"].items()), result
    assert not assess(p,r,e,full=True)["conditional_historical"]
    return dict(packet=p,periods=r,evidence=e)

def generate(now):
    start=(now+45000)//60000*60000
    if start+19050<now+45000:
        start+=60000
    items=[]
    while len(items)<3:
        if (start//60000)%5:
            items.append(packet_at(start))
        start+=60000
    return items

if __name__=="__main__":
    assert len(sys.argv)==3
    result=generate(int(sys.argv[1]))
    p=Path(sys.argv[2]);p.write_text(json.dumps(result,separators=(",",":")),encoding="utf-8")
    print("SYNTHETIC full device payload",p.stat().st_size,"captures",[x["packet"]["wall"] for x in result])
