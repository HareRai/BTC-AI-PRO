"""One archived failure diagnostic. Not a runtime clock, gate or publication path.

Run with the existing pure bundled sources (see README) and the original
upgrade-evidence directory. Host/guest observations bracket ADB commands only.
Neither host PHC nor cached Android SNTP is accepted as a trusted reference.
The hypothetical coordinate views ask only if the original parser could accept
at BOTH observed host-relative endpoints IF the offset stayed within the hull
throughout the session. This assumption is NOT established by the artifact.
The original packet is always replayed unchanged and remains rejected.
"""
import datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys

from check_continuous_observation import SETTINGS
from continuous_observation import ContinuousObservation
from reference_clock import Anchor, packet_span, frame_points, ordered_rest, projected

root = Path(sys.argv[1])
src = root / "rolling-public-initial.json"
raw = src.read_bytes()
data = json.loads(raw)
packet, periods = data["packet"], data["periods"]
assert packet["admissionMode"] == "closed-dual-v1"

def jsonl(name):
    return [json.loads(line) for line in (root / name).read_text().splitlines()]

def strict(p, b):
    model = ContinuousObservation(dual=True)
    receipt = model.start(p, b, SETTINGS)
    assert receipt["publish"] is False and receipt["ready"] is False
    return dict(initial_parser_accepted=model.observation is not None,
                ready=False, publish=False, reason=receipt["reason"],
                diagnostic=receipt.get("diagnostic"))

original = strict(packet, periods)
assert original["initial_parser_accepted"] is False
assert original["diagnostic"] == "MARKET_QUOTE_FUTURE"
brackets = {}
samples = jsonl("guest-clock-evidence.jsonl")
for phase in ("pre_sync", "before", "after"):
    rows = [r for r in samples if r["phase"] == phase]
    assert len(rows) == 5
    intervals = []
    for r in rows:
        g, b, a = r["guest_ms"], r["host_before_ns"], r["host_after_ns"]
        mb, ma = r["host_mono_before_ns"], r["host_mono_after_ns"]
        assert 0 < a-b <= 3_000_000_000 and 0 < ma-mb <= 3_000_000_000  # original ADB command timeout
        assert abs((a-b)-(ma-mb)) <= 5_000_000
        lo, hi = g-a//1_000_000, g-b//1_000_000
        assert (lo, hi) == (r["guest_minus_host_lo_ms"], r["guest_minus_host_hi_ms"])
        intervals.append((lo, hi))
    lo, hi = max(x[0] for x in intervals), min(x[1] for x in intervals)
    assert lo <= hi
    brackets[phase] = [lo, hi]

rows = jsonl("os-time-preflight.jsonl")
refresh = next(r for r in rows if r["phase"] == "os-network-refresh")
assert refresh["returncode"] == 0 and refresh["stdout"].strip() == "true"
network = next(r for r in rows if r["phase"] == "network-after")["stdout"]
m = re.search(r"mTimeResult=TimeResult\{unixEpochTime=([^,]+), elapsedRealtime=([^,]+), mUncertaintyMillis=(\d+)", network)
assert m
epoch = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
dt = datetime.datetime.fromisoformat(m[1].replace("Z", "+00:00"))-epoch
network_ms = dt.days*86_400_000 + dt.seconds*1000 + dt.microseconds//1000
elapsed = re.fullmatch(r"PT(?:(\d+)M)?([\d.]+)S", m[2])
assert elapsed
net_elapsed = int((int(elapsed[1] or 0)*60 + Decimal(elapsed[2]))*1000)
coords = [(packet["startWall"], packet["startElapsed"]),
          (packet["wall"], packet["elapsed"])] + [(f["wall"],f["elapsed"]) for f in packet["frames"]]
differences = [network_ms+e-net_elapsed-w for w,e in coords]
trades = []
for f in packet["frames"]:
    if f["raw"] == "Ping":
        continue
    msg = json.loads(f["raw"])
    if msg.get("dataType") == "BTC-USDT@trade":
        trades.extend((f["wall"],r["T"]) for r in msg["data"])
assert trades
lead = [t-w for w,t in trades]
# Pre/post ADB brackets are relative observations only, not a bound over
# the entire capture. No free input parameter for an arbitrary adjustment.
lo = min(-x[1] for x in brackets.values())
hi = max(-x[0] for x in brackets.values())
a, m0, z, n = packet_span(packet)
anchor = Anchor(a, m0, n-m0, a+lo, a+hi, "UNVERIFIED OFFLINE HYPOTHESIS")
frame_points(packet, anchor)
ordered_rest(packet, periods, anchor)
endpoints = []
for index, delta in enumerate((lo, hi)):
    p, b = projected(packet, periods, anchor, index)
    assert [f["raw"] for f in p["frames"]] == [f["raw"] for f in packet["frames"]]
    for k in periods:
        for j, row in enumerate(periods[k]):
            assert b[k][j]["rows"] == row["rows"] and b[k][j]["end"] == row["end"]
    for k in packet["riskInputs"]:
        assert p["riskInputs"][k]["raw"] == packet["riskInputs"][k]["raw"]
    endpoints.append(dict(hypothetical_offset_ms=delta, **strict(p,b)))
assert src.read_bytes() == raw
result = dict(
    study_only=True, continuous_clock_bound_established=False,
    authenticated_time_reference_established=False, ready=False, publish=False,
    raw_sha256=hashlib.sha256(raw).hexdigest(), raw_frames=len(packet["frames"]),
    trade_rows=len(trades), raw_trade_lead_ms=[min(lead),statistics.median(lead),max(lead)],
    raw_latest_quote_lead_ms=max(t for w,t in trades)-packet["wall"],
    guest_minus_host_brackets_ms=brackets, stock_refresh_returned_true=True,
)
# The device-reported SNTP uncertainty is not a security proof.
result.update(
    sntp_sample_reported_uncertainty_ms=int(m[3]),
    sntp_sample_age_at_freeze_ms=packet["elapsed"]-net_elapsed,
    sntp_projected_minus_guest_wall_ms=[min(differences),statistics.median(differences),max(differences)],
    original_strict=original, conditional_relative_hull_ms=[lo,hi],
    conditional_views=endpoints,
    conditional_note="Only potential feasibility IF the host-relative hull applied throughout. No true interval authority, runtime acceptance, current strategy, or publication.",
)
print(json.dumps(result, ensure_ascii=False, indent=2))
