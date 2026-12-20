import type { Interval } from "./market";

export const names = [
  "趋势跟随",
  "趋势回调",
  "结构突破",
  "震荡区间",
  "假突破反转",
  "多周期共振",
];
export const fields = {
  capital: ["参考资金 · USDT", 1e9],
  risk: ["单笔风险上限 · %", 100],
  cap: ["单笔最大亏损 · USDT", 1e9],
  min_rr: ["每个目标最低净盈亏比", 100],
  notional: ["累计名义上限 · USDT", 1e9],
  leverage: ["名义倍数上限 · ≥1", 100],
  fee: ["每侧手续费 · %", 5],
  slip: ["每侧不利滑点 · %", 5],
  funding: ["全期资金费支出情景 · %", 10],
  max_rank: ["波动分位上限 · %", 100],
  max_active: ["最多同时有效 · 1–6", 6],
  minutes: ["有效上限 · 分钟", 60],
  tp1: ["TP1 减仓 · %", 100],
  tp2: ["TP2 减仓 · %", 100],
  tp3: ["TP3 减仓 · %", 100],
} as const;
export type Form = Partial<Record<keyof typeof fields, string>>;
export function profile(form: Form, enabled: string[]) {
  const values: Record<string, number | string> = {};
  for (const key of Object.keys(fields) as (keyof Form)[]) {
    const x = form[key]?.trim() ?? "",
      n = Number(x),
      whole = ["max_active", "minutes", "tp1", "tp2", "tp3"].includes(key);
    if (
      !/^(0|[1-9]\d{0,9})(\.\d{1,8})?$/.test(x) ||
      n <= 0 ||
      n > fields[key][1] ||
      (whole && !/^\d+$/.test(x)) ||
      (key === "leverage" && n < 1)
    )
      throw Error("请检查" + fields[key][0]);
    values[key] = whole ? n : x;
  }
  const { tp1, tp2, tp3, ...rest } = values;
  if (Number(tp1) + Number(tp2) + Number(tp3) !== 100)
    throw Error("减仓比例总和须为 100%");
  if (
    !enabled.length ||
    new Set(enabled).size !== enabled.length ||
    !enabled.every((x) => names.includes(x))
  )
    throw Error("请选择有效且不重复的策略");
  return { ...rest, shares: [tp1, tp2, tp3], enabled };
}
type Evidence = {
  direction: string;
  structure: string;
  volatility: string;
  indicators: Record<string, number>;
};
export type Ticket = {
  id: string;
  name: string;
  symbol: string;
  side: number;
  mode: string;
  exchange: string;
  condition: string;
  cancel: string;
  reason: string;
  grade: string;
  price: string;
  stop_basis: string;
  risk_version: string;
  funding: {
    indicative: string | null;
    settlement: number | null;
    settled: { fundingRate: string; fundingTime: number } | null;
  };

  warnings: string[];
  validation: string;
  published: number;
  market_time: number;
  signal: number;
  expires: number;
  available: number;
  plan: {
    entry: string;
    low: string;
    high: string;
    stop: string;
    targets: string[];
    target_basis: string;
    deviation: string;
  };
  risk: {
    quantity: string;
    notional: string;
    stop_loss: string;
    utilization: string;
    combined: string;
    combined_rr: string;
    shares: number[];
    assumptions: string;
    fee_pct: string;
    slip_pct: string;
    funding_pct: string;
    outcomes: {
      net_rr: string;
      gross_rr: string;
      full_net: string;
      quantity: string;
      partial_net: string;
    }[];
  };
  score: {
    total: number;
    note: string;
    parts: { label: string; points: number; weight: number; reason: string }[];
  };
  evidence: Record<string, Evidence>;
  algorithm: string;
  analysis: string;
  analysis_config: string;
  config: string;
  input_hash: string;
  versions: Record<Interval, string>;
  zone: number[];
  room: number;
};
export type RecordView = {
  snapshot: Ticket;
  state: string;
  updated: number;
  note: string;
};
export type Current = {
  time: number;
  ready: boolean;
  as_of: number;
  connection: string;
  configured: boolean;
  active: RecordView[];
  reasons: string[];
  candidates: {
    name: string;
    side: number;
    confirmed: boolean;
    expires: number;
    evidence: string;
  }[];
  direction?: string;
  regime?: string;
  config_version: string;
};
const live = ["等待入场", "已进入区间", "入场条件满足", "触及TP1", "触及TP2"];
const periods = ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"] as const;

