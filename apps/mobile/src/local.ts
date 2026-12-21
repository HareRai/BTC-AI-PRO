import * as N from "expo-notifications";
import * as SecureStore from "expo-secure-store";
import { AppState } from "react-native";
import { signature, type Notice, type Preferences } from "./notices";

N.setNotificationHandler({
  handleNotification: async (n) => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: n.request.content.data?.sound === true,
    shouldSetBadge: false,
  }),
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
export async function local(
  items: Notice[],
  p: Preferences,
  valid: () => boolean,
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
    if (!valid() || AppState.currentState !== "active") return;
    if (saved.includes(key) || !p[m.category] || m.expires <= Date.now())
      continue;
    await N.scheduleNotificationAsync({
      identifier: "btc-" + key,
      content: {
        title: "BTC AI Pro",
        body: "收到新的行情分析消息，打开应用查看。",
        data: { message: m.id, sent: m.sent, sound: p.sound },
        sound: p.sound ? "default" : false,
      },
      trigger: { channelId: id },
    });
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
