import { backendBase, parse, type Tick } from "./quote";

export type StreamStatus = "connecting" | "live" | "rest";
type Event = { status: StreamStatus; tick?: Tick };

export function marketSocket(
  origin: string,
  publish: (event: Event) => void,
  connect = (url: string) => new WebSocket(url),
  now = Date.now,
) {
  const url = "wss://" + backendBase(origin).slice("https://".length) + "/api/v1/market/ws";
  let connection: WebSocket | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let stopped = false;
  let backoff = 2000;

  function close() {
    clearTimeout(timer);
    const ws = connection;
    connection = undefined; // Ignore callbacks from a retired socket, even after native close.
    if (ws) {
      try {
        ws.close();
      } catch {
        // A retired native connection must not prevent REST or cleanup.
      }
    }
  }
  function retry() {
    close();
    if (stopped) return;
    publish({ status: "rest" });
    timer = setTimeout(start, backoff);
    backoff = Math.min(60000, backoff * 2);
  }
  function start() {
    if (stopped) return;
    publish({ status: "connecting" });
    try {
      const ws = connect(url);
      connection = ws;
      timer = setTimeout(retry, 8000);
      ws.onclose = ws.onerror = () => {
        if (connection === ws) retry();
      };
      ws.onmessage = ({ data }) => {
        if (connection !== ws || typeof data !== "string" || data.length > 4096) return;
        let event: Event;
        try {
          const value = JSON.parse(data);
          if (value?.status === "live") {
            event = { status: "live", tick: parse(value.ticker, false, now()) };
          } else if (value?.status === "unavailable" && ["stale", "not_ready"].includes(value.reason)) {
            event = { status: "rest" };
          } else return;
        } catch {
          return;
        }
        clearTimeout(timer);
        timer = setTimeout(retry, 20000);
        backoff = 2000;
        publish(event);
      };
    } catch {
      retry();
    }
  }
  start();
  return () => {
    stopped = true;
    close();
  };
}