// Reject implicit JavaScript conversions such as true, arrays or hexadecimal.
function numeric(x: unknown) {
  return (typeof x === "number" ||
    (typeof x === "string" && /^-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$/.test(x))) &&
    Number.isFinite(Number(x));
}

function units(value: string) {
  if (typeof value !== "string" || !/^\d+(?:\.\d{1,4})?$/.test(value))
    return NaN;
  const [whole, part = ""] = value.split(".");
  const n = Number(`${whole}${part.padEnd(4, "0")}`);
  return Number.isSafeInteger(n) ? n : NaN;
}

export function validRecord(row: RecordView): boolean {
  try {
    return checkRecord(row);
  } catch {
    // Malformed nested objects must never reach the UI or clipboard.
    return false;
  }
}

function checkRecord(row: RecordView): boolean {
  const t = row.snapshot,
    p = t.plan,
    r = t.risk;
  const numbers = [
    p.low,
    p.high,
    p.stop,
    ...p.targets,
    ...t.zone,
    t.room,
    p.deviation,
    t.price,
    r.combined,
    r.combined_rr,
    r.fee_pct,
    r.slip_pct,
    r.funding_pct,
    r.utilization,
    r.notional,
    r.quantity,
    r.stop_loss,
    ...r.outcomes.flatMap((x) => [
      x.net_rr,
      x.gross_rr,
      x.quantity,
      x.partial_net,
      x.full_net,
    ]),
  ];
  return (
    t.symbol === "BTC-USDT" &&
    t.exchange === "BingX" &&
    names.includes(t.name) &&
    /^[0-9a-f]{64}$/.test(t.id) &&
    t.algorithm === "0.4.0" &&
    t.analysis === "0.3.0" &&
    [1, -1].includes(t.side) &&
    t.published < t.expires &&
    t.published <= row.updated &&
    t.signal > 0 &&
    t.signal <= t.market_time &&
    t.market_time <= t.published &&
    t.published - t.market_time <= 10000 &&
    t.risk_version === "linear-1" &&
    [
      t.published,
      t.market_time,
      t.signal,
      t.available,
      t.expires,
      row.updated,
    ].every(Number.isSafeInteger) &&
    typeof t.analysis_config === "string" &&
    typeof t.config === "string" &&
    /^[a-f0-9]{64}$/.test(t.input_hash) &&
    Array.isArray(t.zone) &&
    Array.isArray(p.targets) &&
    Array.isArray(r.outcomes) &&
    [
      row.note,
      t.condition,
      t.reason,
      t.grade,
      t.mode,
      t.cancel,
      t.stop_basis,
      t.validation,
      t.score.note,
      p.target_basis,
      r.assumptions,
      ...t.warnings,
    ].every((x) => typeof x === "string") &&
    t.zone.length === 2 &&
    t.zone[0]! <= t.zone[1]! &&
    t.versions != null &&
    typeof t.versions === "object" &&
    r.shares.length === 3 &&
    r.shares.every((x) => Number.isInteger(x) && x > 0) &&
    r.shares.reduce((a, b) => a + b, 0) === 100 &&
    t.signal <= t.available &&
    t.available <= t.published &&
    numbers.every((x) => numeric(x) && Number(x) > 0) &&
    Number(r.utilization) <= 1 &&
    Number(r.fee_pct) <= fields.fee[1] &&
    Number(r.slip_pct) <= fields.slip[1] &&
    Number(r.funding_pct) <= fields.funding[1] &&
    units(r.quantity) === r.outcomes.reduce((n, x) => n + units(x.quantity), 0) &&
    (t.funding?.indicative == null || numeric(t.funding.indicative)) &&
    (t.funding?.settlement == null || Number.isSafeInteger(t.funding.settlement)) &&
    (t.funding?.settled == null ||
      (numeric(t.funding.settled.fundingRate) &&
        Number.isSafeInteger(t.funding.settled.fundingTime))) &&
    p.targets.length === 3 &&
    r.outcomes.length === 3 &&
    Number(p.low) <= Number(p.high) &&
    p.entry === (t.side === 1 ? p.high : p.low) &&
    (Number(t.side === 1 ? p.low : p.high) - Number(p.stop)) * t.side > 0 &&
    p.targets.every(
      (x, j) =>
        (Number(x) - Number(j ? p.targets[j - 1] : p.entry)) * t.side > 0,
    ) &&
    Number.isFinite(t.score.total) &&
    t.score.total >= 0 &&
    t.score.total <= 100 &&
    t.score.parts.length === 7 &&
    t.score.parts.reduce((n, x) => n + x.weight, 0) === 100 &&
    Math.abs(t.score.parts.reduce((n, x) => n + x.points, 0) - t.score.total) < 1e-6 &&
    t.score.parts.every(
      (x) =>
        Number.isFinite(x.points) &&
        Number.isFinite(x.weight) &&
        x.points >= 0 && x.points <= x.weight &&
        typeof x.reason === "string" &&
        typeof x.label === "string",
    ) &&
    Object.keys(t.evidence).length === 8 &&
    periods.every((k) => {
      const v = t.evidence[k];
      return typeof t.versions[k] === "string" && t.versions[k].length > 0 &&
        typeof v?.direction === "string" && typeof v.structure === "string" &&
        typeof v.volatility === "string" && Number.isFinite(v.indicators.adx) &&
        Number.isFinite(v.indicators.rvol);
    }) &&
    Array.isArray(t.warnings) &&
    t.warnings.length > 0 &&
    typeof row.state === "string"
  );
}
function usable(data: Current | undefined, now: number): data is Current {
  return Number.isSafeInteger(now) &&
    data?.ready === true && data.configured === true &&
    data.connection === "live" &&
    Number.isSafeInteger(data.time) && Number.isSafeInteger(data.as_of) &&
    now - data.time >= -5000 && now - data.time <= 10000 &&
    data.as_of <= data.time && now - data.as_of <= 12000;
}

