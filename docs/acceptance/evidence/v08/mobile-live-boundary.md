# Mobile foreground capture: higher-period close boundary
Baseline: 7975584a944fe3066d5c87488aed000933813542. Device operator reported on 2026-12-24 JST that the result was visible. The terminal receipt at 09:20:07 displayed "5m 收盘双次核验失败"; no actual strategy was released. Device raw REST pages were not exported. The screenshot is not published.
 
## Diagnosis and change
The 5m second REST read precedes three public metadata reads and two final 1m reads, at least five intervals of 2500 ms. With the 09:20:07 receipt, a previous 5m close is a concrete explanation for the fail-closed result. The original verifier requires the end boundary of both independently read pages to match the capture boundary. A simulated pair from before 09:20 verifies before the boundary and is rejected at 09:20:07. The raw device cause is not independently recoverable.
 
Before opening the foreground WS, wait if the remaining 5m window is <=95 seconds or within the first 2 seconds after close. All higher timeframe boundaries are aligned to 5m. Wait is bounded to 97 seconds (+500ms scheduling tolerance), cancellable and detects a wall-clock jump; no acquisition requests occur during the wait. The original 95-second acquisition deadline begins at actual acquisition start; the 60-second cooldown is counted from the actual start. The one-minute pair retry, pacing, limit stops, same-session and final boundary verification are unchanged. A stale close receives a specific rejection reason. No risk thresholds, closed-bar parsing, publication, original native ticker, dependencies, or production services change.
 
## Local validation
- `bash tools/android-runtime-lab/verify-closed-pair.sh`: prior tests retained; boundary delay, cancellation, wall-clock jump and 2190 sampled start positions passed.
- `LAB_CHROME=/tmp/chromium bash apps/mobile/scripts/verify-local-analysis.sh` (generated assets and five pinned wheels): independent closed feed tests, raw recording mutations including old 5m close, valid recording, same-run result receipts, small viewport, private two-stage worker checks all passed. These are deterministic/simulated host/browser tests, not a real-device admission pass.
- No real OpenAI, no trading, no purchase. Actual live full admission and publication remain unverified/disabled. This change does not complete Phase 8.
