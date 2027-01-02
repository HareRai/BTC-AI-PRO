# Foreground continuous observation: fresh-session retry

Base: 6e1ece31b8d95e02d12929fe0dbbc0191f60d569 (CI assertion/failure precedence fix).
No APK or publication is provided. No original gate or acquisition budget was
relaxed. This change only controls **whether a new independent acquisition may
begin** after an already established continuous session is lost.

- Explicit remote close codes 1000, 1001, 1012, 1013 or a transport IOException
  without HTTP response, TLS or protocol failure are eligible only after rolling
  activation. Local stop, watchdog, malformed evidence, clock and volume
  violations remain terminal. An independently failing read is eligible only for
  network, quota or rate-limit failure (or cancellation caused by that explicit
  remote end). Invalid worker receipts remain terminal.
- Up to three fresh acquisition opportunities, 5/10/20 minutes of quiet time;
  a longer exchange rate/quota cooldown is respected; waits over 30 minutes stop
  rather than shortening the cooldown. An initial acquisition that does not
  establish a new rolling session cannot recursively retry.
- Each opportunity is one-use, tied to foreground attachment, run, generation,
  the explicitly selected current risk profile and unchanged acquisition epoch.
  A stale callback, user stop, background, changed profile, changed acquisition
  epoch, or newly depleted quota causes no requests. The ordinary owner claim,
  95s acquisition, 19 initial REST reads, socket/worker and original validation
  all restart with fresh evidence. No journal/strategy candidate is carried over.
- All acquisitions also respect a process-wide rolling-end 95s HTTP quiet period;
  this prevents a stop/restart from resetting the sliding 19-read budget. This is
  separate from the original per-acquisition deadline and does not extend it.
- Pure Java: 25 retry policy checks passed; native full regression exited 0,
  including 37 transport, 14 rolling controller and legacy checks. Node:
  21/21 mobile closed-analysis/bridge source and behavior tests passed.
  Raw outputs attached. These are deterministic tests, not a true device/live
  reconnect result. Actual full Android CI and live soak must be verified.
