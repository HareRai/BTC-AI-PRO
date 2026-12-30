"""Fixed-offset public REST close-finalization research, never admission.

No retries inside a pair, no short-circuiting later scheduled pairs based on
the results, no strategy computation. Each window ends before the next 1m
boundary under the original 95s/19-read/3.5s rules. The original collector
and its failed gates are unchanged.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time

import httpx

from app.archive import boundary, equal
from app.market import Invalid
from closed_feed import confirmed_period
from closed_authority import BUDGET, GAP, MAX_READS
from phase8_authority_soak import EvidenceReader
from phase8_quote_frame_recovery import mono, wall

COUNT = 3
WINDOW = 60000
# Actual failed 5m pair was requested at +9.001/+12.501s.
# Predetermined independent probes, never rewriting a rejected pair.
SCHEDULE = (
    ("1m", "early", 2000, 5500),
    ("5m", "early", 9000, 12500),
    ("5m", "middle", 22000, 25500),
    ("5m", "late", 36000, 39500),
    ("1m", "late", 44000, 47500),
)


def result(period, pages):
    cutoff = pages[-1]["received"]
    try:
        verified = confirmed_period(period, pages, cutoff)
    except Invalid as exc:
        return dict(valid=False, reason=str(exc)), None
    rows = [json.loads(r[1]) for r in verified]
    return dict(valid=True, rows=len(rows), last_open=rows[-1]["time"]), rows


def same(a, b):
    return bool(a and b and len(a) == len(b) and all(
        x["time"] == y["time"] and equal(x, y) for x, y in zip(a, b)))


def replay(path, count=COUNT):
    pages = []
    for line in path.open(encoding="utf-8"):
        x = json.loads(line)
        if x["sequence"] != len(pages)+1 or sha256(x["body"].encode()).hexdigest() != x["body_sha256"]:
            raise Invalid("raw replay digest/sequence")
        body = json.loads(x["body"])
        if type(body.get("code")) is not int or body["code"] != 0:
            raise Invalid("raw replay business response")
        pages.append({**x, "rows": body["data"]})
    if len(pages) != count * len(SCHEDULE) * 2:
        raise Invalid("incomplete fixed-offset recording")
    start_w, start_e = pages[0]["requested"], pages[0]["requestedElapsed"]
    last = None
    reads = []
    reports = []
    first = pages[0]["end"]
    if boundary("5m", first) != first:
        raise Invalid("target not a 5m boundary")
    for n in range(count):
        target = first + n*300000
        check = {}
        rows = {}
        for idx, (period, name, left, right) in enumerate(SCHEDULE):
            pair = pages[(n*len(SCHEDULE)+idx)*2:(n*len(SCHEDULE)+idx+1)*2]
            for p, offset in zip(pair, (left, right)):
                w,e,r,re = (p[k] for k in ("requested","requestedElapsed","received","receivedElapsed"))
                if (p["period"] != period or p["end"] != target or not target+offset <= w <= target+offset+1500
                        or not w <= r < target+WINDOW or not e <= re
                        or r-w>12000 or re-e>10000 or abs(w-start_w-e+start_e)>500
                        or abs(r-start_w-re+start_e)>500
                        or (last is not None and (w-last[0]<GAP or e-last[1]<GAP or w<=last[2] or e<last[3]))):
                    raise Invalid("fixed-offset request timing/coordinate")
                reads = [(pw,pe) for pw,pe in reads if w-pw<BUDGET or e-pe<BUDGET]
                if len(reads)>=MAX_READS:
                    raise Invalid("original rolling quota")
                reads.append((w,e))
                last=(w,e,r,re)
            key=period+"_"+name
            check[key],rows[key]=result(period,pair)
            check[key]["requested_offsets_ms"]=[p["requested"]-target for p in pair]
        reports.append(dict(target=target,pairs=check,
                            five_minute_middle_late_agree=same(rows["5m_middle"],rows["5m_late"]),
                            five_minute_early_late_agree=same(rows["5m_early"],rows["5m_late"]),
                            one_minute_early_late_agree=same(rows["1m_early"],rows["1m_late"])))
    return dict(windows=reports,raw_pages=len(pages),fixed_schedule=True,
                any_early_5m_rejection=any(not w["pairs"]["5m_early"]["valid"] for w in reports),
                all_later_5m_pairs_agree=all(w["five_minute_middle_late_agree"] for w in reports),
                live_ready=False,publish=False)


def capture(directory):
    now=wall()
    # Start on the next complete boundary, never reuse a partial window.
    first=boundary("5m",now)+300000
    with (httpx.Client(timeout=8,follow_redirects=False) as client,
          (directory/"raw-pages.jsonl").open("x",encoding="utf-8") as stream):
        reader=EvidenceReader(client,stream)
        for n in range(COUNT):
            target=first+n*300000
            delay=target-wall()
            if delay>0:
                time.sleep(delay/1000)
            if not target<=wall()<target+1000:
                raise Invalid("missed research window")
            deadline=mono()+min(BUDGET,target+WINDOW-wall())
            for period,name,left,right in SCHEDULE:
                pair=[]
                for offset in (left,right):
                    reader.wait(max(0,target+offset-wall()),deadline)
                    if wall()>target+offset+1500:
                        raise Invalid("fixed schedule request missed")
                    pair.append(reader.page(period,target,deadline))
                # Report every original independent result, including failure.
                out,_=result(period,pair)
                print(json.dumps(dict(target=target,period=period,probe=name,
                                      **out,live_ready=False,publish=False),ensure_ascii=False),flush=True)
    return replay(directory/"raw-pages.jsonl")


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--replay":
        report=replay(Path(sys.argv[2]))
    else:
        directory=Path(os.environ["SETTLEMENT_EVIDENCE"])
        directory.mkdir(parents=True,exist_ok=False)
        report=capture(directory)
        (directory/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
