# Phase 8: separate dual reconnect diagnostic (not a release acceptance)

The strict single-session run [52750833316](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52750833316)
at e567b4c2a4a39d8106523143a2374098ed7fb04b did **not** pass. Raw artifact 18247815989 ZIP SHA256:
`7c219c04189b42601de17d69ee56ccd9685f9c3d027be3ca3809d126b87a1040`.
The archived ledger contained 91 consecutive closed-minute second decisions (all
nonpublishing, market/structure changed), 5414 one-second samples over
5413.154 s, 5403 verified quote samples (4428 joint-ready, 975 quote-only),
11 quote-unavailable samples (all joint gate blocked). Last raw trade frame
2026-12-30 14:06:25.264 UTC, transport logged ConnectionClosedError at
14:06:25.308 UTC. The initiator and close code were not established.
The original replay requires completion; this prefix is not a completed
independently accepted two-hour proof.

Instead of repeatedly demanding a fault-free network, separately test two
actual, disjoint admitted live sessions, with a deliberately controlled local
socket shutdown (not a natural remote fault), original >=300 s quiet, actual
fresh 19 REST reads/eight double-read windows/new trade subscription per
session, original 95 s initial budget and 8 s decision budget, old-worker
invalidation, second decisions and raw replay. JVM checks exercise the existing
native bounded retry policy (not real phone callbacks). No old evidence,
private rehearsal ticket, publication, persistence, trading account or paid
API. The recovery diagnostic is not Android device acceptance, sustained
120-minute availability acceptance, or permission to release. The original
strict test and runtime safety/risk rules are unchanged. A new availability
acceptance definition needs separate approval; no test should hide downtime.
