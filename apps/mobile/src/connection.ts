import { backendBase, endpoint, fresh, parse, type Tick } from "./quote";

export type PriceMode = "backend" | "direct" | "fallback";
export type PriceSnapshot = {
  mode: PriceMode;
  tick?: Tick;
  error?: string;
  backendIssue?: string;
  clock: number;
  lag?: number;
};
type Transport = typeof fetch;
type Clock = () => number;

function ensureActive(signal: AbortSignal) {
  if (signal.aborted) throw Error("请求已取消");
}

// Public checks only. Device credentials never enter this module.
async function payload(
  url: string,
  signal: AbortSignal,
  request: Transport,
  unavailable: string,
): Promise<unknown> {
  ensureActive(signal);
  let response, result;
  try {
    response = await request(url, {
      signal,
      redirect: "error",
      credentials: "omit",
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    ensureActive(signal);
    throw Error(url === endpoint("") ? "BingX 网络请求失败" : "后端网络或 HTTPS 证书异常");
  }
  ensureActive(signal);
  if (!response.ok) throw Error(unavailable);
  // Some native transports follow redirects regardless of RequestInit.
  if (response.redirected || (response.url && response.url !== url))
    throw Error("服务地址重定向，已拒绝响应");
  try {
    result = await response.json();
  } catch {
    ensureActive(signal);
    throw Error("行情服务返回格式异常");
  }
  ensureActive(signal);
  return result;
}

async function within<T>(
  parent: AbortSignal,
  seconds: number,
  work: (signal: AbortSignal) => Promise<T>,
): Promise<T> {
  ensureActive(parent);
  const ctrl = new AbortController();
  const cancel = () => ctrl.abort();
  parent.addEventListener("abort", cancel);
  const timer = setTimeout(cancel, seconds * 1000);
  try {
    const result = await work(ctrl.signal);
    ensureActive(parent);
    if (ctrl.signal.aborted) throw Error("服务请求超时");
    return result;
  } catch (error) {
    ensureActive(parent);
    if (ctrl.signal.aborted) throw Error("服务请求超时");
    throw error;
  } finally {
    clearTimeout(timer);
    parent.removeEventListener("abort", cancel);
  }
}

async function health(
  origin: string,
  signal: AbortSignal,
  request: Transport,
): Promise<string> {
  const base = backendBase(origin);
  const body = (await payload(base + "/health", signal, request, "后端健康检查失败")) as
    | { status?: unknown; version?: unknown }
    | null;
  if (
    body?.status !== "up" ||
    typeof body.version !== "string" ||
    !/^(0\.7\.\d{1,4}|1\.0\.\d{1,4})(?:-[a-z0-9.]{1,30})?$/.test(body.version)
  )
    throw Error("后端版本不兼容或健康状态无效");
  return body.version;
}

async function quote(
  origin: string,
  signal: AbortSignal,
  request: Transport,
  now: Clock,
) {
  const start = now();
  const body = await payload(
    endpoint(origin),
    signal,
    request,
    origin ? "后端行情未就绪" : "BingX 行情暂不可用",
  );
  const clock = now();
  return { tick: parse(body, !origin, clock), clock, lag: clock - start };
}

export async function probeBackend(
  input: string,
  signal: AbortSignal,
  request: Transport = fetch,
  now: Clock = Date.now,
) {
  const origin = input.trim();
  if (!origin) throw Error("请输入 HTTPS 后端地址");
  const base = backendBase(origin);
  return within(signal, 8, async (ctrl) => {
    const version = await health(origin, ctrl, request);
    const ready = (await payload(base + "/ready", ctrl, request, "后端已连接，但行情未就绪")) as
      | { status?: unknown; time?: unknown }
      | null;
    if (ready?.status !== "live" || typeof ready.time !== "number" || !fresh(ready.time, now()))
      throw Error("后端已连接，但就绪行情无效或过期");
    return { version, ...(await quote(origin, ctrl, request, now)) };
  });
}

function message(error: unknown) {
  return error instanceof Error && /[\u4e00-\u9fa5]/.test(error.message)
    ? error.message
    : "网络或接口异常";
}

// One instance per active foreground generation. Backend retry is independent
// of the five-second public price cadence and never changes the saved origin.
export function marketReader(
  origin: string,
  request: Transport = fetch,
  now: Clock = Date.now,
) {
  let retryAt = 0;
  let backoff = 5000;
  let problem: string | undefined;
  return async (signal: AbortSignal): Promise<PriceSnapshot> => {
    ensureActive(signal);
    if (origin && now() >= retryAt) {
      try {
        const result = await within(signal, 8, async (ctrl) => {
          await health(origin, ctrl, request);
          return quote(origin, ctrl, request, now);
        });
        retryAt = 0;
        backoff = 5000;
        problem = undefined;
        return { ...result, mode: "backend" };
      } catch (error) {
        ensureActive(signal);
        problem = message(error);
        retryAt = now() + backoff;
        backoff = Math.min(60000, backoff * 2);
      }
    }
    const mode = origin ? "fallback" : "direct";
    try {
      const result = await within(signal, 5, (ctrl) => quote("", ctrl, request, now));
      return { ...result, mode, backendIssue: problem };
    } catch (error) {
      ensureActive(signal);
      return { mode, clock: now(), backendIssue: problem, error: message(error) };
    }
  };
}
