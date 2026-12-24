import { fresh, type Tick } from "./quote";

export const publicPriceSocketUrl = "wss://open-api-swap.bingx.com/swap-market";
export const publicPriceTopic = "BTC-USDT@lastPrice";
const maxFrame = 8192;
const subscription = JSON.stringify({ id: "btc-price-display", reqType: "sub", dataType: publicPriceTopic });

type Event = { status: "connecting" | "live" | "rest"; tick?: Tick; clock?: number };
type Decoder = (data: number[]) => string | null;

export function parsePublicTick(body: string, now: number): Tick | undefined {
  if (!body || body.length > maxFrame) return;
  try {
    const x = JSON.parse(body) as {
      code?: unknown;
      dataType?: unknown;
      data?: { s?: unknown; E?: unknown; c?: unknown } | null;
    } | null;
    if (!x || (x.code !== undefined && x.code !== 0) || x.dataType !== publicPriceTopic) return;
    const t = x.data;
    if (t?.s !== "BTC-USDT" || typeof t.E !== "number" || !fresh(t.E, now)) return;
    if (typeof t.c !== "number" && typeof t.c !== "string") return;
    const price = String(t.c);
    if (!/^\d{1,12}(\.\d{1,12})?$/.test(price) || Number(price) <= 0) return;
    return { price, time: t.E };
  } catch { return; }
}

// One foreground-only public connection. Heartbeats do not count as a fresh quote.
export function openPublicPrice(
  decoder: Decoder,
  event: (value: Event) => void,
  connect: (url: string) => WebSocket = (url) => new WebSocket(url),
  now: () => number = Date.now,
) {
  let socket: WebSocket | undefined;
  let done = false;
  let pending: ReturnType<typeof setTimeout> | undefined;
  let timeout: ReturnType<typeof setTimeout> | undefined;
  let backoff = 2000;
  let latest = 0;
  const disposeSocket = () => {
    clearTimeout(timeout);
    const old = socket;
    socket = undefined;
    if (!old) return;
    old.onopen = old.onclose = old.onerror = old.onmessage = null;
    try { old.close(); } catch { /* socket already retired */ }
  };
  function retry() {
    if (done || pending !== undefined) return;
    disposeSocket();
    event({ status: "rest" });
    const delay = backoff;
    backoff = Math.min(backoff * 2, 30000);
    pending = setTimeout(() => { pending = undefined; start(); }, delay);
  }
  function start() {
    if (done) return;
    event({ status: "connecting" });
    try {
      const current = connect(publicPriceSocketUrl);
      socket = current;
      current.binaryType = "arraybuffer";
      const stillCurrent = () => !done && socket === current;
      const arm = () => {
        clearTimeout(timeout);
        timeout = setTimeout(() => { if (stillCurrent()) retry(); }, 8000);
      };
      arm();
      current.onopen = () => {
        if (!stillCurrent()) return;
        try { current.send(subscription); } catch { retry(); }
      };
      current.onerror = current.onclose = () => { if (stillCurrent()) retry(); };
      current.onmessage = ({ data }: { data: unknown }) => {
        if (!stillCurrent()) return;
        try {
          let message: string | null = null;
          if (typeof data === "string") message = data;
          else if (data instanceof ArrayBuffer && data.byteLength <= maxFrame) {
            message = decoder(Array.from(new Uint8Array(data)));
          }
          if (message === "Ping") {
            try { current.send("Pong"); } catch { retry(); }
            return;
          }
          if (!message) return;
          const at = now();
          const tick = parsePublicTick(message, at);
          if (!tick || tick.time <= latest) return;
          latest = tick.time;
          backoff = 2000;
          arm();
          event({ status: "live", tick, clock: at });
        } catch { /* malformed binary frame: REST remains available */ }
      };
    } catch { retry(); }
  }
  start();
  return () => {
    done = true;
    clearTimeout(pending);
    disposeSocket();
  };
}
