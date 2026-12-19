export type Tick = { price: string; time: number };
export const maxAge = 15_000;
export const exchange =
  "https://open-api.bingx.com/openApi/swap/v2/quote/price?symbol=BTC-USDT";
export function endpoint(origin: string) {
  if (!origin) return exchange;
  if (!/^https:\/\/[a-z0-9.-]+(:\d+)?\/?$/i.test(origin))
    throw Error("服务地址配置错误");
  return origin.replace(/\/$/, "") + "/api/v1/market/ticker";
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
