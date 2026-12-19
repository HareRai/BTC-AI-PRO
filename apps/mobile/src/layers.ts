import type { Interval } from "./market";
type Area = {
  low: number;
  high: number;
  active: boolean;
  strength: number;
  reasons: string[];
};
type Point = Record<string, number | null>;
export type Frame = {
  timeframe: Interval;
  analysis_validity: boolean;
  data_quality: string;
  analysis_time: number;
  trend: { label: string; direction?: number };
  trend_strength: number | null;
  market_regime: string;
  volatility: { level?: string };
  volume_analysis: { state?: string };
  indicators: Point;
  analysis_reasons: string[];
  risk_warnings: string[];
  market_structure: {
    state?: string;
    pivots?: { confirmation_bar: number; label: string }[];
    breaks?: { time: number; type: string }[];
  };
  divergences: {
    status: string;
    indicator: string;
    type: string;
    confirmation_bar: number;
  }[];
  support_zones: Area[];
  resistance_zones: Area[];
  series?: Point[];
};
export function layerData(f: Frame) {
  const points = f.series;
  if (
    !points ||
    !Array.isArray(points) ||
    !points.length ||
    points.length > 500 ||
    !points.every(
      (q, j) =>
        Number.isSafeInteger(q.time) &&
        (j === 0 || Number(q.time) > Number(points[j - 1]?.time)) &&
        Number.isFinite(q.volume) &&
        Number.isFinite(q.close) &&
        Object.values(q).every((v) => v === null || Number.isFinite(v)),
    )
  )
    throw Error();
  const zones = [f.support_zones, f.resistance_zones].flatMap((a, j) =>
    a
      .filter(
        (z) =>
          z.active &&
          Number.isFinite(z.low) &&
          z.low > 0 &&
          z.high >= z.low &&
          Number.isFinite(z.high),
      )
      .slice(0, 2)
      .map((z) => [Number(z.low), Number(z.high), j]),
  );
  const markers = [
    ...(f.market_structure.pivots ?? []).map((x) => [
      x.confirmation_bar / 1000,
      x.label,
      0,
    ]),
    ...(f.market_structure.breaks ?? []).map((x) => [x.time / 1000, x.type, 0]),
    ...f.divergences
      .filter((x) => x.status === "已确认")
      .map((x) => [x.confirmation_bar / 1000, x.indicator + " " + x.type, 1]),
  ].filter(
    ([t, label]) =>
      Number.isSafeInteger(t) &&
      typeof label === "string" &&
      /^(HH|HL|LL|LH|EH|EL|high|low|BOS|CHoCH|(rsi|macd|obv) (常规|隐藏)[顶底]背离)$/.test(
        label,
      ),
  );
  return { points, zones, markers };
}
