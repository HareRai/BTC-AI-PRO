# Android local runtime lab (not the BTC AI Pro release)

This standalone APK can be installed alongside the regular app. It has no
account, storage, monitoring, notifications, background polling or trading
features. Java loads only bundled WebView resources under the reserved
app-assets origin, with file/content access disabled and no native JavaScript
bridge. WebAssembly runs a synthetic eight-period self-test and verifies that
a missing confirmed minute candle blocks the detector. Its input and output
are not connected to the real quote nor to the real strategy engine's
publication/risk profile path. No result can generate a strategy plan.

The native foreground button separately validates a real public BingX ticker
response. It never labels it as an eight-period analysis, never follows
redirects, caps response size and refuses stale, future or out-of-order quotes.
A shown quote clears at the 15-second age cutoff or when leaving the screen.
No network access is necessary for the synthetic WebAssembly self-test.

Install the test APK. Run the local self-check, check a public quote, enable
flight mode and wait more than 15 seconds, then verify that the displayed
quote disappears but the local self-check still runs. These steps require an
Android device; building and verifying the APK cannot verify them.

Build with the checked-in workflow (Android build tools plus Java 21). The
preview is framework-only and compatible with ARM64 rather than tied to an
ABI, uses a different package name and a disposable signing key; it is not a
release, and successive lab builds with different signatures cannot be
overlaid. The existing app stays installed.

The closed-feed revision adds a separate "读取真实收盘 K 线" test. Press it once and
keep the page open for about 40 seconds or longer. It requests two small
public REST windows per timeframe, paced at one request every 2.5 seconds,
reuses the production candle verifier and ignores any forming tail. Missing,
unconfirmed, revised or outdated windows stay unavailable. Results expire
at the next 1m boundary, never feed a strategy plan and are separate from
the synthetic self-check. The old quote button is still a one-shot check;
this APK does not claim that the full app's realtime socket was ported.

The strategy-observation revision puts a six-family, two-direction closed-bar
evaluation before the timeframes. It uses the original detector trace and
historical observation guard. If an overarching input or volatility gate
blocks, each family remains explicitly "未评估"; if a candidate exists it is
only a closed-bar observation. No prices, stops, targets, sizes or real
strategy tickets are created. Separately, an opt-in foreground WSS quote
display reuses the main app's public quote parser; the wrapper bounds
decompression, rejects future/duplicate/stale updates, handles heartbeats
and closes on background. Displayed WSS quotes do not become trusted
strategy prices. Synthetic browser tests exercise that state path; phone
WSS and the full nine-subscription live market/risk publication path remain
unverified.

In the readiness revision, quote freshness (15 seconds) is independent from
connection health. A recognized subscription must precede display; subscription
and opening have a 12s watchdog, while recognized traffic/heartbeats keep the
25s transport watchdog alive. An expired/future quote is never displayed, even
if the socket is still open. Failure status differentiates close code, network
error, and timeout; no strategy can consume this diagnostic quote. When an
overarching strategy validity gate blocks all rows, the common explanation is
shown once, with specific unavailable timeframe causes if present. The
six families still appear independently. This corrects a known test-wrapper
limitation; it does not prove the cause of any particular device disconnection.

The trade-quote test revision subscribes to two read-only BTC-USDT channels
on the same connection. It prefers recent actual trade prints and falls
back to the verified last-price push if trades go quiet, never showing an
older or future exchange timestamp. No interpolation or artificial price
movement; DOM rendering is coalesced once per animation frame. The label
reports the source, data age, and accepted visible-price-change count
(not exchange-wide tick count or exact network latency). A genuine 39.42s
cloud capture saw 219 trade records/164 successive price changes and 79
last-price pushes/58 changes. That motivates this display experiment, not
a guarantee of faster or continuous phone updates. The quote remains
separate from the strategy engine, and quote expiry remains 15s.

The diagnostic-only follow-up separates received frames, decoded frames,
topic frames, heartbeats, valid accepted ticks (including same-price ticks),
and price paints. Rejection categories are retained after expiry. The age
and rolling five-second change sampled counter update independently of incoming
ticks. As these counters have distinct semantics, they must not be interpreted
as exchange-wide trade counts. No data-quality threshold was relaxed, and no
strategy inputs or Android production app code were changed. This prepared
diagnostic revision has only synthetic browser verification so far.

The main-screen integration candidate retains the original React Native
foreground quote provider, GZIP codec and REST fallback. It mounts an
independent local closed-bar pane only from the Analysis tab in direct mode.
The candidate uses the exact paired-read helper shared with this lab and the
pinned Python subset; the on-device pane has no second quote WebSocket,
publishes no strategy card, and does not access the full risk profile.
Existing quote, strategy and backend functionality remains separate.
