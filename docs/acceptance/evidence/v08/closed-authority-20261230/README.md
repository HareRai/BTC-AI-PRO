# Alternative closed-authority research, not an admission change

## Prior real witness (run 52634238644, exact 78a9236)

[Original workflow](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52634238644),
job 162879917057. Four original application JSONL lines retained, with SHA256.
The diagnostic completed; this is not a live-admission pass.

- Two fully bracketed 1m windows, 304 + 338 observed distinct public trades.
- Both REST reads for each window agreed on all five OHLCV fields.
- First window: trade-derived volume 0.2498 matched REST, other high/low/close
  matched, but open was 48146.7 vs REST 48146.8. Second window all five matched
  (volume 6.3900). Do not substitute trade-derived candles for official closed candles.
- No rollback was observed in this short run; that does not negate prior actual
  same-session faults. The last active snapshots lagged the eventual closed volumes.
  The observed K-line frames had only candle opening T, not update timestamp or sequence.
- The [BingX public WS reference](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-ws-market/api-reference.md#subscribe-k-line-data)
  documents cumulative volume, open timestamp, and trade-event time separately.
  [Historical trades](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-market/api-reference.md)
  does not currently provide effective fromId retrieval, so missing trades cannot be
  proven absent from every active bar by inverting the trade stream.

## Proposed isolated path

Keep the existing strict live path (nine channels, forming-volume quarantine,
120-minute criterion, publication and Android gates) **unchanged and not passed**.
No suppressing it, clamping volume, assuming arrival order, or calling a historical
result live. The new research program never subscribes to forming K-line channels,
and never accepts any of their values. It draws closed candles from two exact,
paced, post-close public REST responses and uses an independent timestamped
trade-only socket for a freshness witness. Both sources refer to BingX BTC-USDT
USDT perpetual, but the latter never substitutes for official OHLCV.

- Reuse original `confirmed_period`, `Engine` historical mode, `check_frames`
  and six detectors, not a fabricated live collector. Reuse original initial
  95-second limit, 3500ms request pacing, rolling 19/95s budget, dual-clock
  evidence, both exact closed reads/overlap. Renew *all* affected periods on close,
  fail on overlap revision, crossed receipt, mismatching pair or budget.
- Independently verify trade timestamp/heartbeat/receipt freshness; ambiguous
  equal-time different prices cannot be a freshness witness. No trades, candidate
  directions, levels, executable tickets, storage writes or profile accepted.
- Four successive actual observations are targeted, not the original 120-min
  nine-channel test. Any disagreement, lack of data or network failure is retained.
  Only observation counts are emitted and explicitly `live_ready=false`,
  `publish=false`. Candidate counts from the unchanged detectors (if the original
  global filter allows them) are not executable plans. No live risk/publication
  contract or Android lifecycle is claimed.
- Local synthetic checks ran against the stock pure Engine/Archive subset;
  confirmed initial eight periods/next 1m, expired previous window, overlap
  revision and pair mismatch rejection, clock/order and blocked-state attack.
  These are not real network evidence. Full actual research must be verified.
- If the diagnostic establishes reliability, evaluate more windows, an independently
  proven live trade quote and risk data, and a separate Android research candidate.
  Any replacement of core live admission or original acceptance definition needs
  explicit review; do not enable executable strategies on these observations.

## Short real research completed; next strict alternative long test

Exact `cfa7dd413e28756b6b9c2570238ae52bdda7fdc0`:
[actual closed-authority run 52635657158](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52635657158)
(job 162884650931; artifact
[18191724052](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52635657158/artifacts/18191724052),
ZIP digest f1269c548b69ca989f775132b063b849f76b24d8448f5b3d93b633aa2d9b0997).
All 20 original application records are reproduced in `short-online-original.jsonl`
with digest. The initial eight independent pairs completed in 52.809 seconds;
four complete observations had 499 rows for each of seven periods and 343
weekly rows; the single trade-only session delivered 1,251 distinct trades by
the last observation. At the four checkpoints source quote ages were
192, 281, 256, 232 ms. Three new minute boundaries were observed and blocked
until the new pair completed. Observation 1 to 4 spanned 165.368 s; this was not
continuous sampling of price freshness. All four retained the original 1w extreme
volatility global filter; **none of the six detectors was eligible to run**,
zero candidates, zero tickets, no live admission. No higher-period boundary
was crossed. [Android isolated runtime lab](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52635657024)
passed on that code, not a handset session or signed upgrade; prior full
core CI (52634245405) was cancelled, not a pass for the current head.

The new alternative-specific 120-minute test will demand 121 consecutive
confirmed observations (120 newer 1m closes), no skipped minute, exact latest
8/8 close coordinates, all simultaneously affected periods independently
refreshed, max two seconds between one-second quote samples, same single socket,
no future/stale/ambiguous quote (stricter original strategy 10 s freshness),
95 s initial acquisition, exact original global read pacing and cap,
each rolling batch bounded further by its specific minute end. Its separate
workflow replays all real REST application bodies by SHA256, actual dual-clock
receipts and the original historical engine, and verifies the quote telemetry.
Raw accepted public bodies and failure telemetry are uploaded without credentials.
This is **not** the original nine-channel continuous test or executable strategy
admission. Any failure will be retained; no publish path changed. No APK yet.
