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
    (x.closed &&
      (!Number.isSafeInteger(x.requested) ||
        !Number.isSafeInteger(x.updated) ||
        Number(x.requested) < time + step ||
        Number(x.updated) < Number(x.requested))) ||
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

// A later exchange check can revise a previously closed candle.
// Let the chart request a new snapshot instead of retaining that obsolete bar.
type Bar = ReturnType<typeof parseBar>;
export function revised(previous: Bar[], incoming: Bar[]) {
  return incoming.some((next) => {
    const old = previous.find((r) => r.time === next.time && r.closed);
    return (
      !!old &&
      (old.open !== next.open ||
        old.close !== next.close ||
        old.high !== next.high ||
        old.low !== next.low ||
        old.volume !== next.volume)
    );
  });
}