export function currentCandidates(data: Current | undefined, now: number) {
  if (!usable(data, now) || !Array.isArray(data.candidates)) return [];
  return data.candidates.filter((item) =>
    names.includes(item.name) && [1, -1].includes(item.side) &&
    typeof item.confirmed === "boolean" && typeof item.evidence === "string" &&
    Number.isSafeInteger(item.expires) && item.expires > Math.max(now, data.time)
  );
}

export function currentRows(data: Current | undefined, now: number) {
  if (
    !usable(data, now) || !Array.isArray(data.active) ||
    data.active.length > 6 || !data.active.every(validRecord)
  )
    return [];
  return data.active.filter(
    (r) =>
      live.includes(r.state) &&
      r.updated <= data.time &&
      r.snapshot.expires > Math.max(now, data.time) &&
      r.snapshot.config === data.config_version,
  );
}
export function lines(
  rows: RecordView[],
  period: Interval,
  version: string,
  algorithm?: string,
  config?: string,
) {
  const t = rows.find(
    (x) =>
      validRecord(x) &&
      live.includes(x.state) &&
      x.snapshot.versions[period] === version &&
      x.snapshot.analysis === algorithm &&
      x.snapshot.analysis_config === config,
  )?.snapshot;
  if (!t || !version) return null;
  return {
    id: t.id,
    expires: t.expires,
    prices: [
      t.plan.low,
      t.plan.high,
      t.plan.stop,
      ...t.plan.targets,
      ...t.zone,
      t.room,
    ].map(Number),
  };
}
export const stamp = (v: number) => new Date(v).toLocaleString("zh-CN");
export const fmt = (x: string | number) =>
  Number(x).toLocaleString("en-US", { maximumFractionDigits: 8 });
