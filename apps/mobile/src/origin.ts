import * as SecureStore from "expo-secure-store";
import { backendBase, endpoint } from "./quote";

const key = "btc.private.origin.v6";
export const fixed = process.env.EXPO_PUBLIC_API_URL?.trim() ?? "";
function load() {
  if (fixed) return fixed;
  try {
    const value = SecureStore.getItem(key) ?? "";
    endpoint(value);
    return value;
  } catch {
    return "";
  }
}
// Resolve once per launch so in-flight requests cannot cross origins.
export const origin = load();
export async function storeOrigin(input: string) {
  if (fixed) throw Error("此版本已绑定服务地址");
  const value = input.trim() ? backendBase(input.trim()) : "";
  if (!value) await SecureStore.deleteItemAsync(key);
  else await SecureStore.setItemAsync(key, value);
}
