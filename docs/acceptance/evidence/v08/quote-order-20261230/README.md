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
