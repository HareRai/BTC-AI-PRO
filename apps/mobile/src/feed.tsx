import { createContext, useEffect, useState, type ReactNode } from "react";
import { AppState } from "react-native";
import { endpoint, fresh, parse, type Tick } from "./quote";

const origin = process.env.EXPO_PUBLIC_API_URL?.trim() ?? "";
export const direct = !origin;
type Snapshot = {
  tick?: Tick;
  error?: string;
  clock: number;
  lag?: number;
  health?: string;
};
export const Feed = createContext<Snapshot>({ clock: 0 });

export function Provider({ children }: { children: ReactNode }) {
  const [snapshot, set] = useState<Snapshot>({ clock: Date.now() });
  useEffect(() => {
    let generation = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let pending: AbortController | undefined;
    let failures = 0;
    async function poll(id: number) {
      const ctrl = new AbortController();
      pending = ctrl;

      let health = direct ? "未配置 · 直连模式" : "检查中";
      const timeout = setTimeout(() => ctrl.abort(), 8000);
      try {
        const url = endpoint(origin);
        if (!direct) {
          const status = await fetch(origin.replace(/\/$/, "") + "/health", {
            signal: ctrl.signal,
            headers: { "Cache-Control": "no-cache" },
          });
          if (!status.ok || (await status.json())?.status !== "up")
            throw Error("后端健康检查失败");
          health = "运行中";
        }
        const requested = Date.now();
        const response = await fetch(url, {
          signal: ctrl.signal,
          headers: { "Cache-Control": "no-cache" },
        });
        if (!response.ok)
          throw Error(
            response.status === 503 ? "后端行情未就绪" : "服务暂不可用",
          );
        const body = await response.json();
        const clock = Date.now();
        const tick = parse(body, direct, clock);
        if (id !== generation) return;
        set({ tick, clock, health, lag: clock - requested });
        failures = 0;
      } catch (e) {
        if (id !== generation) return;
        failures++;
        const error =
          e instanceof Error && /[\u4e00-\u9fa5]/.test(e.message)
            ? e.message
            : "网络或接口异常";
        set({
          clock: Date.now(),
          error,
          health: health === "检查中" ? "无法确认" : health,
        });
      } finally {
        clearTimeout(timeout);
        if (id === generation)
          timer = setTimeout(
            () => poll(id),
            Math.min(60000, 5000 * 2 ** failures),
          );
      }
    }
    function stop() {
      generation++;
      clearTimeout(timer);
      pending?.abort();
    }
    function change(active: boolean) {
      stop();
      set({ clock: Date.now() });
      if (active) void poll(generation);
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
            : { clock: now, error: "行情已过期" };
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
