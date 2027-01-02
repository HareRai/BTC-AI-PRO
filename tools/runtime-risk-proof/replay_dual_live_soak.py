"""Rebuild every core admission result from raw original WS and REST evidence."""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import sys

from app.archive import boundary
from app.market import Invalid, STEPS
from check_continuous_observation import SETTINGS
from continuous_observation import ContinuousObservation
from phase8_dual_live_soak import DURATION, MIN_OBSERVATIONS, public_result, quote_ok
from phase8_quote_frame_recovery import decode


def lines(path):
    with path.open(encoding="utf8") as f:
        for line in f:
            yield json.loads(line)


def replay(folder):
    rolling=ContinuousObservation(dual=True)
    wires=iter(lines(folder/"wire.jsonl"))
    reads=iter(lines(folder/"rest.jsonl"))
    next_seq=1
    last_read=None
    quota=deque()
    minutes=[]
    first=last_sample=None
    count=blocked=0
    bad_since=None
    last=None
    complete=False
    prefix_packet=None

    def packet_frames(p):
        for f in p["frames"]:
            raw=next(wires)
            assert raw["event"]=="frame"
            assert (f["wall"],f["elapsed"],f["raw"])==(raw["wall"],raw["elapsed"],decode(raw["frame"]))

    def page(name,p,end):
        nonlocal next_seq,last_read
        r=next(reads)
        assert r["event"]=="read" and r["name"]==name and r["sequence"]==next_seq and r["end"]==end
        next_seq+=1
        assert r["status"]==200 and sha256(r["body"].encode("utf8")).hexdigest()==r["sha256"]
        assert all(r[k]==p[k] for k in ("requested","received","requestedElapsed","receivedElapsed"))
        raw=json.loads(r["body"])
        assert raw["code"]==0 and type(raw["code"]) is int
        assert (raw==p["raw"] if end is None else raw["data"]==p["rows"])
        w,e=r["requested"],r["requestedElapsed"]
        if last_read:
            assert w-last_read[0]>=3500 and e-last_read[1]>=3500
        while quota and w-quota[0][0]>=95000 and e-quota[0][1]>=95000:
            quota.popleft()
        assert len(quota)<19
        quota.append((w,e))
        last_read=w,e

    for row in lines(folder/"checkpoints.jsonl"):
        assert not complete
        event=row["event"]
        if event=="prefix":
            assert prefix_packet is None
            prefix_packet=row["packet"]
            from live_replay import check_live_prefix
            assert check_live_prefix(row["packet"])==row["result"] and row["result"]["prefix_ok"]
        elif event=="initial":
            p=row["packet"]
            assert prefix_packet is not None
            assert all(p[k]==prefix_packet[k] for k in ("session","startWall","startElapsed","admissionMode"))
            assert prefix_packet["wall"]<=p["wall"] and prefix_packet["elapsed"]<=p["elapsed"]
            assert p["frames"][:len(prefix_packet["frames"])]==prefix_packet["frames"]
            packet_frames(p)
            for name in reversed(tuple(STEPS)):
                if name=="1m":
                    for key in ("contracts","premiumIndex","fundingRate"):
                        page(key,p["riskInputs"][key],None)
                for item in row["periods"][name]:
                    page(name,item,item["end"])
            actual=rolling.start(p,row["periods"],SETTINGS)
            assert rolling.observation is not None
            assert public_result(actual)==row["result"]
        elif event=="step":
            p=row["packet"]
            packet_frames(p)
            for update in p["updates"]:
                name=update["name"]
                if update["kind"]=="period":
                    for item in update["pair"]:
                        page(name,item,item["end"])
                else:
                    page(name,update["value"],None)
            at=row["observed"]
            actual=rolling.step(p,at)
            assert rolling.observation is not None
            assert public_result(actual)==row["result"]
            last=(p,at,actual)
        elif event=="prepare":
            assert public_result(rolling.prepare_private(row["observed"]))==row["result"]
        elif event=="finalize":
            result=rolling.finalize_private(row["observed"])
            assert public_result(result)==row["result"] and "independent_candidate" in result
            assert last[0]["wall"]==row["based_on"]
            minute=boundary("1m",last[1])
            if minutes:
                assert minute==minutes[-1]+60000
            else:
                first=last[0]["elapsed"]
            minutes.append(minute)
        elif event=="sample":
            elapsed=last[0]["elapsed"]
            assert (elapsed,last[1])==(row["elapsed"],row["observed"])
            assert first is not None and elapsed>=first+count*1000
            assert last_sample is None or 0<elapsed-last_sample<=2000
            q=quote_ok(rolling,last[1])
            assert row["quote_ready"]==q and row["market_ready"]==last[2]["ready"]
            assert row["publish"] is False
            count+=1
            last_sample=elapsed
            if not q:
                assert not last[2]["ready"]
                blocked+=1
                bad_since=elapsed if bad_since is None else bad_since
                assert elapsed-bad_since<10000
            elif bad_since is not None:
                assert elapsed-bad_since<=10000
                bad_since=None
        elif event=="complete":
            assert first is not None and len(minutes)>=MIN_OBSERVATIONS
            assert last[0]["elapsed"]-first>=DURATION and count>=7199 and bad_since is None
            assert last[0]["elapsed"]-first==row["duration_ms"]
            assert 0<=last[0]["elapsed"]-last_sample<=2000
            assert last[2]["ready"] and quote_ok(rolling,last[1])
            assert row["decisions"]==len(minutes) and row["quote_samples"]==count
            assert row["blocked_quote_samples"]==blocked
            assert row["strict_all_quotes_available"]==(blocked==0)
            assert row["publish"] is False
            complete=True
        else:
            raise Invalid("unknown checkpoint evidence")
    assert complete
    # At shutdown a bounded suffix of raw frames may arrive after the final
    # snapshot. None may predate its cutoff, and no wire fault can be hidden.
    for raw in wires:
        assert raw["event"]=="frame" and raw["elapsed"]>=last[0]["elapsed"]
        decode(raw["frame"])
    assert next(reads,None) is None
    return dict(complete=True,duration_ms=last[0]["elapsed"]-first,decisions=len(minutes),
                samples=count,blocked=blocked,strict_pass=blocked==0,publish=False)


if __name__=="__main__":
    result=replay(Path(sys.argv[1]))
    print(json.dumps(result),flush=True)
    if not result["strict_pass"]:
        raise SystemExit("strict availability failed; no release")
