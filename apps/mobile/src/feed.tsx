import { createContext, useEffect, useState, type ReactNode } from "react";
import { AppState } from "react-native";
import { requireOptionalNativeModule } from "expo";
import { marketReader, type PriceSnapshot } from "./connection";
import { DirectQuoteGate, fresh } from "./quote";
import { origin } from "./origin";
import { marketSocket, type StreamStatus } from "./marketSocket";
import { openPublicPrice } from "./publicMarketSocket";

export const direct = !origin;
type Snapshot = PriceSnapshot & { stream?: StreamStatus; transport?: "REST" | "WSS" };
const initial = (): Snapshot => ({
  mode: direct ? "direct" : "backend",
  clock: Date.now(),
});
export const Feed = createContext<Snapshot>(initial());

export function Provider({ children }: { children: ReactNode }) {
  const [snapshot, set] = useState<Snapshot>(initial);
  useEffect(() => {
    let generation = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let pending: AbortController | undefined;
    let read = marketReader(origin);
    let closeSocket: (() => void) | undefined;
    let closePublic: (() => void) | undefined;
    let directGate = new DirectQuoteGate();
    const gzip = direct ? requireOptionalNativeModule<{decode(bytes: number[]): string | null}>("BtcQuoteCodec") : null;
    const fallbackDelay = () => Math.min(60000, 5000 * 2 ** failures);
    const freshPublic = () => directGate.freshPublic(Date.now(), performance.now());
    let failures = 0;
    async function poll(id: number) {
      if (id !== generation || pending) return;
      if (direct && freshPublic()) {
        timer = setTimeout(() => void poll(id), 5000);
        return;
      }
      const ctrl = new AbortController();
      pending = ctrl;
      try {
        const next = await read(ctrl.signal);
        if (id !== generation) return;
        failures = next.tick ? 0 : failures + 1;
        if (next.mode !== "backend") {
          closeSocket?.();
          closeSocket = undefined;
          if (direct) {
            const wall = Date.now(), elapsed = performance.now();
            const keepPush = directGate.freshPublic(wall, elapsed);
            const accepted = !!next.tick && directGate.observe(next.tick, "REST", wall, elapsed);
            set((old) => {
              if (id !== generation) return old;
              if (keepPush && old.transport === "WSS" && old.tick && fresh(old.tick.time, wall)) return old;
              if (!accepted && old.tick && fresh(old.tick.time, wall))
                return { ...old, clock: Math.max(old.clock, wall), stream: keepPush ? old.stream : "rest" };
              return { ...next, clock: wall, tick: accepted ? next.tick : undefined,
                stream: old.stream === "connecting" ? old.stream : keepPush ? old.stream : "rest",
                transport: accepted ? "REST" : undefined,
                error: accepted ? undefined : next.error ?? "行情过期或顺序异常" };
            });
          } else set((old) => id === generation ? { ...next, transport: next.tick ? "REST" : undefined } : old);
        } else {
          set((old) => {
            if (id !== generation) return old;
            if (old.mode === "backend" && old.tick && next.tick && old.tick.time > next.tick.time)
              return { ...old, clock: Math.max(old.clock, next.clock) };
            return { ...next, stream: old.stream, transport: "REST" };
          });
          closeSocket ??= marketSocket(origin, ({ status, tick }) => {
            if (id !== generation) return;
            set((old) => {
              if (id !== generation || old.mode !== "backend") return old;
              if (!tick || (old.tick && tick.time <= old.tick.time)) return { ...old, stream: status };
              return { ...old, stream: status, transport: "WSS", tick, clock: Date.now(), lag: undefined, error: undefined };
            });
          });
        }
      } catch {
        if (id !== generation) return;
        failures++;
        closeSocket?.();
        closeSocket = undefined;
        set((old) => id !== generation || (direct && freshPublic()) ? old : { ...initial(), stream: direct ? old.stream : undefined, error: "网络或接口异常" });
      } finally {
        if (pending === ctrl) pending = undefined;
        if (id === generation)
          timer = setTimeout(
            () => void poll(id),
            fallbackDelay(),
          );
      }
    }
    function stop() {
      generation++;
      clearTimeout(timer);
      pending?.abort();
      pending = undefined;
      closeSocket?.();
      closeSocket = undefined;
      closePublic?.();
      closePublic = undefined;
      directGate = new DirectQuoteGate();
    }
    function change(active: boolean) {
      stop();
      set(initial());
      if (active) {
        read = marketReader(origin);
        failures = 0;
        const id = generation;
        if (gzip) closePublic = openPublicPrice((bytes) => gzip.decode(bytes), ({status, tick, clock}) => {
          if (id !== generation) return;
          if (status === "rest") {
            if (directGate.disconnect()) {
              clearTimeout(timer);
              void poll(id);
            }
          }
          const wall = Date.now(), elapsed = performance.now();
          // Only a quote actually admitted by the shared REST/WSS watermark
          // may suppress REST or change the visible exchange time.
          const accepted = !!tick && clock !== undefined &&
            directGate.observe(tick, "WSS", wall, elapsed);
          const stream = status === "live" && !accepted && !directGate.freshPublic(wall, elapsed) ? "rest" : status;
          set((old) => {
            if (id !== generation) return old;
            if (!accepted || !tick) return { ...old, stream };
            return { mode: "direct", stream, transport: "WSS", tick, clock: wall };
          });
        });
        void poll(id);
      }
    }
    const sub = AppState.addEventListener("change", (s) =>
      change(s === "active"),
    );
    change(AppState.currentState === "active" || AppState.currentState == null);
    const clock = setInterval(
      () =>
        set((prev) => {
          const now = Date.now();
          if (!prev.tick) return prev;
          return fresh(prev.tick.time, now)
            ? { ...prev, clock: now }
            : { ...prev, tick: undefined, lag: undefined, transport: undefined, clock: now, error: "行情已过期" };
        }),
      1000,
    );
    return () => {
      stop();
      sub.remove();
      clearInterval(clock);
    };
  }, []);
  return <Feed.Provider value={snapshot}>{children}</Feed.Provider>;
}
