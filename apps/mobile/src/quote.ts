export type Tick = { price: string; time: number };
export const maxAge = 15_000;
export const exchange =
  "https://open-api.bingx.com/openApi/swap/v2/quote/price?symbol=BTC-USDT";
export function backendBase(origin: string) {
  const parts = /^https:\/\/([a-z0-9.-]+)(?::(\d{1,5}))?\/?$/i.exec(origin);
  const host = parts?.[1];
  const port = parts?.[2] === undefined ? 443 : Number(parts[2]);
  const label = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i;
  if (
    !host ||
    host.length > 253 ||
    !host.split(".").every((x) => label.test(x)) ||
    port < 1 || port > 65535
  )
    throw Error("服务地址无效，仅支持 HTTPS 源站");
  return "https://" + host.toLowerCase() + (port === 443 ? "" : ":" + port);
}
export function endpoint(origin: string) {
  return origin ? backendBase(origin) + "/api/v1/market/ticker" : exchange;
}
export function fresh(time: number, now: number) {
  return (
    Number.isSafeInteger(time) &&
    time > 1500000000000 &&
    now - time <= maxAge &&
    time - now <= 5000
  );
}
export function parse(payload: unknown, direct: boolean, now: number): Tick {
  if (!payload || typeof payload !== "object") throw Error("行情不可用");
  const obj = payload as Record<string, unknown>;
  if (direct && obj.code !== 0)
    throw Error(obj.code === 100410 ? "行情请求受限" : "行情接口异常");
  const data = (direct ? obj.data : obj) as Record<string, unknown> | null;
  if (
    !data ||
    data.symbol !== "BTC-USDT" ||
    (!direct && data.source !== "BingX")
  )
    throw Error("数据来源异常");
  if (typeof data.time !== "number" || !fresh(data.time, now))
    throw Error("行情过期或设备时间异常");
  if (typeof data.price !== "string" && typeof data.price !== "number")
    throw Error("价格无效");
  const price = String(data.price);
  if (!/^\d{1,12}(\.\d{1,12})?$/.test(price) || Number(price) <= 0)
    throw Error("价格无效");
  return { price, time: data.time };
}

// Display-only arbitration for one foreground generation. Neither the quote
// watermark nor the push receipt is used as a strategy/admission input.
export class DirectQuoteGate {
  private latest?: Tick;
  private latestTransport?: "REST" | "WSS";
  private push?: { wall: number; elapsed: number };

  freshPublic(wall: number, elapsed: number) {
    const receipt = this.push;
    return !!(receipt && this.latest && fresh(this.latest.time, wall) &&
      wall >= receipt.wall && wall - receipt.wall < 8000 &&
      elapsed >= receipt.elapsed && elapsed - receipt.elapsed < 8000);
  }

  observe(tick: Tick, transport: "REST" | "WSS", wall: number, elapsed: number) {
    if (!fresh(tick.time, wall) || !Number.isFinite(elapsed)) return false;
    // Preserve the existing preference for a genuinely current push stream
    // when an already in-flight REST reply arrives.
    if (transport === "REST" && this.freshPublic(wall, elapsed)) return false;
    // Never move the accepted exchange time backwards, even if the UI has
    // expired its previous tick. A conflicting same-time price is not newer.
    if (this.latest && (tick.time < this.latest.time ||
        (tick.time === this.latest.time &&
          (tick.price !== this.latest.price ||
            (transport === "WSS" && this.latestTransport === "WSS"))))) return false;
    this.latest = { ...tick };
    this.latestTransport = transport;
    this.push = transport === "WSS" ? { wall, elapsed } : undefined;
    return true;
  }

  disconnect() {
    const hadPush = this.push !== undefined;
    this.push = undefined;
    return hadPush;
  }
}
