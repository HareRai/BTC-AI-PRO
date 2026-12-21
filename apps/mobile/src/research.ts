// All returns are fractions. Monetary amounts arrive as decimal strings.
export type Scalar = number | string | null;
export type Settings = Record<string, string>;
export const day = 86400000;
export const iso = (at: number) => new Date(at).toISOString().slice(0, 10);
export const periods = ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"];
export const defaults: Settings = {
  capital: "10000",
  risk: "0.5",
  cap: "50",
  min_rr: "1",
  notional: "5000",
  leverage: "1",
  fee: "0.06",
  slip: "0.03",
  slip_size: "",
  funding: "0.05",
  max_rank: "98",
  max_active: "1",
  minutes: "15",
  tp1: "50",
  tp2: "30",
  tp3: "20",
  maker: "0.02",
  participation: "1",
  drawdown: "20",
  daily: "5",
  cooldown: "1440",
  streak: "4",
  delay: "0",
  simulations: "100",
  train: "14",
  test: "7",
  stride: "7",
  scenario_rate: "0.01",
  utilization: "80",
  seed: "42",
  grid: "0.5,1.5,0.5",
  start: iso(Date.now() - 30 * day),
  end: iso(Date.now()),
  split: "",
};
export function utc(s: string) {
  const ms = Date.parse(s + "T00:00:00Z");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s) || !Number.isFinite(ms) || iso(ms) !== s)
    throw Error("请按 YYYY-MM-DD 输入有效日期");
  return ms;
}
export function settings(form: Settings, now: number) {
  const start = utc(form.start!),
    end = utc(form.end!);
  if (end <= start || end > now || end - start > 730 * day)
    throw Error("区间应为 1 至 730 天且不得晚于今天");
  const split = form.split?.trim()
    ? form.split.split(",").map((x) => utc(x.trim()))
    : null;
  if (
    split &&
    (split.length !== 2 ||
      split[0]! <= start ||
      split[1]! >= end ||
      split[0]! >= split[1]!)
  )
    throw Error("请按时间顺序填写验证和样本外起始日");
  const grid = form.grid!.split(",").map((x) => Number(x.trim()));
  if (
    grid.length !== 3 ||
    !grid.every((x) => Number.isFinite(x) && x > 0) ||
    grid[1]! > 100 ||
    grid[0]! > grid[1]! ||
    (grid[1]! - grid[0]!) / grid[2]! > 7
  )
    throw Error("参数范围最多 8 组");
  const n = (key: string, min: number, max: number, integer = false) => {
    const raw = form[key] ?? "",
      value = Number(raw);
    if (
      !/^-?\d+(\.\d{1,8})?$/.test(raw) ||
      value < min ||
      value > max ||
      (integer && !Number.isInteger(value))
    )
      throw Error("参数超出范围 · " + key);
    return value;
  };
  if (n("leverage", 1, 5) > 1 && +form.utilization! > 100)
    throw Error("保证金使用上限不超过 100%");
  const test = n("test", 1, 365, true);
  return {
    start,
    end,
    split,
    grid,
    test,
    train: n("train", 1, 730, true),
    stride: n("stride", test, 365, true),
    seed: n("seed", 0, 2147483648, true),
    simulations: n("simulations", 1, 1000, true),
    slip_size: form.slip_size?.trim() ? n("slip_size", 1e-8, 1000) : null,
    maker: n("maker", 1e-8, 5),
    scenario_rate: n("scenario_rate", -1, 1),
    utilization: n("utilization", 1e-8, 100),
    drawdown: n("drawdown", 1e-8, 100),
    daily: n("daily", 1e-8, 100),
    participation: n("participation", 1e-8, 100),
    cooldown: n("cooldown", 1, 10080, true),
    streak: n("streak", 1, 100, true),
    delay: n("delay", 0, 60, true),
  };
}
export function validateGrid(key: string, grid: number[]) {
  if (
    (key === "minutes" || key === "rsi") &&
    (grid[0]! < 2 || grid[1]! > 60 || !grid.every(Number.isInteger))
  )
    throw Error("周期与有效期请使用 2 至 60 的整数范围和整数步长");
}

export function metric(n: unknown, pct = false) {
  if (
    n === null ||
    n === undefined ||
    !["string", "number"].includes(typeof n) ||
    String(n).trim() === "" ||
    !Number.isFinite(Number(n))
  )
    return "—";
  return (
    (Number(n) * (pct ? 100 : 1)).toLocaleString("zh-CN", {
      maximumFractionDigits: 4,
    }) + (pct ? "%" : "")
  );
}
export function verify(
  data: { version: string; time: number; id?: string },
  id: string,
  now: number,
) {
  if (
    data?.version !== "0.5.0" ||
    !Number.isSafeInteger(data.time) ||
    Math.abs(now - data.time) > 30000 ||
    (id && data.id !== id)
  )
    throw Error("报告已过期或任务不匹配");
}
export type Point = { x: string; y: number; other?: number };
export function histogram(values: number[]): Point[] {
  if (!values.length) return [];
  const lo = Math.min(...values),
    hi = Math.max(...values);
  const n = lo === hi ? 1 : Math.min(12, Math.ceil(Math.sqrt(values.length)));
  const step = lo === hi ? 1 : (hi - lo) / n;
  const out = Array.from({ length: n }, (_, i) => ({
    x: metric(lo + i * step) + " 起",
    y: 0,
  }));
  for (const v of values)
    out[Math.min(n - 1, Math.floor((v - lo) / step))]!.y++;
  return out;
}

const decisions: Record<string, string> = {
  cancel_first: "入场与撤单先后不明，模拟撤单",
  entry_then_stop: "入场与撤单、止损竞争，模拟入场后止损",
  stop_first: "止损优先",
  targets_first: "止盈优先（对照情景）",
  ignore_entry_targets: "入场分钟不计止盈",
  scale_out: "多级目标按顺序减仓",
  defer: "零量或流动性异常，暂缓退出",
  no_liquidity: "执行分钟无足够成交量，未成交",
};

export function executionNote(event: { decision?: string; reason?: string }) {
  return decisions[event.decision ?? event.reason ?? ""] ?? "执行顺序无法判定";
}

export function entryLabel(phase?: string) {
  if (phase === "open") return "开盘可执行";
  if (phase === "intrabar") return "分钟内触发";
  return "未确定触发时点";
}

export function incidentPage(items: unknown, page: number) {
  if (!Array.isArray(items) || page < 0 || !Number.isInteger(page)) return [];
  return items.slice(page * 8, page * 8 + 8);
}
