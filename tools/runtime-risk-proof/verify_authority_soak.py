"""Independent replay of public application response evidence and soak ledger."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from app.market import STEPS
from app.strategy.config import DEFAULT as STRATEGY
from closed_authority import ClosedAuthority
from phase8_authority_soak import DURATION, MIN_OBSERVATIONS, STEP


def rows(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def quote(q):
    assert 0 <= q["age_ms"] <= STRATEGY.freshness
    assert 0 <= q["receipt_age_ms"] <= STRATEGY.freshness
    assert 0 <= q["heartbeat_age_ms"] <= 25000
    assert q["sample_wall"]-q["trade_time"]==q["age_ms"]
    assert q["sample_wall"]-q["receipt"]==q["receipt_age_ms"]
    assert q["messages"]>0


def verify(directory):
    stream=iter(rows(directory/"raw-pages.jsonl"))
    sequence=0
    o=None
    first_end=first_elapsed=prior_elapsed=None
    observations=0
    complete=None
    boundary_count=0
    for entry in rows(directory/"rolling.jsonl"):
        event=entry["event"]
        assert entry.get("live_ready",False) is False and entry.get("publish",False) is False
        assert complete is None
        if event=="start":
            assert o is None and entry["duration_ms"]==DURATION and entry["initial_budget_ms"]==95000
            o=ClosedAuthority(entry["start_wall"],entry["start_elapsed"])
        elif event=="paired":
            assert o is not None
            pair=[]
            for _ in range(2):
                page=next(stream)
                sequence+=1
                assert page["sequence"]==sequence and page["period"]==entry["period"]
                assert sha256(page["body"].encode()).hexdigest()==page["body_sha256"]
                obj=json.loads(page["body"])
                assert type(obj["code"]) is int and obj["code"]==0
                pair.append({k:page[k] for k in ("requested","requestedElapsed","received","receivedElapsed","end")}|{"rows":obj["data"]})
            assert sequence==entry["sequence"]
            o.update(entry["period"],pair,entry["cutoff"],entry["elapsed"])
            assert o.ends[entry["period"]]==entry["end"]
        elif event=="boundary_blocked":
            boundary_count+=1
            assert entry["target"]==first_end+boundary_count*STEP
            assert entry["periods"]==o.missing(entry["target"]) and "1m" in entry["periods"]
        elif event=="observation":
            assert o is not None
            observations+=1
            assert entry["number"]==observations
            assert boundary_count==observations-1
            result=o.assess(entry["as_of"],entry["elapsed"])
            assert all(entry[k]==v for k,v in result.items())
            quote(entry["quote"])
            if first_end is None:
                first_end=entry["ends"]["1m"]
                first_elapsed=entry["elapsed"]
            assert entry["ends"]["1m"]==first_end+(observations-1)*STEP
            assert prior_elapsed is None or entry["elapsed"]>prior_elapsed
            prior_elapsed=entry["elapsed"]
        elif event=="complete":
            complete=entry
        else:
            raise AssertionError("unexpected or failed soak event "+event)
    assert complete is not None and observations==MIN_OBSERVATIONS
    assert complete["observations"]==observations and complete["http_attempts"]==sequence
    assert next(stream,None) is None
    assert complete["first_end"]==first_end and complete["last_end"]==first_end+(observations-1)*STEP
    assert complete["duration_ms"]>=DURATION
    first=last=None
    count=max_gap=max_age=0
    previous_trade=previous_messages=0
    for sample in rows(directory/"quote-monitor.jsonl"):
        quote(sample)
        assert sample["elapsed"]==sample["sample_elapsed"] and sample["utcMs"]==sample["sample_wall"]
        assert sample["trade_time"]>=previous_trade and sample["messages"]>=previous_messages
        previous_trade,previous_messages=sample["trade_time"],sample["messages"]
        if first is None:
            first=sample
        else:
            gap=sample["elapsed"]-last["elapsed"]
            assert 0<gap<=2000
            assert abs((sample["utcMs"]-first["utcMs"])-(sample["elapsed"]-first["elapsed"]))<=500
            max_gap=max(max_gap,gap)
        last=sample
        count+=1
        max_age=max(max_age,sample["age_ms"])
    final=complete["monitor"]
    assert count>=7199 and count==final["samples"]
    assert first["elapsed"]<=first_elapsed and last["elapsed"]-first["elapsed"]>=DURATION-2000
    assert first["elapsed"]==final["first_elapsed"] and last["elapsed"]==final["last_elapsed"]
    assert max_gap==final["max_gap_ms"] and max_age==final["max_age_ms"]
    assert set(o.ends)==set(STEPS)
    print(json.dumps(dict(replayed_observations=observations,verified_http_bodies=sequence,
                          quote_samples=count,elapsed_ms=complete["duration_ms"],
                          original_live_admission=False,publish=False)))


if __name__=="__main__":
    verify(Path(sys.argv[1]))
