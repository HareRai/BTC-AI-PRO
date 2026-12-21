export const categories = {
  signal: "信号",
  strategy: "策略单",
  risk: "风险",
  price: "价格",
  system: "系统",
} as const;
export const levels = ["信息", "低风险", "中风险", "高风险", "严重风险"];
export const modes = {
  above: "高于",
  below: "低于",
  up: "向上穿越",
  down: "向下穿越",
  rise: "窗口上涨 %",
  fall: "窗口下跌 %",
};
export const sources = {
  price: "最新成交",
  markPrice: "标记价",
  indexPrice: "指数价",
};
export type Category = keyof typeof categories;
export type Preferences = Record<Category, boolean> & {
  enabled: boolean;
  critical: boolean;
  local: boolean;
  sound: boolean;
  vibration: boolean;
  start: number;
  end: number;
  minimum: number;
  score: number;
  cooldown: number;
  zone: string;
};
export type Notice = {
  id: number;
  title: string;
  category: Category;
  sent: number;
  expires: number;
  level: number;
  target: string | null;
  seen?: number | null;
  score?: number | null;
};
export type Rule = {
  name: string;
  target: string;
  source: keyof typeof sources;
  mode: keyof typeof modes;
  enabled: boolean;
  repeat: boolean;
  window: number;
  cooldown: number;
  expires: number | null;
};
export type Config = {
  running: boolean;
  seconds: number;
  timeout: number;
  retention_days: number;
  signal_cooldown: number;
};
export type Status = {
  preferences: Preferences;
  config: Config;
  time: number;
  observed: number;
  freshness: string;
  last_analysis: number;
  next: number | null;
  unread: number;
  risk: number | null;
  pending: number;
  tasks: { monitor: boolean; strategy: boolean };
  signal?: { kind: string; name: string; at: number };
  alert?: { code: string; at: number; id: number; recovered: number | null };
  recent: Notice[];
};
export function validMessage(m: Notice) {
  return (
    !!m &&
    Number.isSafeInteger(m.id) &&
    m.id > 0 &&
    typeof m.title === "string" &&
    Object.hasOwn(categories, m.category) &&
    Number.isSafeInteger(m.sent) &&
    Number.isSafeInteger(m.expires) &&
    Number.isInteger(m.level) &&
    !!levels[m.level] &&
    (m.target === null || typeof m.target === "string")
  );
}
export function checkStatus(x: Status) {
  const p = x?.preferences;
  if (
    !p ||
    !x.config ||
    !x.tasks ||
    typeof x.freshness !== "string" ||
    !Number.isSafeInteger(x.unread) ||
    !Number.isSafeInteger(x.time) ||
    !Array.isArray(x.recent) ||
    !x.recent.every(validMessage) ||
    ![
      "enabled",
      "local",
      "sound",
      "vibration",
      "critical",
      ...Object.keys(categories),
    ].every((k) => typeof p[k as keyof Preferences] === "boolean") ||
    (x.signal && typeof x.signal.kind !== "string") ||
    (x.alert && typeof x.alert.code !== "string")
  )
    throw Error("监控响应无效");
  return x;
}
export function route(m: Notice, at: number) {
  if (!validMessage(m) || m.expires <= at || m.sent > at + 5000 || !m.target)
    return;
  if (
    (m.category === "strategy" || m.category === "signal") &&
    /^[0-9a-f]{64}$/.test(m.target)
  )
    return { page: "ticket", key: m.target } as const;
  if (
    (m.category === "risk" || m.category === "system") &&
    /^[1-9]\d{0,14}$/.test(m.target)
  )
    return { page: "risk", key: m.target } as const;
  if (m.category === "price" && /^[0-9a-f]{32}$/.test(m.target))
    return { page: "hits", key: m.target } as const;
}
// Half-open local wall-clock window, matching the server; equal endpoints disable it.
export function inQuietHours(p: Preferences, at: number) {
  const valid = (m: number) => Number.isInteger(m) && m >= 0 && m < 1440;
  if (!valid(p.start) || !valid(p.end) || !p.zone) return true;
  try {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: p.zone,
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    }).formatToParts(at);
    const hour = Number(parts.find((x) => x.type === "hour")?.value);
    const minute = Number(parts.find((x) => x.type === "minute")?.value);
    if (!Number.isFinite(hour + minute)) return true;
    return (
      (hour * 60 + minute - p.start + 1440) % 1440 <
      (p.end - p.start + 1440) % 1440
    );
  } catch {
    return true; // Invalid time zone or instant: suppress routine interruptions.
  }
}
function fresh(item: Notice, at: number) {
  return (
    validMessage(item) &&
    !item.seen &&
    item.expires > at &&
    at - item.sent <= 30000 &&
    item.sent <= at + 5000
  );
}
export function canInterrupt(item: Notice, p: Preferences, at: number) {
  if (!fresh(item, at) || !p.enabled || !p[item.category]) return false;
  if (p.critical && item.level === 4) return true;
  return (
    item.level >= p.minimum &&
    (!(item.category === "strategy" || item.category === "signal") ||
      !(p.score > 0) ||
      (item.score ?? -1) >= p.score) &&
    !inQuietHours(p, at)
  );
}
export function freshNotices(snapshot: Status, known: Set<string>, at: number) {
  const p = snapshot.preferences;
  if (Math.abs(at - snapshot.time) > 10000) return [];
  const list: Notice[] = [];
  for (const item of snapshot.recent) {
    const key = signature(item);
    if (!fresh(item, at) || known.has(key)) continue;
    // Mark even suppressed rows so a quiet-hours exit does not replay them.
    known.add(key);
    if (canInterrupt(item, p, at)) list.push(item);
  }
  return list;
}
export function signature(m: Notice) {
  return m.id + "." + m.sent;
}
export function parseClock(v: string) {
  if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(v))
    throw Error("静默时间使用 24 小时制 HH:mm");
  return Number(v.slice(0, 2)) * 60 + Number(v.slice(3));
}
export function clock(m: number) {
  return [Math.floor(m / 60), m % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}
export function checkedInt(value: string, min: number, max: number) {
  if (!/^\d+$/.test(value) || Number(value) < min || Number(value) > max)
    throw Error("请输入 " + min + " 至 " + max + " 的整数");
  return Number(value);
}
export function requestId() {
  // Operation IDs are public idempotency labels, never credentials.
  return (
    Date.now().toString(16).padStart(16, "0") +
    Array.from({ length: 16 }, () =>
      Math.floor(Math.random() * 16).toString(16),
    ).join("")
  );
}
