import { useEffect, useRef, useState } from "react";
import { AppState, Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { requireOptionalNativeModule } from "expo";
import * as Notifications from "expo-notifications";
import { fresh } from "./quote";
import { normalizeWatchPrice, shortWatchDurations } from "./shortWatchInput";

type Direction = "above" | "below";
type WatchState = { state: string; message: string; price?: string; time?: number };
type Bridge = {
  status(): WatchState;
  start(value: string, direction: Direction, minutes: number): string | null;
  stop(): boolean;
};
const idle: WatchState = { state: "idle", message: "当前没有本机盯盘任务" };

export function ShortWatchPanel() {
  // Lookup lazily, so a build without this Android module can still open Settings.
  const [native] = useState(() => Platform.OS === "android" ? requireOptionalNativeModule<Bridge>("BtcShortWatch") : null);
  const [watch, setWatch] = useState<WatchState>(idle);
  const [input, setInput] = useState("");
  const [direction, setDirection] = useState<Direction>("above");
  const [minutes, setMinutes] = useState<(typeof shortWatchDurations)[number]>(30);
  const [hint, setHint] = useState("");
  const [starting, setStarting] = useState(false);
  const locked = useRef(false);
  const disposed = useRef(false);
  const running = watch.state === "running";
  const busy = running || starting;
  useEffect(() => {
    disposed.current = false;
    if (!native) return;
    const refresh = () => {
      if (AppState.currentState !== "active") return;
      try { setWatch(native.status()); } catch { setWatch(idle); }
    };
    refresh();
    const timer = setInterval(refresh, 1_000);
    const sub = AppState.addEventListener("change", refresh);
    return () => { disposed.current = true; clearInterval(timer); sub.remove(); };
  }, [native]);

  async function start() {
    if (!native || locked.current || running) return;
    const target = normalizeWatchPrice(input);
    if (!target) { setHint("请输入大于 0 的 USDT 价位，例如 65000"); return; }
    locked.current = true;
    setStarting(true);
    setHint("");
    try {
      if (Number(Platform.Version) >= 33) {
        // Create the channels before requesting permission on recent Android versions.
        await Notifications.setNotificationChannelAsync("btc-short-watch-running-v1", {
          name: "短时盯盘状态", importance: Notifications.AndroidImportance.LOW,
        });
        await Notifications.setNotificationChannelAsync("btc-short-watch-price-v1", {
          name: "本机 BTC 价格提醒", importance: Notifications.AndroidImportance.DEFAULT,
        });
        let permission = await Notifications.getPermissionsAsync();
        if (!permission.granted && permission.canAskAgain)
          permission = await Notifications.requestPermissionsAsync();
        if (!permission.granted) {
          if (!disposed.current) setHint("未开启通知，暂不开始。可在安卓设置中允许通知。");
          return;
        }
      }
      if (disposed.current || AppState.currentState !== "active") return;
      const error = native.start(target, direction, minutes);
      setHint(error ?? "启动请求已提交，以通知栏和下方状态为准");
    } catch {
      if (!disposed.current) setHint("暂时无法启动，请检查安卓通知设置");
    } finally {
      locked.current = false;
      if (!disposed.current) setStarting(false);
    }
  }

  return (
    <View style={styles.panel}>
      <Text style={styles.title}>手机短时盯盘</Text>
      <Text style={styles.note}>
        只看 BingX 的 BTC 永续最新成交价，不需要服务器。达到价位提醒一次；到时自动停止。
        锁屏可尝试运行，强制停止、从最近任务划掉或系统省电可能中断。
      </Text>
      {!native ? (
        <Text style={styles.note}>此安装包未包含手机盯盘功能。</Text>
      ) : <>
        <TextInput
          style={styles.input}
          accessibilityLabel="提醒价位 USDT"
          editable={!busy}
          value={input}
          onChangeText={setInput}
          keyboardType="decimal-pad"
          maxLength={25}
          placeholder="提醒价位（USDT）"
          placeholderTextColor="#A7B7CA"
        />
        <View style={styles.row}>
          {(["above", "below"] as const).map((value) => (
            <Pressable key={value} disabled={busy} onPress={() => setDirection(value)}
              accessibilityRole="button" accessibilityState={{ selected: direction === value, disabled: busy }} style={styles.button}>
              <Text style={direction === value ? styles.accent : styles.note}>{value === "above" ? "达到或高于" : "达到或低于"}</Text>
            </Pressable>
          ))}
        </View>
        <View style={styles.row}>
          {shortWatchDurations.map((value) => (
            <Pressable key={value} disabled={busy} onPress={() => setMinutes(value)}
              accessibilityRole="button" accessibilityState={{ selected: minutes === value, disabled: busy }} style={styles.button}>
              <Text style={minutes === value ? styles.accent : styles.note}>{value} 分钟</Text>
            </Pressable>
          ))}
        </View>
        <Pressable accessibilityRole="button" disabled={starting} style={styles.button} onPress={() => {
          if (running) {
            try { setHint(native.stop() ? "停止请求已提交" : "当前没有运行中的盯盘"); }
            catch { setHint("暂时无法停止，可从通知栏停止盯盘"); }
          } else void start();
        }}>
          <Text style={styles.accent}>{starting ? "启动中…" : running ? "停止盯盘" : "开始盯盘"}</Text>
        </Pressable>
        <Text accessibilityLiveRegion="polite" style={styles.note}>{watch.message}{typeof watch.time === "number" && watch.price && fresh(watch.time, Date.now()) ? " · " + watch.price + " USDT" : ""}</Text>
        {hint && <Text accessibilityLiveRegion="polite" style={styles.note}>{hint}</Text>}
      </>}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: { backgroundColor: "#13202C", padding: 16, gap: 8, borderRadius: 12 },
  title: { color: "#F1F6FC", fontSize: 16, fontWeight: "600" },
  note: { color: "#A7B7CA", lineHeight: 20 },
  input: { color: "#F1F6FC", backgroundColor: "#0A111C", minHeight: 48, paddingHorizontal: 12 },
  row: { flexDirection: "row", flexWrap: "wrap" },
  button: { minHeight: 48, paddingHorizontal: 10, justifyContent: "center" },
  accent: { color: "#75E9CB", fontWeight: "600" },
});
