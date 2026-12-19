// Only validated numbers and a boolean cross into the chart.
export function parseBar(raw: unknown, interval: string, step: number) {
  const x = raw as Record<string, unknown>;
  const number = (v: unknown) => {
    if (
      (typeof v !== "string" && typeof v !== "number") ||
      !/^\d+(\.\d+)?$/.test(String(v)) ||
      !Number.isFinite(+v)
    )
      throw Error("数值异常");
    return +v;
  };
  const time = number(x.time),
    open = number(x.open),
    high = number(x.high),
    low = number(x.low),
    close = number(x.close),
    volume = number(x.volume);
  if (
    x.symbol !== "BTC-USDT" ||
    x.interval !== interval ||
    time < 1500000000000 ||
    time > Date.now() + 5000 ||
    (time - (interval === "1w" ? 345600000 : 0)) % step ||
    x.end !== time + step ||
    typeof x.closed !== "boolean" ||
    low <= 0 ||
    low > Math.min(open, close) ||
    high < Math.max(open, close) ||
    x.quality !== (x.closed ? "confirmed" : "forming")
  )
    throw Error("K 线异常");
  return {
    time: time / 1000,
    open,
    high,
    low,
    close,
    volume,
    closed: x.closed,
  };
}
