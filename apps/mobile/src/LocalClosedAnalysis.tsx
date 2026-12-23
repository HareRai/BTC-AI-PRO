import { useCallback, useEffect, useState } from "react";
import { AppState, Platform, Pressable, Text, type ViewProps } from "react-native";
import { requireNativeView, requireOptionalNativeModule } from "expo";
import { useFocusEffect } from "expo-router";
import { useTheme } from "./theme";

const module = Platform.OS === "android" ? requireOptionalNativeModule<{available(): boolean}>("BtcLocalAnalysis") : null;
let NativePane: ReturnType<typeof requireNativeView<ViewProps & {dark: boolean}>> | undefined;
try {
  if (module?.available()) NativePane = requireNativeView<ViewProps & {dark: boolean}>("BtcLocalAnalysis");
} catch { /* Ordinary app builds without assets keep the existing backend path. */ }

export function LocalClosedAnalysis() {
  const { colors, colorScheme } = useTheme();
  const [opened, setOpened] = useState(false);
  const [focused, setFocused] = useState(false);
  const [active, setActive] = useState(AppState.currentState === "active");
  useFocusEffect(useCallback(() => {
    setFocused(true);
    return () => { setFocused(false); setOpened(false); };
  }, []));
  useEffect(() => {
    const sub = AppState.addEventListener("change", s => {
      setActive(s === "active");
      if (s !== "active") setOpened(false);
    });
    return () => sub.remove();
  }, []);
  if (!NativePane) return null;
  return <>
    <Pressable accessibilityRole="button" onPress={() => setOpened(v => !v)}
      style={{ minHeight: 48, padding: 14, backgroundColor: colors.surface, borderRadius: 10 }}>
      <Text style={{ color: colors.accent }}>{opened ? "关闭本地收盘观察" : "手机本地分析（真实收盘行情）"}</Text>
    </Pressable>
    {opened && focused && active && <>
      <Text style={{ color: colors.warning, lineHeight: 24 }}>本地收盘观察及前台实时准入核验；尚未开放真实策略单。实时价格由原主界面行情通道独立提供。</Text>
      <NativePane dark={colorScheme === "dark"} style={{ height: 680, width: "100%" }} />
    </>}
  </>;
}
