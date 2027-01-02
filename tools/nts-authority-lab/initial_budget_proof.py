"""Nonpublishing arithmetic witness, not a market gate or a quota change.

All 19 market attempts must start and complete in the same original 95 s
capture. At the last market start the open-left 95 s rolling quota is full.
A time-reference request started before this window can finish at most CALL
milliseconds after its start; even this optimistically late anchor is stale.
After the final market start, no slot opens before the initial deadline.
This proof gives shared-quota feasibility a stronger optimistic assumption:
one reference request is enough, zero scheduling overhead, no rate limits.
"""
from dataclasses import dataclass, asdict
import json
from interval_study import MAX_AGE, WINDOW, CAP, GAP

CALL = 8000  # reference coordinates require duration strictly < 8000 ms

@dataclass(frozen=True)
class Result:
    initial_deadline_ms: int
    required_market_reads: int
    sliding_cap: int
    reference_max_age_ms: int
    max_reference_duration_ms: int
    latest_prior_reference_age_lower_bound_ms: int
    minimum_market_start_span_ms: int
    shared_reference_infeasible: bool
    ready: bool = False
    publish: bool = False


def prove(*, deadline=WINDOW, reads=19, cap=CAP, window=WINDOW,
          max_age=MAX_AGE, call=CALL, gap=GAP):
    if not all(type(x) is int and x > 0 for x in (deadline,reads,cap,window,max_age,call,gap)):
        raise ValueError('positive integer constants required')
    # With a full quota and deadline <= window, every market attempt is in
    # the quota at the final start; any earlier time attempt must be outside
    # that window. Later time attempts cannot enter until the oldest market
    # start ages out, at or after the initial deadline. If the necessary
    # inequality is not met we do not claim feasibility: proof is inconclusive.
    lower = window-call
    impossible = (deadline <= window and reads == cap and lower > max_age)
    return Result(deadline,reads,cap,max_age,call,lower,(reads-1)*gap,
                  impossible)

if __name__=='__main__':
    r=prove()
    print(json.dumps({**asdict(r), 'kind':'nonpublishing-arithmetic-proof',
          'claim':'infeasible even with one reference' if r.shared_reference_infeasible else 'inconclusive, not proof of feasibility'},indent=2))
    if not r.shared_reference_infeasible: raise SystemExit(1)