export const side = (n: number) => (n === 1 ? "做多" : "做空");
export function sections(row: RecordView) {
  const t = row.snapshot,
    p = t.plan,
    r = t.risk;
  return [
    [
      "方向与状态",
      `BingX · BTC/USDT 永续  ${side(t.side)} · ${row.state}`,
      t.name + " · " + t.grade,
      row.note,
    ],
    [
      "入场条件",
      `${p.low} – ${p.high} USDT · ${t.mode}`,
      "保守价 " + p.entry + " · 最大偏离 " + p.deviation,
      t.condition,
    ],
    [
      "止损与目标",
      "止损 " + p.stop + " · " + t.stop_basis,
      ...p.targets.map(
        (x, i) =>
          `TP${i + 1}  ${x} · ${r.shares[i]}% · ${r.outcomes[i]?.quantity} BTC`,
      ),
      p.target_basis,
    ],
    [
      "收益情景",
      ...r.outcomes.map(
        (x, i) =>
          `TP${i + 1}  原始 ${fmt(x.gross_rr)} · 净盈亏比 ${fmt(x.net_rr)} · 全仓净收益 ${fmt(x.full_net)} USDT · 分批 ${fmt(x.partial_net)}`,
      ),
      `全计划净比 ${fmt(r.combined_rr)} · 情景收益 ${fmt(r.combined)} USDT`,
    ],
    [
      "参考风险",
      `${r.quantity} BTC · 名义 ${fmt(r.notional)} USDT`,
      `估计止损亏损 ${fmt(r.stop_loss)} USDT · 预算占用 ${fmt(+r.utilization * 100)}%`,
      `单侧手续费 ${r.fee_pct}% · 单侧滑点 ${r.slip_pct}% · 全期资金费 ${r.funding_pct}%`,
      r.assumptions,
      "发布时参考费率 " +
        (t.funding?.indicative != null
          ? fmt(Number(t.funding.indicative) * 100) + "%"
          : "不可用") +
        " · 下一结算 " +
        (t.funding?.settlement ? stamp(t.funding.settlement) : "不可用"),
      "上次结算 " +
        (t.funding?.settled
          ? fmt(Number(t.funding.settled.fundingRate) * 100) +
            "% · " +
            stamp(t.funding.settled.fundingTime)
          : "不可用") +
        " · 未来费率未知",
      t.validation,
    ],
    [
      "策略质量",
      t.score.total + " / 100 · " + t.score.note,
      ...t.score.parts.map(
        (x) => `${x.label} ${x.points}/${x.weight} · ${x.reason}`,
      ),
    ],
    [
      "多周期证据",
      ...Object.entries(t.evidence).map(
        ([k, v]) =>
          `${k}  ${v.direction} · ${v.structure} · ${v.volatility} · ADX ${fmt(v.indicators.adx!)} · RVOL ${fmt(v.indicators.rvol!)}`,
      ),
    ],
    [
      "技术依据",
      t.reason,
      `区域 ${t.zone.map(fmt).join(" – ")} · 对侧边界 ${fmt(t.room)}`,
    ],
    ["风险与失效", t.cancel, ...t.warnings],
    [
      "时间与版本",
      "行情 " + stamp(t.market_time) + " · 参考价 " + t.price,
      "确认 " + stamp(t.signal),
      "可用 " + stamp(t.available),
      "发布 " + stamp(t.published),
      "到期 " + stamp(t.expires),
      "策略 " + t.algorithm + " · 分析 " + t.analysis,
      "配置 " + t.config,
      "分析配置 " + t.analysis_config + " · 风控 " + t.risk_version,
      "15m 行情版本 " + t.versions["15m"],
      "编号 " + t.id,
      "输入 " + t.input_hash,
    ],
  ] as string[][];
}
export function copyText(row: RecordView, now: number) {
  if (
    !validRecord(row) ||
    !live.includes(row.state) ||
    !Number.isSafeInteger(now) ||
    now + 5000 < row.updated ||
    now >= row.snapshot.expires
  )
    throw Error("计划不可用");
  return sections(row)
    .map((x) => x.join("\n"))
    .join("\n\n");
}
