# Stage 8 — actual reconnect-quarantine defect and repair

Previous [actual natural recovery probe](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52589714908)
FAILED at commit ede1e91a02e399c710ade6c253b5f0df38304106, job 162727745052.
The 37 original JSONL records are preserved in
`previous-natural-recovery.jsonl`, SHA-256
`d7c062c14ae11a1a12b189e7b1045c373a0987a27b617de1c7d294137fe2ef48`.

Initial live at +40.032s. First observed volume incident at +84.560s:
1m, opening 1798570260000, same WS 1.0734 at 1798570274472 to 1.0732
at 1798570274784 (312ms). Its coordinate was actually persisted. During the
900s recovery interval the adapter continued reconnecting, repeatedly
recording later natural rollbacks, including 9.7208 -> 9.7206,
3.1648 -> 2.8696 and 2.8568 -> 2.8565. At the deadline it was on session 6,
recovering with 1m pending; zero published tickets. The existing strict
gate withheld strategy publication, but complete recovery was not demonstrated.
The prior full baseline CI [backend/Android](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52589948582)
and [AI safety](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52589948508)
both passed. They do not substitute for live recovery.

The documented official market channel describes cumulative base volume and
the candle open timestamp, not an ordered intrabar update sequence:
https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-ws-market/api-reference.md#subscribe-k-line-data.
Observed arrivals do not establish exchange-internal ordering or cause.
No decrease tolerance, max-volume replacement, fabricated timestamp, or
strategy threshold change is introduced.

Repair: a rejected socket is fully closed; no new WS dialing during the
existing five-minute incident quarantine. The local monotonic clock enforces
the quiet interval in addition to the existing wall/actual-closed boundary.
On restored persistent state, the remaining cooldown is conservatively
re-established. Unknown/corrupt/blocked fences remain fail-closed; for non-1m
periods the affected candle must actually close, which could take much
longer. The serial REST scheduler still maintains independent closed-history
boundaries and its normal pacing, but avoids unnecessary forming-age refresh
while a socket is quarantined. A normal new connection does NOT clear the
fence: original independent exact-window REST pair, archive dispute protocol,
generation and persistence checks, current reconciliation and strategy/risk
gate remain mandatory. No original acquisition timeout increased.

The same natural-recovery probe now verifies no new WS session or ready
state during the quarantine, in addition to its original 15-minute recovery,
six-family new-session assessments and 60-second post-recovery criteria.
No natural fault is inconclusive; no synthetic success can satisfy this job.
The separate original strict single-session 120-minute long soak retains
its acceptance and is still outstanding.

Local: 29/29 actual Collector/Archive source synthetic session test bodies,
including nine new parameterized quiet/dial checks, passed using a minimal
fixture adapter with mock database/network. Local snapshot lacks pytest,
SQLAlchemy and full Android tooling; complete repo CI is required. No APK
or signer continuity is established. No production resources or paid API.
