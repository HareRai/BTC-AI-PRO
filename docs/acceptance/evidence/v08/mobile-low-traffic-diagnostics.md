# Android foreground acquisition: lower burst + historical cache proof

## Evidence and boundaries

The previous true-phone receipt reported `15m · 100410`, then stopped. It did not disclose the precise HTTP response message or quota headers. In the known acquisition order this is attempt 11 or 12, after five higher-period pairs; that is a code-derived range, not a measured request count. The cause of the exchange restriction (including other clients sharing an IP or invalid requests) is unproven. The user is not asked to retry while the current candidate is being verified.

Official references: [BingX market interface parameters and limits](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-market/api-reference.md), [BingX FAQ §23](https://bingx.com/en/support/articles/18616973128975). The app does not increase access rights, retry a blocked endpoint, use other IPs/exchanges, or shorten the five-minute hold. No real OpenAI calls or new service fees.

## Runtime change

- Start spacing 2500 → 3500 ms in the single existing closed-pair/public risk sampler. With evenly spaced starts, the maximum in a ten-second half-open window falls from 4 to 3, not a claim of the exchange's complete IP quota. The original 95-second end-to-end deadline and latest close boundary, double REST confirmation, nine WebSocket channels, latest trade age ≤10 seconds, and mandatory risk inputs are unchanged. At the deadline the sampler fails closed. There is no shortcut to live strategy admission.
- Explicit 100410/418/429 hold survives normal process death within the same Android boot (private preferences, monotonic clock and boot identity). Unknown boot identity/reboot conservatively starts the saved duration again rather than trusting wall-clock changes. A persistence failure retains the in-process hold; new installs and other apps do not share this state.
- Terminal diagnostics label the package suffix, stage (initial precheck, REST acquisition, complete capture replay or same-connection shadow), and number of sampler reader attempts (including locally blocked attempts, not a wire request count). Only fixed numeric bounds from rate headers are included; arbitrary server message content is not displayed. Missing fields are unknown.

## Isolated historical cache experiment (not in the live app)

`tools/android-runtime-lab/history-cache-proof.py` persists the actual twice-observed raw history in an independent SQLite test database and revalidates the original pair at the second response's recorded time. It checks a bounded size, schema, source contract via original parser, digest, actual observed timestamp, current close boundary and one-hour historical reuse bound. It returns a historical acquisition plan only; never returns raw cached pages to the live replay, never asserts market readiness or strategy publication. The current live admission still requires two freshly observed pages after the same-session acknowledgements for all eight periods. No changes to core strategy/risk formulas, thresholds, or backend code.

Deterministic regression: cold cache needs 16 historical requests, validated cache returns zero only for historical planning at unchanged boundaries; reopen the database, changed close, age, clock rollback, delayed writer, checksum/schema/volume/latest-row/time/partial-pair mutations. Correct historical plan still yields `ready=false,publish=false`.

Additional offline replay of two saved public BingX observations (93.516 seconds apart): the earlier 1m pair is invalid at its own observation end and was not stored; seven higher-period original pairs independently pass. All seven have unchanged close boundaries and matching overlapping OHLCV compared with the later recording. The planning result calls for two fresh historical 1m pages rather than all sixteen. This is a potential historical request saving, **not** a measured reduction of live strategy-admission requests. Future work must independently test revisions, gaps, persistent native integration and latest boundary checks before considering reuse in broader analysis; old evidence must never pass off as fresh.

## Tests and measurements

- Synthetic actual sampler ordering: correct 19-reader path; all 19 individual 100410 placements stop exactly there, no partial page accepted and no extra retry; 3.5-second start minimum and ≤3 starts per ten seconds. Original cooldown, zero-quota, boundary and heartbeat tests retained. Same-boot expiry and conservative reboot/unknown boot restoration tests; arbitrary/missing header fields not reflected.
- Replay of earlier measured public request durations (offline scheduling model, not a new true-phone request): at 3.5-second spacing, estimated sessions 72.640 and 74.959 seconds; 5-second spacing would estimate 98.339 and 99.657 seconds, exceeding the existing 95-second cap. Actual device outcomes unknown. The limit may still occur.
- Local Android TypeScript and 87 tests succeeded. Existing local browser/WASM original gate, initial prefix, full replay, historical proof and same-connection shadow regressions executed. Native cloud build/CI and exact artifact signature checks are additional release-candidate gates; no true-phone pass claimed here.
