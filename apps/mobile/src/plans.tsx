import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { AppState } from "react-native";
import * as SecureStore from "expo-secure-store";
import { endpoint } from "./quote";
import {
  currentRows,
  profile,
  validRecord,
  type Current,
  type RecordView,
  type Form,
} from "./strategy";
import { Feed } from "./feed";

import { origin } from "./origin";
const key = "btc.pro.risk.v4";
export type Device = {
  token: string;
  form: Form;
  enabled: string[];
  origin: string;
};
type Context = {
  data?: Current;
  active: RecordView[];
  error: string;
  device?: Device;
  time: number;
  save: (token: string, form: Form, enabled: string[]) => Promise<void>;
  clear: () => Promise<void>;
};
export const Plans = createContext<Context>({
  active: [],
  time: 0,
  error: "",
  save: async () => {},
  clear: async () => {},
});
export async function call(
  device: Device,
  path: string,
  ctrl: AbortController,
  body?: unknown,
  scope: "strategies" | "monitor" | "ai" = "strategies",
) {
  if (
    !origin ||
    device.origin !== origin ||
    !/^https:\/\//.test(origin) ||
    !/^[0-9a-f]{64}$/.test(device.token)
  )
    throw Error("请配置专用 HTTPS 服务与设备凭据");
  const timer = setTimeout(() => ctrl.abort(), 8000);
  try {
    const res = await fetch(
      endpoint(origin).replace(/market\/ticker$/, scope + "/" + path),
      {
        method: body ? "POST" : "GET",
        signal: ctrl.signal,
        redirect: "error",
        headers: {
          Authorization: "Bearer " + device.token,
          "Cache-Control": "no-store",
          "Content-Type": "application/json",
        },
        body: body ? JSON.stringify(body) : undefined,
      },
    );
    if (!res.ok)
      throw Error(
        res.status === 403
          ? "设备授权失败"
          : res.status === 429
            ? "请求受限，稍后重试"
            : "服务暂不可用或参数被拒绝",
      );
    let data;
    if (scope === "ai") {
      const max = 1_500_000;
      if (Number(res.headers.get("Content-Length")) > max) throw Error("报告响应过长");
      const raw = await res.text();
      if (raw.length > max) throw Error("报告响应过长");
      data = JSON.parse(raw);
    } else data = await res.json();
    if (
      ctrl.signal.aborted ||
      data?.version !== (scope === "ai" ? "0.7.0" : scope === "monitor" ? "0.6.0" : "0.4.0") ||
      !Number.isSafeInteger(data.time) ||
      Math.abs(data.time - Date.now()) > 10000
    )
      throw Error("响应过期或版本不符");
    return data;
  } finally {
    clearTimeout(timer);
  }
}

export function PlanProvider({ children }: { children: ReactNode }) {
  const { tick, mode } = useContext(Feed);
  const [device, setDevice] = useState<Device>();
  const [data, setData] = useState<Current>();
  const [error, fail] = useState("");
  const [time, clock] = useState(Date.now());
  const epoch = useRef(0);
  useEffect(() => {
    const id = epoch.current;
    SecureStore.getItemAsync(key)
      .then((raw) => {
        if (!raw || epoch.current !== id) return;
        const d = JSON.parse(raw);
        if (d.origin === origin) {
          profile(d.form, d.enabled);
          setDevice(d);
        }
      })
      .catch(() => fail("本机风险设置读取失败"));
    return () => {
      epoch.current++;
    };
  }, []);
  useEffect(() => {
    if (!device) return;
    let timer: ReturnType<typeof setTimeout>, ctrl: AbortController;
    function stop() {
      epoch.current++;
      ctrl?.abort();
      clearTimeout(timer);
      setData(undefined);
    }
    async function poll(gen: number) {
      ctrl = new AbortController();
      try {
        const v: Current = await call(device!, "current", ctrl);
        if (gen !== epoch.current) return;
        if (
          !(v.direction == null || typeof v.direction === "string") ||
          !(v.regime == null || typeof v.regime === "string") ||
          typeof v.ready !== "boolean" ||
          typeof v.configured !== "boolean" ||
          !Number.isSafeInteger(v.as_of) ||
          !Array.isArray(v.active) ||
          v.active.length > 6 ||
          !v.active.every(validRecord) ||
          !Array.isArray(v.reasons) ||
          !Array.isArray(v.candidates) ||
          v.candidates.length > 12 ||
          !v.candidates.every(
            (x) =>
              typeof x.name === "string" &&
              typeof x.evidence === "string" &&
              [1, -1].includes(x.side),
          ) ||
          !v.reasons.every((x) => typeof x === "string")
        )
          throw Error();
        fail("");
        setData(v);
      } catch {
        if (gen === epoch.current) {
          setData(undefined);
          fail("策略连接或数据异常，已暂停展示，正在重试");
        }
      } finally {
        if (gen === epoch.current)
          timer = setTimeout(() => void poll(gen), 5000);
      }
    }
    function change(active: boolean) {
      stop();
      if (active) void poll(epoch.current);
    }
    const app = AppState.addEventListener("change", (x) =>
      change(x === "active"),
    );
    const timerClock = setInterval(() => clock(Date.now()), 1000);
    change(AppState.currentState !== "background");
    return () => {
      stop();
      app.remove();
      clearInterval(timerClock);
    };
  }, [device]);
  async function save(token: string, form: Form, enabled: string[]) {
    const p = profile(form, enabled);
    const next = { token, origin, form, enabled };
    const ctrl = new AbortController();
    await call(next, "preflight", ctrl, p);
    await call(next, "profile", ctrl, p);
    epoch.current++;
    setData(undefined);
    setDevice(next);
    try {
      await SecureStore.setItemAsync(key, JSON.stringify(next));
    } catch {
      throw Error("后端已启用，但设备保存失败，请重试或停用。");
    }
  }
  async function clear() {
    if (device) await call(device, "clear", new AbortController(), {});
    epoch.current++;
    setData(undefined);
    setDevice(undefined);
    fail("");
    await SecureStore.deleteItemAsync(key);
  }
  const fresh = data && time - data.time < 10000 && tick && mode === "backend"
    ? data
    : undefined;
  return (
    <Plans.Provider
      value={{
        time,
        device,
        data: fresh,
        active: currentRows(fresh, time),
        error:
          error ||
          (!origin
            ? "直连模式仅显示最新价"
            : !device
              ? "请先在设置中连接专用后端并配置风险参数"
              : !fresh
                ? "行情或策略数据待更新"
                : !fresh.configured
                  ? "服务已重启，请重新确认本机设置"
                  : ""),
        save,
        clear,
      }}
    >
      {children}
    </Plans.Provider>
  );
}
