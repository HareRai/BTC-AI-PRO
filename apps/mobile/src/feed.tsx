import { createContext, useEffect, useState, type ReactNode } from "react";
import { AppState } from "react-native";
import { marketReader, type PriceSnapshot } from "./connection";
import { fresh } from "./quote";
import { origin } from "./origin";
import { marketSocket, type StreamStatus } from "./marketSocket";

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
    let failures = 0;
    async function poll(id: number) {
      const ctrl = new AbortController();
      pending = ctrl;
      try {
        const next = await read(ctrl.signal);
        if (id !== generation) return;
        failures = next.tick ? 0 : failures + 1;
        if (next.mode !== "backend") {
          closeSocket?.();
          closeSocket = undefined;
          set({ ...next, transport: next.tick ? "REST" : undefined });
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
        set({ ...initial(), error: "网络或接口异常" });
      } finally {
        if (id === generation)
          timer = setTimeout(
            () => void poll(id),
            Math.min(60000, 5000 * 2 ** failures),
          );
      }
    }
    function stop() {
      generation++;
      clearTimeout(timer);
      pending?.abort();
      closeSocket?.();
      closeSocket = undefined;
    }
    function change(active: boolean) {
      stop();
      set(initial());
      if (active) {
        read = marketReader(origin);
        failures = 0;
        void poll(generation);
      }
    }
    const sub = AppState.addEventListener("change", (s) =>
      change(s === "active"),
    );
    change(AppState.currentState !== "background");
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
