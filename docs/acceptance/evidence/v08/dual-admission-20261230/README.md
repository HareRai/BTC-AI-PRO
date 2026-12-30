# Dual-channel admission: implementation and evidence (2026-12-30 JST)

Status: experimental foreground verification, not a strategy publisher or release.
The user explicitly approved the separate dual-channel approach while retaining
all risk controls. The nine-topic collector, historical verification, former
strict long-test acceptance, original strategy/risk thresholds, and existing
volume-incident persistence remain in place. No formula or risk threshold was
changed. In the new mode only the BTC-USDT trade topic is subscribed; every
unsolicited forming topic is a protocol failure. Eight independently confirmed
closed windows and exact adjacent-period overlap comparisons are mandatory.
REST data alone cannot produce a live quote. Conflicting equal-time trades,
stale/future quotes, heartbeat expiry, stale boundaries and inconsistent
historical pairs cannot admit strategy. The mode is bound to the exact
foreground session, never an automatic fallback from a rejected legacy frame.
The real Android button remains explicitly non-publishing; an existing legacy
volume fence must be resolved through the original route, not erased here.

## Failed first dual-worker run

- Code: a132b3753c899e34007caca983807679e8aa22e2.
- Actions: https://github.com/HareRai/BTC-AI-PRO/actions/runs/52742304985
- Original artifact 18238130005, SHA-256
  `6174be9a00fba79336faf4b1492a64aee8be252c4e7934de8de3f0f45108efbd`.
- Packaged core synthetic regression succeeded. The 120-minute attempt failed
  during prefix verification, before any REST reads. 148 actual WS records,
  first ack with `dataType:""`, `data:null`. The first frame was rejected
  by the newly introduced acknowledgement subtype check. Allow only the
  observed empty-string placeholder on the exact trade acknowledgement,
  not any other channel or data shape. All original parser and timing gates
  remain active. Raw frame replay with the first receipt as an approximate
  socket start confirms the fixed prefix parsing, but is *not* a verified
  actual session start or a passing long test.
- The prior independent long research 52728680095 failed after 418 quote
  samples / 7 close observations because of an equal-time trade disagreement.
  The older strict nine-channel test failed due to genuine forming volume
  rollback. Neither failure is superseded or renamed.

## Acceptance still pending

The new workflow runs the exact packaged worker and checks consecutive
closed-minute two-stage strategy decisions and actual 120-minute duration.
It preserves raw public frames, REST bodies, checkpoints, timestamps, and
replay results. A blocked quote sample is never counted as a valid quote:
complete safety-only observation with any unavailable sample cannot be
called a strict continuous-availability pass. Core online worker evidence is
not a physical-phone test, native watermark/SQLite integration acceptance,
or authorization to publish strategies. No APK or release is being claimed.
