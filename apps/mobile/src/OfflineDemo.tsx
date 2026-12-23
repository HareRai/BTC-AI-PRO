import { Pressable, StyleSheet, Text, View } from "react-native";
import { themedStyles } from "./theme";
import { fixture } from "./demoFixture";

export const demoScenes = [
  ["plan", "示例策略单"],
  ["wait", "条件不足"],
  ["stale", "行情过期"],
] as const;
export type DemoScene = (typeof demoScenes)[number][0];

export function OfflineDemo({
  scene, onScene, onExit,
}: {
  scene: DemoScene;
  onScene: (scene: DemoScene) => void;
  onExit: () => void;
}) {
  const s = useStyles();
  const stale = scene === "stale";
  const plan = scene === "plan" ? fixture.plan : undefined;
  return (
    <>
      <View style={s.notice} accessibilityRole="summary">
        <Text style={s.warning}>模拟 · 非实时行情</Text>
        <Text style={s.text}>内置测试数据，仅演示界面和风控状态。点位不是 USDT，不可用于交易。</Text>
      </View>
      <Pressable style={s.button} accessibilityRole="button" onPress={onExit}>
        <Text style={s.action}>退出演示，回到正常分析</Text>
      </Pressable>
      <View style={s.options} accessibilityRole="radiogroup">
        {demoScenes.map(([id, label]) => (
          <Pressable
            key={id} accessibilityRole="radio"
            accessibilityState={{ checked: scene === id }}
            style={[s.button, scene === id && s.selected]} onPress={() => onScene(id)}
          >
            <Text style={scene === id ? s.action : s.text}>{label}</Text>
          </Pressable>
        ))}
      </View>
      <View style={s.card}>
        <Text style={s.heading}>模拟 · 八周期分析</Text>
        <Text style={s.note}>{stale ? "示例数据过期，方向和指标已隐藏。" : "方向、RSI 与 ADX 来自合成测试样本。"}</Text>
        {fixture.frames.map(({ period, direction, rsi, adx }) => (
          <View key={period} style={s.row}>
            <Text style={s.heading}>{period}</Text>
            <Text style={stale ? s.note : s.text}>{stale ? "不可用" : `${direction}  ·  RSI ${rsi}  ·  ADX ${adx}`}</Text>
          </View>
        ))}
      </View>
      <View style={s.card}>
        {plan ? (
          <>
            <Text style={s.heading}>模拟策略单 · {plan.name} · {plan.direction}</Text>
            <Text style={s.note}>单位：演示点位（不是 BTC 报价）</Text>
            <Text style={s.text}>入场区间：{plan.entry.join(" – ")}</Text>
            <Text style={s.warning}>止损：{plan.stop}</Text>
            <Text style={s.text}>分批止盈：{plan.targets.join(" / ")}</Text>
            <Text style={s.text}>扣除模拟成本后的综合盈亏比：{plan.r}</Text>
            <Text style={s.note}>示例有效期：{plan.validFor} 分钟。过期或触发失效条件后，不再作为有效策略展示。</Text>
            <Text style={s.warning}>仅供演示，不能复制为策略或执行。</Text>
          </>
        ) : (
          <>
            <Text style={s.warning}>模拟 · 观望，不生成策略单</Text>
            <Text style={s.text}>{stale ? "行情过期触发风控阻断。须等数据恢复后重新评估。" : "示例中入场条件不足。先等确认，不为了出单而降低标准。"}</Text>
          </>
        )}
      </View>
    </>
  );
}

const useStyles = themedStyles((c) => StyleSheet.create({
  notice: { backgroundColor: c.surface, borderColor: c.warning, borderWidth: 1, padding: 14, borderRadius: 12, gap: 6 },
  card: { backgroundColor: c.surface, borderColor: c.border, borderWidth: 1, padding: 14, borderRadius: 14, gap: 8 },
  options: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  button: { backgroundColor: c.control, borderWidth: 1, borderColor: c.border, paddingHorizontal: 12, paddingVertical: 9, minHeight: 48, justifyContent: "center", borderRadius: 9 },
  selected: { backgroundColor: c.selected, borderColor: c.accent },
  row: { borderTopWidth: StyleSheet.hairlineWidth, borderColor: c.border, paddingTop: 8, flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", gap: 7 },
  heading: { color: c.text, fontWeight: "700", fontSize: 16 },
  text: { color: c.body, fontSize: 14, lineHeight: 22 },
  note: { color: c.muted, fontSize: 13, lineHeight: 21 },
  action: { color: c.accent, fontWeight: "700" },
  warning: { color: c.warning, fontWeight: "700", lineHeight: 22 },
}));
