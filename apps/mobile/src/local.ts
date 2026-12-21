import * as N from "expo-notifications";
import * as SecureStore from "expo-secure-store";
import { AppState } from "react-native";
import { canInterrupt, signature, type Notice, type Preferences } from "./notices";

const presentations = new Map<string, () => Preferences | undefined>();
N.setNotificationHandler({
  handleNotification: async (n) => {
    const p = presentations.get(n.request.identifier)?.();
    presentations.delete(n.request.identifier);
    return {
      shouldShowBanner: !!p,
      shouldShowList: !!p,
      shouldPlaySound: p?.sound === true,
      shouldSetBadge: false,
    };
  },
});
async function channel(p: Preferences) {
  const id = "btc-" + Number(p.sound) + Number(p.vibration);
  await N.setNotificationChannelAsync(id, {
    name:
      "行情 · " + (p.sound ? "声音" : "无声") + (p.vibration ? "及振动" : ""),
    importance: N.AndroidImportance.HIGH,
    enableVibrate: p.vibration,
    sound: p.sound ? "default" : null,
    lockscreenVisibility: N.AndroidNotificationVisibility.PRIVATE,
  });
  return id;
}
export async function permission(p?: Preferences) {
  if (p) {
    await channel(p);
    await N.requestPermissionsAsync();
  }
  const x = await N.getPermissionsAsync();
  return x.granted ? "已授权" : x.canAskAgain ? "待授权" : "已拒绝或撤销";
}
const ledger = "btc.monitor.local.v6";
let pending = Promise.resolve();
export function local(
  items: Notice[],
  p: Preferences,
  current: () => Preferences | undefined,
) {
  // Serialize ledger read/modify/write even when foreground sessions overlap.
  const task = pending.then(() => deliver(items, p, current));
  pending = task.catch(() => {});
  return task;
}
async function deliver(
  items: Notice[],
  p: Preferences,
  current: () => Preferences | undefined,
) {
  if (
    !p.local ||
    !items.length ||
    !p.enabled ||
    (await permission()) !== "已授权"
  )
    return;
  const saved: string[] = JSON.parse(
    (await SecureStore.getItemAsync(ledger)) ?? "[]",
  );
  const id = await channel(p);
  for (const m of items) {
    const key = signature(m);
    if (saved.includes(key)) continue;
    const latest = current();
    if (!latest || AppState.currentState !== "active") return;
    if (
      latest.local &&
      latest.sound === p.sound &&
      latest.vibration === p.vibration &&
      canInterrupt(m, latest, Date.now())
    ) {
      const identifier = "btc-" + key;
      if (presentations.size >= 64) {
        const oldest = presentations.keys().next().value;
        if (oldest) presentations.delete(oldest);
      }
      // Also re-evaluate when the OS calls back to present the notification.
      presentations.set(identifier, () => {
        const prefs = current();
        return prefs?.local &&
          AppState.currentState === "active" &&
          canInterrupt(m, prefs, Date.now())
          ? prefs
          : undefined;
      });
      try {
        await N.scheduleNotificationAsync({
          identifier,
          content: {
            title: "BTC AI Pro",
            body: "收到新的行情分析消息，打开应用查看。",
            data: { message: m.id, sent: m.sent, sound: latest.sound },
            sound: latest.sound ? "default" : false,
          },
          trigger: { channelId: id },
        });
      } catch (error) {
        presentations.delete(identifier);
        throw error;
      }
    }
    // Consume quiet/expired items without changing the server inbox.
    saved.push(key);
    await SecureStore.setItemAsync(ledger, JSON.stringify(saved.slice(-48)));
  }
}
export function listen(open: (id: number, sent: number) => void) {
  const handle = (r: N.NotificationResponse | null) => {
    const d = r?.notification.request.content.data;
    if (
      d &&
      typeof d.message === "number" &&
      Number.isSafeInteger(d.message) &&
      d.message > 0 &&
      typeof d.sent === "number" &&
      Number.isSafeInteger(d.sent)
    ) {
      N.clearLastNotificationResponse();
      open(d.message, d.sent);
    }
  };
  const sub = N.addNotificationResponseReceivedListener(handle);
  handle(N.getLastNotificationResponse());
  return () => sub.remove();
}
