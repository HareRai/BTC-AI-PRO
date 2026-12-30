# Alternative soak failed: distinguish transport failure from price ambiguity

Exact `135c38d3b170083ba40d193fb2b2632c249aa81f`:
[alternative soak 52638486345](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52638486345),
job 162894060886, [original artifact 18194816190](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52638486345/artifacts/18194816190).
Downloaded exact archive digest fee6488e6b67a12d99ed4ef6fece42bee2596491f58c1ba6d0f4820c2f6e49f9 matches Actions.
All internal SHA256 entries verified. The original archive includes
16 actual public REST response bodies (only code/msg/data and OHLCV/open-time),
26 successive one-second quote samples, and 11 ledger records. No credentials,
account, risk profile or executable order data.

- Initial eight closed pairs, same observation, no missing period. One historical
  observation completed; original 1w extreme-volatility gate blocked strategies.
- 26 valid quote samples spanned 24.999 s; maximum source age 381 ms, maximum
  sample spacing 1001 ms. Last checkpoint recorded 532 distinct trade messages,
  age 203 ms, heartbeat age 2043 ms.
- Monitor then failed with the combined reason `quote connection/ambiguity`.
  The failed sample itself was not captured, so **neither network failure nor
  same-timestamp different-price ambiguity can yet be asserted as the root**.
  This is a failing research soak, not a successful 120-minute acceptance.
  Original nine-channel strict failure remains unchanged.
- [Full CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52638492427),
  [AI safety](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52638492454)
  and [isolated Android runtime lab](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52638486109)
  succeeded for this exact commit, but cannot override the real soak failure.

Next diagnostic: separate two real public subscriptions BTC-USDT@trade and
BTC-USDT@lastPrice in one bounded five-minute socket, capture same-T conflicting
trade prices and same-E conflicting update prices, distinguish transport,
identity, timestamp and heartbeat errors, and record both freshness states.
The [BingX swap WS reference](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-ws-market/api-reference.md#subscribe-to-latest-price-changes)
describes the lastPrice event E as a price-update timestamp, independent of trade T.
Never treat a matching price or receipt order as evidence for a specific last
trade. The diagnostic only describes intersections and reports all faults;
it is not a replacement for executable strategy admission, does not run one,
does not relax the previous quote/volume gates and does not trigger another
120-minute soak without a confirmed cause. No fees or account access.


## Actual two-channel diagnosis, 2026-12-30

[Run 52650215800](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52650215800), job 162933389021, exact commit `0e26aff8aa48435b1a20de13d1a87a324c0e866d`, completed successfully as a **diagnostic only**. [Original Actions archive](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52650215800/artifacts/18199631165), reported ZIP SHA256 `1dc222ec6f2a294d799155af4ca50c14d5226a090a8abadd5b741a5a0edef2d1`. The 311 application JSON records below were extracted verbatim from the actual job log (not the ZIP, not raw WebSocket frames). [JSONL](diagnostic-job-events.jsonl) and [independent sample audit](diagnostic-sample-audit.json) retain all records and derived metrics.

- 299 consecutive numbered samples across 297.980 s, total wall span 300.402 s, maximum sample spacing 1228 ms; two acknowledged channels throughout, 59 heartbeats, 1710 distinct trade IDs and 1433 latest-price updates.
- Ten same-trade-timestamp distinct-price events. Sample 243 had three prices at the same trade timestamp (48055.0, 48054.6, 48053.9); the trade witness was unavailable while lastPrice remained fresh. Maximum sampled trade age 619 ms, lastPrice update age 658 ms. No transport exception in this five-minute diagnostic; 1 trade unavailable sample, 0 latestPrice unavailable samples. Exactly 144 price-set intersections, not proof of event order.
- This **reproduces real ambiguity under healthy transport** and shows why the old strict witness can reject a valid stream; it does not establish the missing failed sample from run 52638486345. Neither numeric ID order nor arrival order is documented as matching-engine sequence.
- Official [trade fields](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-ws-market/api-reference.md#subscribe-the-latest-trade-detail) distinguish string trade ID t and timestamp T; [latest-price fields](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-ws-market/api-reference.md#subscribe-to-latest-price-changes) describe a throttled latest-price update with E (not a trade execution timestamp). Do not replace T with E, or infer an ordering from price agreement.
- Latest exact commit's [core CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52650221694), [AI safety CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52650221697) and [runtime lab](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52650215775) succeeded. Core CI only compiles ARM64 debug without artifact; runtime-lab artifact 18197989293 is a standalone laboratory package com.btcaipro.tradequotelab, 0.5-lab/versionCode 1, newly generated temporary signing key. It is not a verified upgrade of the user's installed preview, not production, and not a deliverable for live strategy.
- Next research: capture the underlying public trade and lastPrice application frames with receive wall/monotonic clocks, sample checkpoints and exact session boundaries; independently replay them to test timestamp conflict and recovery and distinguish an actual transport exception. This is a bounded diagnostic, not another blind 120-minute strict retry. Any future direct-price/closed-authority candidate is a separate non-publication research path and requires independent acceptance and explicit authorization before publication. Original nine-channel and alternative strict results, risk controls, fees and admission remain unchanged.

