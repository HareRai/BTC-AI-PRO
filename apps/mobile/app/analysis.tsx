import { themedStyles, useTheme } from "../src/theme";
import { useContext, useState } from "react";
import { View, Text, Pressable, StyleSheet } from "react-native";
import { Page } from "../src/view";
import { Feed, direct } from "../src/feed";
import { intervals, type Interval } from "../src/market";
import { useReport } from "../src/useAnalysis";
import { AiPanel } from "../src/AiPanel";
import { LocalClosedAnalysis } from "../src/LocalClosedAnalysis";
import { OfflineDemo, type DemoScene } from "../src/OfflineDemo";
const fmt = (x: number | null | undefined) =>
  typeof x === "number" && Number.isFinite(x) ? x.toFixed(2) : "—";
export default function Screen() {
  const s = useStyles();
  const { colors } = useTheme();
  const { tick, mode } = useContext(Feed);
  const fallback = mode === "fallback";
  const [demo, setDemo] = useState<DemoScene>();
  const { data: r, error } = useReport(!demo && !direct && !fallback);
  const [key, select] = useState<Interval>("4h");
  const frame = r?.frames[key];
  if (demo) return (
    <Page title="离线演示">
      <OfflineDemo scene={demo} onScene={setDemo} onExit={() => setDemo(undefined)} />
    </Page>
  );
  return (
    <Page title="多周期分析">
      <Pressable
        accessibilityRole="button"
        style={[s.card, { minHeight: 48, padding: 12 }]}
        onPress={() => setDemo("plan")}
      >
        <Text style={[s.text, { color: colors.accent }]}>打开离线演示（模拟）</Text>
      </Pressable>
      <Text style={s.text}>BTC / USDT 永续　{tick?.price ?? "价格不可用"}</Text>
      {direct || fallback ? (
        <Text style={s.alert}>
          {fallback
            ? "项目后端暂不可用。当前仅显示 BingX 直连报价，暂停展示当前分析。"
            : "直连模式的实时行情独立显示。完整策略单、回测和AI报告仍需项目后端；本地收盘观察及实时准入核验可在下方打开。"}
        </Text>
      ) : !r || !frame ? (
        <Text style={s.alert}>{error ?? "正在核对已收盘行情…"}</Text>
      ) : (
        <>
          <View style={s.card}>
            <Text style={s.note}>
              正式分析 · {new Date(r.analysis_time).toLocaleString()}
            </Text>
            <Text
              style={[
                s.title,
                !r.analysis_validity || r.direction === "周期冲突"
                  ? s.alert
                  : { color: (r.trend_score ?? 0) < 0 ? colors.danger : colors.accent },
              ]}
            >
              {r.direction}
            </Text>
            <Text style={s.text}>
              综合分 {fmt(r.trend_score)}　方向一致度{" "}
              {fmt(r.direction_agreement)}
            </Text>
            <Text style={s.note}>
              有效权重 {r.weight_coverage}% · 一致度 −1 至 +1，分数不代表胜率
            </Text>
            {!!r.conflicts?.length && (
              <Text style={s.alert}>
                {r.critical_conflict
                  ? "关键周期冲突 · 暂停综合分"
                  : r.countertrend_periods?.length
                    ? "短期逆势 " +
                      r.countertrend_periods.join(" / ") +
                      " · 综合分折半"
                    : "周期分歧 · 综合分折半"}
                {"\n"}
                {r.conflicts.slice(0, 2).join("\n")}
              </Text>
            )}
            {!!r.missing.length && (
              <Text style={s.alert}>不可用周期 {r.missing.join(" / ")}</Text>
            )}
            <Text style={s.text}>
              4h · {r.frames["4h"].market_regime}　
              {r.frames["4h"].volatility?.level}
            </Text>
          </View>
          <Text style={s.title}>周期详情 · {key}</Text>
          <View style={s.card}>
            <Text style={s.note}>
              {frame.data_quality} · {frame.market_regime}
            </Text>
            {frame.analysis_reasons.map((x) => (
              <Text key={x} style={s.text}>
                {x}
              </Text>
            ))}
            {frame.risk_warnings.map((x) => (
              <Text key={x} style={s.alert}>
                {x}
              </Text>
            ))}
            {frame.analysis_validity && (
              <>
                {(["support_zones", "resistance_zones"] as const).map((k) =>
                  frame[k]
                    .filter((z) => z.active)
                    .slice(0, 2)
                    .map((z) => (
                      <Text key={k + z.low} style={s.text}>
                        {k === "support_zones" ? "支撑" : "阻力"}　{fmt(z.low)}{" "}
                        – {fmt(z.high)}　强度 {z.strength} ·{" "}
                        {z.reasons.join("、")}
                      </Text>
                    )),
                )}
                {[
                  ...(frame.market_structure.liquidity_references ?? []),
                  ...(frame.market_structure.supply_demand ?? []),
                ]
                  .filter((z) => z.active)
                  .slice(-4)
                  .map((z, j) => (
                    <Text key={"zone" + j} style={s.note}>
                      {z.kind} · {fmt(z.low)} – {fmt(z.high)}
                    </Text>
                  ))}
                {frame.market_structure.fibonacci && (
                  <Text style={s.note}>
                    摆动回撤 ·{" "}
                    {frame.market_structure.fibonacci.levels
                      .map((x) => fmt(x.ratio * 100) + "% " + fmt(x.price))
                      .join(" / ")}
                  </Text>
                )}
                <Text style={s.note}>
                  区域仅描述历史价格形态，无法确认实际挂单。
                </Text>
                {frame.divergences.slice(-3).map((d, j) => (
                  <Text key={j} style={s.note}>
                    {d.indicator} · {d.type} · {d.status}
                  </Text>
                ))}
              </>
            )}
          </View>
          <Text style={s.title}>八周期 · 点选查看详情</Text>
          {(Object.keys(intervals) as Interval[]).reverse().map((i) => {
            const f = r.frames[i],
              q = f.indicators;
            return (
              <Pressable
                key={i}
                accessibilityRole="button"
                accessibilityState={{ selected: i === key }}
                onPress={() => select(i)}
                style={[s.card, key === i && { borderColor: colors.accent }]}
              >
                <Text
                  style={[
                    s.text,
                    {
                      color: !f.analysis_validity
                        ? colors.warning
                        : f.trend.direction === 1
                          ? colors.accent
                          : f.trend.direction === -1
                            ? colors.danger
                            : colors.body,
                    },
                  ]}
                >
                  {i}　{f.trend.label}　强度 {fmt(f.trend_strength)}　
                  {f.analysis_validity ? "有效" : "暂停"}
                </Text>
                {f.analysis_validity ? (
                  <>
                    <Text style={s.note}>
                      RSI {fmt(q.rsi)}　MACD柱 {fmt(q.hist)}
                      {"\n"}ADX {fmt(q.adx)}　ATR {fmt(q.atrPct)}%
                    </Text>
                    <Text style={s.text}>
                      {f.market_structure.state} · {f.volume_analysis.state}
                    </Text>
                  </>
                ) : (
                  <Text style={s.alert}>{f.analysis_reasons.join(" · ")}</Text>
                )}
              </Pressable>
            );
          })}
          <Text style={s.title}>分析依据</Text>
          <Text selectable style={s.text}>
            {r.summary}
          </Text>
        </>
      )}
      {direct && <LocalClosedAnalysis />}
      {!direct && !fallback && <AiPanel />}
    </Page>
  );
}
const useStyles = themedStyles((colors) => StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    padding: 14,
    gap: 7,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: colors.border,
    marginVertical: 5,
  },
  title: { fontSize: 19, fontWeight: "700", color: colors.text, marginTop: 10 },
  text: { color: colors.body, fontSize: 15, lineHeight: 24 },
  note: { color: colors.muted, lineHeight: 22 },
  alert: { color: colors.warning, lineHeight: 23 },
}));
