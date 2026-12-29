# Real public BingX strict soak — failed, first cause identified

- Candidate `28e9126ec31d9d3d4ac31abd1fc32b4c217f4fbb`.
- [Workflow run 52578166221](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52578166221)
  / [job 162687761649](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52578166221/job/162687761649).
- The 18 JSONL records were extracted verbatim from the public runner log;
  artifact ID 18169202479. `SHA256SUMS` identifies this extracted evidence.
- Boot 1798566360030; first session parse failure 1798566389635
  (`forming_volume_regression`, 9 subscriptions).
- Fresh session 2 reached initial full readiness at 1798566430075, eight
  closed-period hashes and 9 subscriptions. All six strategy families were
  assessed. A second forming-volume regression at 1798567078652 caused
  session 3. Original strict continuous-session assertion then failed at
  1798567091075. Total elapsed ~731s, uninterrupted admitted observation
  ~649s; neither is 120 minutes. This is not a successful soak. No published
  strategy/event and no candidate. Ordinary strategy reasons were extreme
  volatility; no strategy configuration was changed.
- The failure category alone does not identify whether the prior forming
  snapshot was a WS frame or a REST fallback. The official BingX public WS
  market reference describes K-line `v` as cumulative base-asset volume and
  `T` as candle open, not a per-update sequence or receive timestamp:
  https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-ws-market/api-reference.md
  The next strict run records bounded candle period/open, prior-source,
  previous/current receipt time and normalized volumes *only on rejection*.
  It still immediately rejects every lower volume exactly as before.
- The source-extracted original parser reran 129/129 protocol/strategy
  checks and separately rejected both WS->WS and REST->WS synthetic lower
  volume, preserving the old value and recording distinct provenance.
  Full backend unit/format/type CI is pending (local pytest/SQLAlchemy not
  installed). The next actual soak will identify whether the source order
  is mixed or genuine WS->WS regression; no causal attribution is assumed.
