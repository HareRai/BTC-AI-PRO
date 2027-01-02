import { useEffect, useState } from "react";
import { AppState } from "react-native";
import { useFocusEffect } from "expo-router";
import { useCallback } from "react";
import { intervals, request, type Interval } from "./market";
import type { Frame } from "./layers";
type Report = {
  frames: Record<Interval, Frame>;
  summary: string;
  direction: string;
  trend_score: number | null;
  analysis_validity: boolean;
  analysis_time: number;
  weight_coverage: number;
  critical_conflict: boolean;
  countertrend_periods: string[];
  conflicts: string[];
  direction_agreement: number | null;
  missing: string[];
  risk_warnings: string[];
};
export function useAnalysis<T extends Report | Frame>(
  path: string,
  token = "",
) {
  const key = path + ":" + token;
  const [result, set] = useState<{ path: string; data?: T; error?: string }>({
    path: "",
  });
  const [focused, focus] = useState(false);
  useFocusEffect(
    useCallback(() => {
      focus(true);
      return () => focus(false);
    }, []),
  );
  useEffect(() => {
    if (!path || !focused) return;
    let id = 0,
      ctrl: AbortController | undefined,
      timer: ReturnType<typeof setTimeout> | undefined;
    function reset() {
      id++;
      ctrl?.abort();
      clearTimeout(timer);
      set({ path: key });
    }
    async function poll(gen: number) {
      ctrl = new AbortController();
      try {
        const data = await request("analysis/" + path, ctrl);
        if (gen !== id) return;
        if (
          data.symbol !== "BTC-USDT" ||
          data.exchange !== "BingX" ||
          data.preview !== false ||
          data.mode !== "正式" ||
          data.algorithm_version !== "0.3.0" ||
          !Number.isSafeInteger(data.analysis_time)
        )
          throw Error();
        const frames =
          path === "multi"
            ? Object.keys(intervals).map((i) => [i, data.frames[i]])
            : [[path.split("=")[1], data]];
        for (const [i, f] of frames)
          if (
            !f ||
            f.timeframe !== i ||
            f.analysis_time !== data.analysis_time ||
            typeof f.analysis_validity !== "boolean" ||
            typeof f.trend?.label !== "string" ||
            !Array.isArray(f.divergences) ||
            !Array.isArray(f.support_zones) ||
            !Array.isArray(f.resistance_zones) ||
            !f.market_structure ||
            !f.volume_analysis ||
            !f.volatility ||
            ![...f.support_zones, ...f.resistance_zones].every(
              (z) =>
                Array.isArray(z.reasons) &&
                z.reasons.every((x: unknown) => typeof x === "string"),
            ) ||
            !f.indicators ||
            !Array.isArray(f.analysis_reasons) ||
            !Array.isArray(f.risk_warnings)
          )
            throw Error();
        if (
          path === "multi" &&
          (!Array.isArray(data.missing) ||
            typeof data.summary !== "string" ||
            typeof data.direction !== "string")
        )
          throw Error();
        set({ path: key, data });
      } catch {
        if (gen === id)
          set({ path: key, error: "分析服务不可用或响应过期 · 自动重试中" });
      }
      if (gen === id) timer = setTimeout(() => void poll(gen), 6500);
    }
    function resume(state: string) {
      reset();
      if (state === "active") void poll(id);
    }
    resume(AppState.currentState ?? "active");
    const sub = AppState.addEventListener("change", resume);
    const expiry = setInterval(
      () =>
        set((r) =>
          r.data && Date.now() - r.data.analysis_time > 15000
            ? { path: key, error: "分析过期 · 暂停展示" }
            : r,
        ),
      1000,
    );
    return () => {
      id++;
      ctrl?.abort();
      clearTimeout(timer);
      clearInterval(expiry);
      sub.remove();
    };
  }, [path, focused, key]);
  return result.path === key && focused ? result : { path };
}
export const useReport = (enabled = true) => useAnalysis<Report>(enabled ? "multi" : "");
export const useLayers = (
  period: Interval,
  enabled: boolean,
  version: string,
) => useAnalysis<Frame>(enabled ? "chart?interval=" + period : "", version);
