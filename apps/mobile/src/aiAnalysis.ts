// All paths and visible fields are generated from a bounded, versioned service response.
export const aiKey = (x: unknown): x is string =>
  typeof x === "string" && /^[0-9a-f]{64}$/.test(x);

type Obj = Record<string, unknown>;
const object = (x: unknown): x is Obj =>
  typeof x === "object" && x !== null && !Array.isArray(x);
const label = (x: unknown, max: number): x is string =>
  typeof x === "string" &&
  x.length > 0 &&
  x.length <= max &&
  !/[\u0000-\u0008\u000e-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/.test(x);
const timestamp = (x: unknown): x is number =>
  typeof x === "number" && Number.isSafeInteger(x) && x > 0 && x <= 8.64e15;
const count = (x: unknown): x is number =>
  typeof x === "number" && Number.isSafeInteger(x) && x >= 0;
const budget = (x: unknown): x is string =>
  typeof x === "string" && /^(0|[1-9][0-9]{0,13})(\.[0-9]{1,12})?$/.test(x);
const optional = (x: unknown, n: number): x is string | null => x === null || label(x, n);
const safeId = (x: unknown): x is string =>
  typeof x === "string" && /^[a-z][a-z0-9_.:-]{0,63}$/.test(x);
const version = (x: unknown): x is string =>
  typeof x === "string" && /^[a-zA-Z0-9_.-]{1,60}$/.test(x);
const invalid = () => Error("报告响应不符合格式，未展示");

export type AiReport = {
  report_id: string;
  snapshot_id: string;
  schema_version: string;
  prompt_version: string;
  provider: "local" | "openai" | "mock";
  model: string | null;
  generated_at: number;
  data_as_of: number;
  expires_at: number;
  validation_status: "rule" | "verified" | "fallback";
  fallback_reason: string | null;
  sections: { id: string; title: string; text: string }[];
  source_references: string[];
};
export function aiReport(input: unknown): AiReport {
  if (
    !object(input) ||
    !aiKey(input.report_id) ||
    !aiKey(input.snapshot_id) ||
    input.schema_version !== "ai-report-1" ||
    !version(input.prompt_version) ||
    (input.provider !== "local" && input.provider !== "openai" && input.provider !== "mock") ||
    !optional(input.model, 128) ||
    !timestamp(input.generated_at) ||
    !timestamp(input.data_as_of) ||
    !timestamp(input.expires_at) ||
    input.data_as_of > input.generated_at ||
    !(
      (input.provider === "local" &&
        ((input.validation_status === "rule" && input.fallback_reason === null) ||
          (input.validation_status === "fallback" && label(input.fallback_reason, 256)))) ||
      (input.provider !== "local" && input.validation_status === "verified" &&
        input.fallback_reason === null && label(input.model, 128))
    ) ||
    !optional(input.fallback_reason, 256) ||
    !Array.isArray(input.sections) ||
    !input.sections.length ||
    input.sections.length > 64
  ) throw invalid();
  const seen = new Set<string>();
  const sections = input.sections.map((s: unknown) => {
    if (!object(s) || !safeId(s.id) || seen.has(s.id) || !label(s.title, 160) || !label(s.text, 4000))
      throw invalid();
    seen.add(s.id);
    return { id: s.id, title: s.title, text: s.text };
  });
  if (
    !Array.isArray(input.source_references) ||
    input.source_references.length !== seen.size ||
    new Set(input.source_references).size !== seen.size ||
    !input.source_references.every((x) => typeof x === "string" && seen.has(x))
  ) throw invalid();
  return {
    report_id: input.report_id,
    snapshot_id: input.snapshot_id,
    schema_version: input.schema_version,
    prompt_version: input.prompt_version,
    provider: input.provider,
    model: input.model,
    generated_at: input.generated_at,
    data_as_of: input.data_as_of,
    expires_at: input.expires_at,
    validation_status: input.validation_status,
    fallback_reason: input.fallback_reason,
    sections,
    source_references: input.source_references.slice(),
  };
}
export type AiStatus = {
  provider: "local" | "openai" | "mock";
  enabled: boolean;
  model: string | null;
  reason: string | null;
  usage: { requests: number; daily_remaining: string; monthly_remaining: string; simulated: number; real: number };
  cache_ttl_seconds: number;
};
export function aiStatus(input: unknown): AiStatus {
  if (
    !object(input) ||
    (input.provider !== "local" && input.provider !== "openai" && input.provider !== "mock") ||
    typeof input.enabled !== "boolean" ||
    !optional(input.model, 128) ||
    !optional(input.reason, 256) ||
    !count(input.cache_ttl_seconds) ||
    !object(input.usage) ||
    !count(input.usage.requests) ||
    !count(input.usage.simulated) ||
    !count(input.usage.real) ||
    !budget(input.usage.daily_remaining) ||
    !budget(input.usage.monthly_remaining)
  ) throw invalid();
  return {
    provider: input.provider,
    enabled: input.enabled,
    model: input.model,
    reason: input.reason,
    cache_ttl_seconds: input.cache_ttl_seconds,
    usage: {
      requests: input.usage.requests,
      daily_remaining: input.usage.daily_remaining,
      monthly_remaining: input.usage.monthly_remaining,
      simulated: input.usage.simulated,
      real: input.usage.real,
    },
  };
}
const states = ["queued", "running", "complete", "cancelled", "failed"] as const;
export type AiJob = {
  id: string;
  state: (typeof states)[number];
  report_id: string | null;
  reason: string | null;
};
export function aiJob(input: unknown): AiJob {
  if (
    !object(input) ||
    !aiKey(input.id) ||
    typeof input.state !== "string" ||
    !states.some((x) => x === input.state) ||
    (input.report_id !== null && !aiKey(input.report_id)) ||
    (input.state === "complete" && !aiKey(input.report_id)) ||
    !optional(input.reason, 256)
  ) throw invalid();
  return { id: input.id, state: input.state as AiJob["state"], report_id: input.report_id, reason: input.reason };
}
export function aiHistory(input: unknown, before?: number) {
  if (
    !object(input) ||
    !Array.isArray(input.items) ||
    input.items.length > 20 ||
    (input.next !== null &&
      (!timestamp(input.next) || (before !== undefined && input.next >= before)))
  ) throw invalid();
  const items = input.items.map(aiReport);
  if (new Set(items.map((x) => x.report_id)).size !== items.length) throw invalid();
  return { items, next: input.next };
}
export const activeAiJob = (job?: AiJob) =>
  job?.state === "queued" || job?.state === "running";
export const freshAiReport = (r: AiReport | undefined, now: number) =>
  !!r && r.generated_at <= now + 5000 && now < r.expires_at;
export const mayRequestAi = (s?: AiStatus) => s?.enabled === true && s.provider === "openai";
export const aiProviderLabel = (p: AiReport["provider"]) =>
  p === "openai" ? "OpenAI 辅助解释" : p === "mock" ? "模拟 AI，仅测试" : "本地量化报告";

// Prevent duplicate taps before React commits a render. Invalidation also rejects
// late promises even when a fetch/native layer misses the abort signal.
export class AiRequestGate {
  private current?: AbortController;
  begin() {
    if (this.current) return;
    return (this.current = new AbortController());
  }
  owns(ctrl: AbortController) {
    return this.current === ctrl;
  }
  valid(ctrl: AbortController) {
    return this.owns(ctrl) && !ctrl.signal.aborted;
  }
  finish(ctrl: AbortController) {
    if (this.current === ctrl) this.current = undefined;
  }
  reset() {
    this.current?.abort();
    this.current = undefined;
  }
}
