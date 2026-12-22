import * as Crypto from "expo-crypto";
import * as SecureStore from "expo-secure-store";
import { aiKey } from "./aiAnalysis";

export type PendingAi = { request_id: string; snapshot_id: string; created_at: number };
type Scope = { origin: string; token: string };
const acceptWindowMs = 120_000;
// These writes can complete during a quick background/foreground transition.
// Drain an in-flight write for this scope before restoring from SecureStore.
const writes = new Map<string, Promise<void>>();

export async function pendingKey(device: Scope, study?: string) {
  const digest = await Crypto.digestStringAsync(
    Crypto.CryptoDigestAlgorithm.SHA256,
    JSON.stringify([device.origin, device.token, study ?? null]),
  );
  return "btc.ai.pending.v7." + digest;
}

export async function newPending(snapshot: string): Promise<PendingAi> {
  const bytes = await Crypto.getRandomBytesAsync(32);
  return {
    request_id: Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join(""),
    snapshot_id: snapshot,
    created_at: Date.now(),
  };
}

export async function loadPending(key: string): Promise<PendingAi | undefined> {
  await writes.get(key)?.catch(() => {});
  const raw = await SecureStore.getItemAsync(key);
  if (raw === null) return undefined;
  const p = JSON.parse(raw);
  if (!p || !aiKey(p.request_id) || !aiKey(p.snapshot_id) ||
      !Number.isSafeInteger(p.created_at) || p.created_at <= 0)
    throw Error("无法验证待确认的分析请求");
  return { request_id: p.request_id, snapshot_id: p.snapshot_id, created_at: p.created_at };
}

export function writePending(key: string, value?: PendingAi) {
  const previous = writes.get(key);
  const job = (previous?.catch(() => {}) ?? Promise.resolve()).then(() =>
    value ? SecureStore.setItemAsync(key, JSON.stringify(value)) : SecureStore.deleteItemAsync(key),
  );
  writes.set(key, job);
  function release() {
    if (writes.get(key) === job) writes.delete(key);
  }
  void job.then(release, release);
  return job;
}

// Call only after successful authenticated lookup returns no job; transport
// failures or offline time alone must never authorize another submission.
export const missingRequestExpired = (pending: PendingAi, now: number) =>
  now - pending.created_at >= acceptWindowMs;
