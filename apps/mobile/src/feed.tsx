import { createContext, useEffect, useState, type ReactNode } from "react";
import { AppState } from "react-native";
import { requireOptionalNativeModule } from "expo";
import { marketReader, type PriceSnapshot } from "./connection";
import { fresh } from "./quote";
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
    let publicSeenAt: number | undefined;
    const gzip = direct ? requireOptionalNativeModule<{decode(bytes: number[]): string | null}>("BtcQuoteCodec") : null;
    const fallbackDelay = () => Math.min(60000, 5000 * 2 ** failures);
    const freshPublic = () => publicSeenAt !== undefined && Date.now() - publicSeenAt < 8000;
    let failures = 0;
    async function poll(id: number) {
      if (pending) return;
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
          if (direct) set((old) => {
            if (freshPublic() && old.transport === "WSS" && old.tick) return old;
            if (old.tick && fresh(old.tick.time, next.clock) && (!next.tick || next.tick.time < old.tick.time))
              return { ...old, stream: old.stream, clock: next.clock };
            return { ...next, stream: old.stream, transport: next.tick ? "REST" : undefined };
          });
          else set({ ...next, transport: next.tick ? "REST" : undefined });
        } else {
          set((old) => {
            if (old.mode === "backend" && old.tick && next.tick && old.tick.time > next.tick.time)
              return { ...old, clock: Math.max(old.clock, next.clock) };
            return { ...next, stream: old.stream, transport: "REST" };
          });
          closeSocket ??= marketSocket(origin, ({ status, tick }) => {
            if (id !== generation) return;
            set((old) => {
              if (old.mode !== "backend") return old;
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
        set((old) => direct && freshPublic() ? old : { ...initial(), stream: direct ? old.stream : undefined, error: "网络或接口异常" });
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
      publicSeenAt = undefined;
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
            const wasLive = publicSeenAt !== undefined;
            publicSeenAt = undefined;
            if (wasLive) {
              clearTimeout(timer);
              void poll(id);
            }
          } else if (tick && clock !== undefined) {
            publicSeenAt = clock;
          }
          set((old) => {
            if (!tick || clock === undefined) return { ...old, stream: status };
            if (old.tick && old.tick.time > tick.time) return { ...old, stream: status };
            return { mode: "direct", stream: status, transport: "WSS", tick, clock };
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
