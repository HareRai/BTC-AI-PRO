import { useContext, type ReactNode } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import Feather from "@expo/vector-icons/Feather";
import { Feed, direct } from "./feed";

const mint = "#75E9CB",
  white = "#F1F6FC",
  muted = "#A7B7CA",
  amber = "#FFBA72";
function Page({ title, children }: { title: string; children: ReactNode }) {
  return (
    <SafeAreaView
      edges={["top", "left", "right"]}
      style={{ flex: 1, backgroundColor: "#0A111C" }}
    >
      <ScrollView contentContainerStyle={s.page}>
        <View style={s.line}>
          <Text style={s.brand}>
            BTC <Text style={{ color: mint }}>AI PRO</Text>
          </Text>
          <Text style={s.note}>v0.1.0</Text>
        </View>
        <Text style={s.title}>{title}</Text>
        {children}
      </ScrollView>
    </SafeAreaView>
  );
}
function Row({ label, value }: { label: string; value: string }) {
  return (
    <View style={[s.line, s.row]}>
      <Text style={s.note}>{label}</Text>
      <Text selectable style={s.value}>
        {value}
      </Text>
    </View>
  );
}
export function QuotePage({ market = false }: { market?: boolean }) {
  const { tick, error, clock, lag, health } = useContext(Feed);
  const color = tick ? mint : error ? amber : muted;
  return (
    <Page title={market ? "行情详情" : "市场概览"}>
      <View style={[s.panel, { borderTopColor: color }]}>
        <View style={s.line}>
          <View style={s.pair}>
            <Text style={s.coin}>₿</Text>
            <Text style={s.bold}>BTC / USDT</Text>
          </View>
          <Text style={{ color }}>
            ● {tick ? "已连接" : error ? "暂不可用" : "连接中"}
          </Text>
        </View>
        <Text style={[s.note, { marginTop: 26 }]}>
          BingX 永续合约 · 最新成交价
        </Text>
        <Text selectable numberOfLines={1} adjustsFontSizeToFit style={s.price}>
          {tick
            ? tick.price.replace(/^\d+/, (x) =>
                x.replace(/\B(?=(\d{3})+(?!\d))/g, ","),
              )
            : "—"}
        </Text>
        <Text style={s.note}>USDT</Text>
        {error && (
          <Text accessibilityLiveRegion="polite" style={s.alert}>
            {error}，将自动重试。
          </Text>
        )}
      </View>
      <View style={s.panel}>
        <Text style={[s.bold, { marginBottom: 12 }]}>
          {market ? "行情时间" : "数据连接"}
        </Text>
        <Row
          label="行情来源"
          value={direct ? "BingX 公开接口" : "BingX · 项目后端"}
        />
        <Row
          label="后端状态"
          value={direct ? "未配置 · 直连模式" : (health ?? "检查中")}
        />
        <Row
          label="数据时间"
          value={tick ? new Date(tick.time).toLocaleString("zh-CN") : "—"}
        />
        <Row
          label="距今"
          value={
            tick
              ? Math.max(0, (clock - tick.time) / 1000).toFixed(1) + " 秒"
              : "—"
          }
        />
        <Row label="请求耗时" value={lag === undefined ? "—" : lag + " ms"} />
        {market && (
          <Row
            label="交易所 UTC"
            value={tick ? new Date(tick.time).toISOString() : "—"}
          />
        )}
      </View>
      <Text style={s.note}>
        正常时每 5 秒刷新，超过 15 秒隐藏价格。仅展示公开行情，不连接交易账户。
      </Text>
    </Page>
  );
}
export function Pending({ title, info }: { title: string; info: string }) {
  return (
    <Page title={title}>
      <View style={s.panel}>
        <Feather name="lock" size={24} color={muted} />
        <Text style={[s.bold, { marginVertical: 14 }]}>功能尚未开放</Text>
        <Text style={s.note}>{info}</Text>
      </View>
    </Page>
  );
}
export function Settings() {
  return (
    <Page title="设置">
      <View style={s.panel}>
        <Row label="品种" value="BTC-USDT 永续" />
        <Row label="价格通道" value={direct ? "BingX 直连" : "项目后端"} />
        <Row
          label="显示时区"
          value={Intl.DateTimeFormat().resolvedOptions().timeZone}
        />
        <Row label="交易权限" value="无" />
        <Row label="付费 AI" value="未启用" />
      </View>
      <Text style={s.note}>本版本仅显示连接配置，无需填写交易密钥。</Text>
    </Page>
  );
}
const s = StyleSheet.create({
  page: { padding: 20, gap: 16, paddingBottom: 40 },
  line: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    flexWrap: "wrap",
    gap: 6,
  },
  brand: { fontSize: 15, fontWeight: "900", letterSpacing: 1.3, color: white },
  title: { fontSize: 27, fontWeight: "700", color: white, marginTop: 8 },
  panel: {
    backgroundColor: "#111F30",
    borderRadius: 20,
    borderWidth: 1,
    borderColor: "#25354A",
    padding: 18,
  },
  pair: { flexDirection: "row", alignItems: "center", gap: 9 },
  coin: {
    backgroundColor: "#FFB661",
    color: "#2A1801",
    fontSize: 18,
    textAlign: "center",
    width: 30,
    lineHeight: 30,
    borderRadius: 15,
    fontWeight: "800",
  },
  bold: { color: white, fontSize: 16, fontWeight: "700" },
  note: { color: muted, fontSize: 13, lineHeight: 21 },
  value: {
    color: white,
    fontSize: 14,
    fontVariant: ["tabular-nums"],
    flexShrink: 1,
  },
  price: {
    fontVariant: ["tabular-nums"],
    fontSize: 42,
    fontWeight: "700",
    color: white,
    marginVertical: 5,
  },
  row: {
    paddingVertical: 11,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderColor: "#354256",
  },
  alert: { color: amber, marginTop: 12 },
});
