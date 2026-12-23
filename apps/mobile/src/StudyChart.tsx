import { useTheme } from "./theme";
import { useState } from "react";
import { View, Text, Pressable, ScrollView } from "react-native";
import type { Point } from "./research";
import { metric } from "./research";

// Native scrolling, no remote scripts. Keep touch indexes bound to the visible series.
export function StudyChart({
  points,
  bars = false,
}: {
  points: Point[];
  bars?: boolean;
}) {
  const { colors } = useTheme();
  const [zoom, setZoom] = useState(1);
  const [focus, setFocus] = useState(0);
  const [width, setWidth] = useState(290);
  if (!points.length)
    return <Text style={{ color: colors.muted }}>样本不足，暂无图表</Text>;
  const stride = Math.max(1, Math.ceil(points.length / 360));
  const visible = points.filter(
    (_, i) => i % stride === 0 || i === points.length - 1,
  );
  const v = visible.flatMap((p) => [p.y, p.other ?? p.y]);
  const low = Math.min(...v, ...(bars ? [0] : [])),
    high = Math.max(...v, ...(bars ? [0] : []));
  const py = (n: number) => 12 + (115 * (high - n)) / (high - low || 1);
  const dx = Math.max(bars ? 12 : 4, (width - 24) / visible.length) * zoom;
  const selected = visible[Math.min(focus, visible.length - 1)]!;
  return (
    <View
      style={{ marginVertical: 12 }}
      onLayout={(e) => setWidth(e.nativeEvent.layout.width)}
    >
      <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
        <Text style={{ color: colors.body, flex: 1 }}>
          {selected.x} {metric(selected.y)}{" "}
          {selected.other != null ? " · 基准 " + metric(selected.other) : ""}
        </Text>
        {[1, 2, 4].map((z) => (
          <Pressable key={z} onPress={() => setZoom(z)} style={{ padding: 8 }}>
            <Text style={{ color: z === zoom ? colors.accent : colors.muted }}>
              {z}×
            </Text>
          </Pressable>
        ))}
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator>
        <View
          style={{
            width: visible.length * dx + 16,
            height: 158,
            backgroundColor: colors.background,
          }}
        >
          {[12, 69, 127].map((y) => (
            <View
              key={y}
              style={{
                position: "absolute",
                top: y,
                left: 0,
                right: 0,
                height: 1,
                backgroundColor: colors.chartGrid,
              }}
            />
          ))}
          {visible.map((p, i) => {
            const prev = visible[i - 1];
            const line = (y: number, last: number, color: string) => {
              const delta = py(y) - py(last),
                len = Math.hypot(delta, dx);
              return (
                <View
                  style={{
                    position: "absolute",
                    height: 2,
                    left: 8 + (i - 0.5) * dx - len / 2,
                    top: (py(y) + py(last)) / 2,
                    width: len,
                    backgroundColor: color,
                    transform: [{ rotate: Math.atan2(delta, dx) + "rad" }],
                  }}
                />
              );
            };
            return (
              <View
                key={i}
                pointerEvents="none"
                style={{
                  position: "absolute",
                  left: 0,
                  top: 0,
                  right: 0,
                  bottom: 0,
                }}
              >
                {bars ? (
                  <View
                    style={{
                      position: "absolute",
                      left: 8 + i * dx,
                      width: dx * 0.75,
                      top: Math.min(py(0), py(p.y)),
                      height: Math.max(1, Math.abs(py(p.y) - py(0))),
                      backgroundColor: p.y < 0 ? colors.danger : colors.accent,
                    }}
                  />
                ) : (
                  prev && line(p.y, prev.y, colors.accent)
                )}
                {p.other != null &&
                  prev?.other != null &&
                  line(p.other, prev.other, colors.warning)}
              </View>
            );
          })}
          <View
            style={{
              position: "absolute",
              left: 8 + Math.min(focus, visible.length - 1) * dx,
              top: 4,
              height: 132,
              width: 1,
              backgroundColor: colors.chartGrid,
            }}
          />
          <Pressable
            accessibilityLabel="点按查看数值"
            style={{
              position: "absolute",
              left: 0,
              top: 0,
              right: 0,
              bottom: 0,
            }}
            onPress={(e) =>
              setFocus(
                Math.max(0, Math.round((e.nativeEvent.locationX - 8) / dx)),
              )
            }
          />
        </View>
      </ScrollView>
      <Text style={{ color: colors.muted, fontSize: 11 }}>
        低 {metric(low)} · 高 {metric(high)}　水平拖动，点按取值
        {stride > 1 ? " · 抽样显示" : ""}
      </Text>
    </View>
  );
}
