import { origin } from "./origin";
import { endpoint } from "./quote";
export const intervals = {
  "1m": 1,
  "5m": 5,
  "15m": 15,
  "30m": 30,
  "1h": 60,
  "4h": 240,
  "1d": 1440,
  "1w": 10080,
};
export type Interval = keyof typeof intervals;
export const labels: Record<string, string> = {
  live: "正常",
  delayed: "数据延迟",
  connecting: "连接中",
  recovering: "正在补偿",
  reconnecting: "正在重连",
  limited: "请求受限",
  gap: "数据缺失",
  stale: "数据过期",
  unavailable: "服务不可用",
};
export async function request(path: string, ctrl: AbortController) {
  const url = origin;
  if (!url) throw Error("直连模式仅支持最新价");
  const timer = setTimeout(() => ctrl.abort(), 8000);
  try {
    const res = await fetch(
      endpoint(url).replace(
        /market\/ticker$/,
        path.startsWith("analysis/") ? path : "market/" + path,
      ),
      {
        signal: ctrl.signal,
        headers: { "Cache-Control": "no-cache" },
      },
    );
    if (!res.ok) throw Error("后端请求失败");
    const body = await res.json();
    const age = Date.now() - (body?.quality?.asOf ?? body?.analysis_time);
    if (!Number.isFinite(age) || age > 15000 || age < -5000)
      throw Error("后端响应过期");
    return body;
  } finally {
    clearTimeout(timer);
  }
}
