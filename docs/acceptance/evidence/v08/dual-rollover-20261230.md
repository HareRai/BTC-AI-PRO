# Dual-channel real soak failure — 2026-12-30 UTC

Run [52742844906](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52742844906), source d2b99c8342333185acd463b4e7c26604ec751865. Artifact [18238995623](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52742844906/artifacts/18238995623), ZIP SHA256 684a3a7a666b4c78fb509f0b0b5e8047a4f866af2eae81fb45d845148dd4cb83; preserved original in Library. No strategy publication.

* 14 consecutive minute decisions (11:46 through 11:59 UTC); 888 observed quote samples: 884 available and 4 blocked. Strict 120-minute availability FAILED; not a pass even if the rollover were repaired. The raw replay reached its required completion assertion and failed because the run was incomplete.
* At 12:00 UTC the original rolling ordering read 4h first (00.164/03.664 s), then 1h (22.000/25.501 s), 30m (29.002/32.502 s), 15m (36.002/39.502 s), 5m (43.002/46.502 s). The first subsequent 1m read was at 12:01:02.001, not 12:00. The actual run raised missed closed-minute decision. This is a scheduler failure; no need to weaken the 22-second measured settlement floor or to reuse earlier bars.
* Four blocked quote checkpoints (11:46:51.611, 11:49:57.579, 11:55:18.692, 12:00:30.756 UTC) contain latest equal-millisecond different-price trades. At the second checkpoint IDs arrived 789996926 before 789996925. No trustworthy exchange ordering guarantee is established merely by identifiers or arrival order. Preserve the existing ambiguity denial.
* Targeted change: only in the explicit dual mode, order due reads 1m, other unmeasured periods, measured periods, then risk refresh; the old nine-channel order is unchanged. All due inputs must still validate before a strategy decision, and all original pacing, budgets, cutoff, expiry and price-order rules remain. This ordering is a candidate fix, not proof of real availability; coincident expiry, quota or slow network can still block it. Synthetic regression checks the captured six-period boundary; no synthetic sample counts as live evidence.
* At latest pre-fix HEAD 5562f57 the main CI, AI CI and standalone runtime lab are green (52743154999, 52743155007, 52743146983). The standalone lab is not a same-signature release APK or device acceptance.
* Before another strict soak, investigate a separately documented authoritative last-price witness and its limitations, without assuming trade ID ordering, using stale fallback, or changing the original risk rule. No automatic repeat of the same failing test just to obtain a lucky quote stream. Do not publish strategy tickets or release/install artifacts as accepted until the full gates are independently verified.

## Independent additional verification

Exact local replay using the pre-fix packaged worker reproduced all 1717
step receipts, 14 preparations and 14 finalizations. All 14 completed
decisions were **withheld** by the unchanged original 1w extreme-volatility
gate (not executable tickets). All four blocked-quote samples independently
reproduced `quote_order_ambiguity`; the source prices were fresh but
uncertain, not a transport outage. No timing or order was inferred.

Additional explicitly synthetic tests execute the full dual worker through
the actual 4h-coincident boundary and a Monday UTC weekly/daily-coincident
boundary, withholding readiness until every independent current period has
been double-read and fully verified. They exercise the actual native
`RollingRestBudget` with artificial 500ms responses and recent public
request load modeled on the original failure, reproducing the old missed
minute and confirming 6-pair and 8-pair minute-first completion, within
original 3.5s spacing, 19/95s quota, settlement and reserve constraints.
They do not guarantee real network latency or a live admission result.

Review of the [official BingX swap WS reference](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-ws-market/api-reference.md#subscribe-to-latest-price-changes):
the separate last-price channel is throttled to 300ms and E is the price
update timestamp; trade T is the trade timestamp and t is an identifier.
The published field definitions do not establish a monotonic trade ID
ordering or an E-to-T mapping. Thus the independently fresh last-price
witness remains display/research-only; it cannot resolve a trade-time price
conflict under the current approved gate. A safe pause in this conflict
is not an application crash, but it is genuinely incompatible with the
existing all-quote-available strict soak. No relaxation or deployment.
