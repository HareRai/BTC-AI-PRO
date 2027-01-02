"""Independent offline replay of the two exact actual archived captures.

Usage: prior-period-isolation/raw-pages.jsonl fixed-offset/raw-pages.jsonl
Does not classify an unsuccessful online capture as successful.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys

from app.archive import Archive, boundary
from app.market import Invalid, STEPS
from closed_feed import confirmed_period
from cross_period_coherence import compare, nested_report, verified_rows


def pages(path):
    out=[]
    for line in Path(path).open():
        row=json.loads(line)
        if row["sequence"]!=len(out)+1 or sha256(row["body"].encode()).hexdigest()!=row["body_sha256"]:
            raise Invalid("actual body identity")
        body=json.loads(row["body"])
        if type(body.get("code")) is not int or body["code"]!=0:
            raise Invalid("business response")
        out.append({**row,"rows":body["data"]})
    return out


def all_eight(raw):
    if len(raw)<16 or len(raw)%2:
        raise Invalid("incomplete archive")
    records, observations, denied={},[],[]
    for i in range(0,len(raw),2):
        two=raw[i:i+2];period=two[0]["period"];at=two[-1]["received"]
        if two[1]["period"]!=period:
            raise Invalid("pair period")
        try:
            checked=confirmed_period(period,two,at)
        except Invalid as e:
            denied.append(dict(sequences=[x["sequence"] for x in two],period=period,reason=str(e)))
            # Never turn a rejected pair into a research observation.
            break
        records[period]=checked
        if set(records)==set(STEPS) and all(json.loads(records[p][-1][1])["end"]==boundary(p,at) for p in STEPS):
            result=nested_report(records,at)
            observations.append(dict(at=at,through_page=i+2,adjacent=result,
                                     examined=sum(p["examined"] for p in result),
                                     matched=sum(p["matched"] for p in result)))
    return dict(observations=observations,strict_pair_denials=denied)


def offsets(raw):
    if len(raw)!=30:
        raise Invalid("fixed offset recording")
    result=[]
    for i in range(0,30,10):
        group=raw[i:i+10];end=group[0]["end"];at=group[-1]["received"]
        one=confirmed_period("1m",group[-2:],at)
        a=verified_rows("1m",one,at)
        # The first early page is NOT independent double-read authority.
        # Individually time-eligible rows are inspected only as diagnostics.
        early=group[2]
        eligible=Archive.verified(None,"5m",early["rows"],early["requested"],early["received"])
        diagnostic=[("confirmed",json.dumps(r),early["received"]) for r in eligible]
        row=compare("1m","5m",a,verified_rows("5m",diagnostic,at))
        out=dict(close=end,early_single_page_diagnostic=row)
        for n,key in ((4,"middle_confirmed_pair"),(6,"late_confirmed_pair")):
            pair=confirmed_period("5m",group[n:n+2],at)
            out[key]=compare("1m","5m",a,verified_rows("5m",pair,at))
        result.append(out)
    return result


if __name__=="__main__":
    print(json.dumps(dict(actual_archived_replay=True,prior_capture=all_eight(pages(sys.argv[1])),
                          fixed_offsets=offsets(pages(sys.argv[2])),live_ready=False,publish=False),
                     ensure_ascii=False,indent=2))
