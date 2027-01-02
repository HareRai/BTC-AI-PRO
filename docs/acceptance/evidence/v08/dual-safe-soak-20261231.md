# Independent 120-minute safety and bounded recovery acceptance (not release)

User approval 2026-12-31 JST: allow controlled reconnects, preserve all risk
gates, record actual outage and prepare APK only after applicable acceptance.
This explicitly does not turn the previous single-session uninterrupted
availability failure into a pass.

Controlled reconnect [52781792256](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52781792256)
passed at 4692758: two separate genuine 19-read/eight-period dual admissions,
client-controlled local shutdown, 300.554 s quiet before new socket, independent
raw replay verified, no publication. Artifact 18255320549, ZIP SHA256
`022d876f4958324af0e0c6246a1cfe40b93572ec2e19432eec1ae4568187bdff`;
all internal hashes verified. This was a controlled client shutdown, not a
naturally occurring network fault or actual Android device test.

## New strict safety proof

- One actual public BingX trade WS, independent eight closed-window REST
  double-reads, original worker and two-stage strategy/risk verification.
  Original 95 s initialization, 3.5 s pacing, 19/95 s rolling quota, heartbeat,
  original quote freshness and 8 s two-stage budget; unchanged core.
- Measure one fixed 7,200,000 ms elapsed window from first independent
  current decision. No reset or exclusion of outages. Endpoint within 2 s,
  with current joint/quote ready as in the original proof. Every completed
  minute must have a verified decision, unless intersected by a proven
  transport outage; report each missing minute. Every active due one-second
  sample must be present; no sample gap over 2 s. An uncertain quote always
  blocks joint readiness, original freshness bound retained. Count blocked,
  quote-only and joint-ready samples separately; not claims of constant
  availability. No strategy publication.
- Only actual raw WS `ConnectionClosedError` or `ConnectionClosedOK` after
  established admission is recoverable in this diagnostic. Any evidence,
  policy, timing, REST, initial/re-admission failure is terminal (the diagnostic
  does not model every native recovery cause). Destroy the old worker and
  verify that old step/prepare/finalize cannot reopen it. Wait until sole
  in-flight reader and socket end; existing 5/10/20 minute quiet periods, max
  three renewals; no abandoned pages reused. After waiting start a new session
  with distinct identity, original independent reads and fresh WS prefix.
- Outage = raw fault receipt to first independently completed decision of
  the new session (includes cooldown and reacquisition); also retain last
  active sample, fault and cleanup clocks, cooldown target, actual claim and
  session start in the timeline. No sample or decision is counted during an
  open outage. An unresolved outage at endpoint does not pass. No replay of
  a missing minute, no hidden pause, no reset. Check both wall/monotonic clocks.
- Independent replay recalculates current core readiness and decisions from
  original raw WS and REST bodies, checks request pacing/quota and all
  checkpoints, raw fault, closed old worker, cooldown and exact elapsed
  downtime. Verify discarded in-flight response(s) without using them.
- Separate from original strict uninterrupted single-session availability,
  real Android device foreground/lifecycle acceptance, executable strategy
  publication, same-signature installation and production deployment.

No change to prior strict workflow or runtime safety gates, no production
resource, no paid API, no account or execution. No release claim until the
new live run and independent replay really pass.

## Independently retrieved completed evidence

[Actual safe soak and independent replay](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52787141445), commit `78b94121f4f39813d6f287544ac671339b3f97a2`.
Artifact 18263834250: `phase8-dual-safe-soak-78b9412.zip`, SHA256
`6a2adee8dfd2155b6f8a91093edafed59f55048e8c6f4bd2169fc1c0dcdad71c`.
Archive and internal checksums independently verified; saved in Library.
Replay reported 7,200.176 s, 115 completed decisions, 370.424 s interruption,
6 missed complete minutes, 6,830 quote samples (5,646 joint-ready, 1,154
quote-only, 30 blocked), one actual ConnectionClosedError, final joint admission.
All 115 completed decisions were withheld by the original decision path.
No strategy was published; original uninterrupted availability test is NOT passed.
This is host-based genuine online evidence, not Android emulator or phone evidence.
