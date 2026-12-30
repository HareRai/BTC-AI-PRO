"""Actual targeted 15m/30m close-settlement research, no admission.

One independently timed window per period, at distinct natural boundaries.
Same 95s/19 reads, 3.5s pace, 10s response reserve, and next-minute limit.
No retries, no strategy, no adjustment to the original strict gate.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time
import httpx

from app.archive import Archive, boundary, equal
from app.market import Invalid, STEPS
from closed_authority import BUDGET, GAP, MAX_READS
from closed_feed import confirmed_period
from cross_period_coherence import compare, verified_rows
from phase8_authority_soak import EvidenceReader
from phase8_quote_frame_recovery import mono, wall
from phase8_closed_settlement import SCHEDULE

PLAN=("15m","30m")
WINDOW=60000


def fixed_schedule(period):
    return tuple((period if name=="5m" else name, probe, a, b) for name,probe,a,b in SCHEDULE)


def confirmed(period,pair,at):
    try:
        return confirmed_period(period,pair,at),None
    except Invalid as exc:
        return None,str(exc)


def compare_page(period,page,one,at):
    eligible=Archive.verified(None,period,page["rows"],page["requested"],page["received"])
    row=[("confirmed",json.dumps(r),page["received"]) for r in eligible]
    # Individual page diagnostic ONLY: never an independent-pair claim.
    return compare("1m",period,one,verified_rows(period,row,at))


def windows(raw, plan=PLAN):
    if plan not in (PLAN, ("1h",)):
        raise Invalid("unsupported fixed diagnostic plan")
    if len(raw)!=len(plan)*10:
        raise Invalid("incomplete higher-period recording")
    first_w,first_e=raw[0]["requested"],raw[0]["requestedElapsed"]
    last=None;reads=[];reports=[]
    for n,period in enumerate(plan):
        group=raw[n*10:(n+1)*10];target=group[0]["end"]
        if boundary(period,target)!=target or (last and target!=boundary(period,last[2])+STEPS[period]):
            raise Invalid("missing distinct natural boundary")
        at=group[-1]["received"]
        pairs={}
        rows={}
        for j,(name,probe,a,b) in enumerate(fixed_schedule(period)):
            pair=group[2*j:2*j+2]
            for x,offset in zip(pair,(a,b)):
                w,e,r,re=(x[k] for k in ("requested","requestedElapsed","received","receivedElapsed"))
                if (x["period"]!=name or x["end"]!=target or not target+offset<=w<=target+offset+1500
                        or not w<=r<target+WINDOW or not e<=re or r-w>12000 or re-e>10000
                        or abs(w-first_w-e+first_e)>500 or abs(r-first_w-re+first_e)>500
                        or (last and (w-last[0]<GAP or e-last[1]<GAP or w<=last[2] or e<last[3]))):
                    raise Invalid("higher offset timing")
                reads=[(pw,pe) for pw,pe in reads if w-pw<BUDGET or e-pe<BUDGET]
                if len(reads)>=MAX_READS:
                    raise Invalid("original sliding cap")
                reads.append((w,e));last=(w,e,r,re)
            key=name+"_"+probe
            checked,reason=confirmed(name,pair,at)
            rows[key]=checked
            pairs[key]=dict(valid=checked is not None,reason=reason,
                            requested_after_close_ms=[x["requested"]-target for x in pair])
        one_early,one_late=rows["1m_early"],rows["1m_late"]
        one_ok=(one_early is not None and one_late is not None and len(one_early)==len(one_late)
                and all(json.loads(a[1])["time"]==json.loads(b[1])["time"] and equal(json.loads(a[1]),json.loads(b[1]))
                        for a,b in zip(one_early,one_late)))
        middle,late=rows[period+"_middle"],rows[period+"_late"]
        later_ok=(middle is not None and late is not None and len(middle)==len(late)
                  and all(json.loads(a[1])["time"]==json.loads(b[1])["time"] and equal(json.loads(a[1]),json.loads(b[1]))
                          for a,b in zip(middle,late)))
        cross={}
        if one_ok:
            low=verified_rows("1m",one_late,at)
            cross["early_first_page_diagnostic"]=compare_page(period,group[2],low,at)
            cross["early_second_page_diagnostic"]=compare_page(period,group[3],low,at)
            for probe,r in (("middle",middle),("late",late)):
                if r is not None:cross[probe+"_confirmed_pair"]=compare("1m",period,low,verified_rows(period,r,at))
        # Later outcome needs both independent pairs, same rows, and exact
        # overlap with the independently confirmed 1m windows.
        stable=(later_ok and one_ok and all(k in cross and not cross[k]["conflicts"]
                                         for k in ("middle_confirmed_pair","late_confirmed_pair")))
        reports.append(dict(period=period,close=target,pairs=pairs,one_minute_agrees=one_ok,
                            later_pairs_agree=later_ok,cross_period=cross,observed_later_stable=stable))
    return dict(windows=reports,raw_pages=len(raw),fixed_schedule=True,
                all_later_stable=all(x["observed_later_stable"] for x in reports),
                live_ready=False,publish=False)


def replay(path, plan=PLAN):
    raw=[]
    for line in path.open(encoding="utf-8"):
        r=json.loads(line)
        if r["sequence"]!=len(raw)+1 or sha256(r["body"].encode()).hexdigest()!=r["body_sha256"]:
            raise Invalid("higher raw digest")
        body=json.loads(r["body"])
        if type(body.get("code")) is not int or body["code"]!=0:
            raise Invalid("higher raw business response")
        raw.append({**r,"rows":body["data"]})
    return windows(raw, plan)


def capture(directory, plan=PLAN):
    if plan not in (PLAN, ("1h",)):
        raise Invalid("unsupported fixed diagnostic plan")
    with (httpx.Client(timeout=8,follow_redirects=False) as client,
          (directory/"raw-pages.jsonl").open("x",encoding="utf-8") as out):
        reader=EvidenceReader(client,out)
        for period in plan:
            now=wall();target=boundary(period,now)+STEPS[period]
            print(json.dumps(dict(event="waiting",period=period,target=target,live_ready=False,publish=False)),flush=True)
            delay=target-wall()
            if delay>0:
                time.sleep(delay/1000)
            if not target<=wall()<target+1000:
                raise Invalid("missed natural higher boundary")
            deadline=mono()+min(BUDGET,target+WINDOW-wall())
            for name,probe,a,b in fixed_schedule(period):
                pair=[]
                for offset in (a,b):
                    reader.wait(max(0,target+offset-wall()),deadline)
                    if wall()>target+offset+1500:
                        raise Invalid("higher request schedule missed")
                    pair.append(reader.page(name,target,deadline))
                ok,reason=confirmed(name,pair,pair[-1]["received"])
                print(json.dumps(dict(period=name,probe=probe,target=target,
                                      valid=ok is not None,reason=reason,live_ready=False,publish=False),
                                 ensure_ascii=False),flush=True)
    return replay(directory/"raw-pages.jsonl", plan)


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--replay":
        report=replay(Path(sys.argv[2]))
    else:
        path=Path(os.environ["HIGHER_SETTLEMENT_EVIDENCE"])
        path.mkdir(parents=True,exist_ok=False)
        report=capture(path)
        (path/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
