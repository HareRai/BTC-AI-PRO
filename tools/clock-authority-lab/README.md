# Phase 8 approved separate Android time reference research

This is an isolated disposable Android instrumentation APK, not the app,
not a phone test, not a release candidate or a source of trading signals.
User approval covers research and eventual conservative integration but
does not allow changed market thresholds or a claim of known UTC. No
host or Android SNTP offset is used to calibrate the trusted interval.

The only HTTPS endpoint accessed by this experiment is BingX's public
swap server-time endpoint. Native Android HTTPS uses stock TLS certificate
and hostname validation, redirect/cache disabled, bounded body and
call deadline. No app-level retries and no selection for a favorable
offset; Android stock HTTP transport internals are not an attestation
of wire-level request count. Every application attempt is logged before
connection; actual response, time, selected public headers and disposition
are recorded. Three groups of five attempts 40 seconds apart, each separated
by >=3500ms on both raw device clocks; no more than 15 application attempts
in this experiment and never more than the original 19/95s sliding budget.
A rate limit or malformed response terminates the experiment. Stock Android
network time is observed before/after each group, reject-only. No manual
changes to time. The existing stock OS automatic refresh preflight may
request time through the already-configured Android time service.

Replay requires at least three <=300ms RTTs in every group and intersects
**all** five response bounds; guard 27ms and 100ppm drift are explicitly
conditional assumptions inherited from the earlier research, not a
BingX or hardware specification. Projected width <=300ms, wall/elapsed
continuity, renewal consistency within the pre-existing diagnostic 45s
anchor age, and actual network time disagreement rejection are required.
The interval is not adjusted to match the Android clock or any market
observation. The result permanently declares UTC authority not established,
market admission not attempted, ready=false, publish=false.

Synthetic tests cover future/stale 1ms, equality, eight close grids,
funding straddle, expiry, contradictory and stale sources, duplicate
keys, rate limits and the combined original budget. In particular the
naive schedule of three reference calls at -30s, -26.5s, -23s and 19
market reads at 3.5s cadence exceeds 19/95. Earlier references to buy
quota can expire. This experiment **does not solve** simultaneous
initial/rolling scheduling; a measured feasible scheduler, source
semantics (generation time and common exchange UTC), actual market
replay, and a proven safe time interval remain required before runtime
activation. No extra market quota or deadline is authorized.

Run unit tests with `cd tools/clock-authority-lab && python -m unittest -v`.
The workflow archives actual emulator evidence on failure as well as
conditional consistency. A green workflow is not a real-market or
production gate pass. Do not ship the disposable test APK.
