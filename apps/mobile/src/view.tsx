import { origin, fixed, storeOrigin } from "./origin";
import { Plans } from "./plans";
import { Pressable, TextInput } from "react-native";
import { MonitorCard } from "./Monitor";
import { ShortWatchPanel } from "./ShortWatchPanel";
import { AiSettings } from "./AiPanel";
import { Brief, RiskForm } from "./StrategyPanel";
import { Chart } from "./Chart";
import { request, labels } from "./market";
import { useEffect, useState, useContext, useRef, type ReactNode } from "react";
import { AppState, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import Feather from "@expo/vector-icons/Feather";
import Constants from "expo-constants";
import { Feed, direct } from "./feed";
import { probeBackend, type PriceSnapshot } from "./connection";

const mint = "#75E9CB",
  white = "#F1F6FC",
  muted = "#A7B7CA",
  amber = "#FFBA72";
export function Page({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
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
          <Text style={s.note}>v{Constants.expoConfig?.version ?? "—"}</Text>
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
function backendStatus({ mode, tick, backendIssue }: PriceSnapshot) {
  return mode === "direct"
    ? "未配置 · 直连模式"
    : mode === "fallback"
      ? "不可用 · " + (backendIssue ?? "后台监控状态未知")
      : tick
        ? "行情已就绪"
        : "检查中";
}
export function QuotePage({ market = false }: { market?: boolean }) {
  const snapshot = useContext(Feed);
  const { tick, error, clock, lag, mode } = snapshot;
  const fallback = mode === "fallback";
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
            ● {tick ? (fallback ? "直连备用" : "已连接") : error ? "暂不可用" : "连接中"}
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
      {mode !== "backend" ? (
        <Text style={s.note}>
          {fallback
            ? "项目后端暂不可用。备用直连仅显示最新成交价，不代表后端监控仍在运行。"
            : "直连仅提供最新成交价。综合行情与 K 线需配置 HTTPS 后端。"}
        </Text>
      ) : market ? (
        <Chart />
      ) : (
        <>
          <MonitorCard />
          <Brief />
          <Overview />
        </>
      )}
      <View style={s.panel}>
        <Text style={[s.bold, { marginBottom: 12 }]}>
          {market ? "行情时间" : "数据连接"}
        </Text>
        <Row
          label="行情来源"
          value={mode === "backend" ? "BingX · 项目后端" : "BingX 公开接口"}
        />
        <Row
          label="后端状态"
          value={backendStatus(snapshot)}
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
        <Row label="报价传输" value={snapshot.transport ?? "—"} />
        {mode === "backend" && snapshot.stream && (
          <Row
            label="WSS 状态"
            value={snapshot.stream === "live" ? "正常" : snapshot.stream === "connecting" ? "连接中 · REST 可用" : "暂不可用 · 已使用 REST"}
          />
        )}
        <Row label="REST 请求耗时" value={lag === undefined ? "—" : lag + " ms"} />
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
  const { device } = useContext(Plans);
  const feed = useContext(Feed);
  const [address, setAddress] = useState(origin);
  const [notice, show] = useState("");
  const [checking, setChecking] = useState(false);
  const probe = useRef<AbortController | undefined>(undefined);
  useEffect(() => () => probe.current?.abort(), []);
  function edit(value: string) {
    probe.current?.abort();
    setChecking(false);
    setAddress(value);
    show("");
  }
  async function testBackend() {
    probe.current?.abort();
    const ctrl = new AbortController();
    probe.current = ctrl;
    setChecking(true);
    show("");
    try {
      const result = await probeBackend(address, ctrl.signal);
      if (!ctrl.signal.aborted)
        show("连接通过 · 后端 v" + result.version + " · BingX 行情已就绪（仅公开接口）");
    } catch (error) {
      if (!ctrl.signal.aborted)
        show(error instanceof Error ? error.message : "无法连接 HTTPS 后端");
    } finally {
      if (!ctrl.signal.aborted) setChecking(false);
    }
  }
  return (
    <Page title="设置">
      <View style={s.panel}>
        <Row label="品种" value="BTC-USDT 永续" />
        <Row label="配置通道" value={direct ? "BingX 直连" : "项目后端"} />
        <Row label="后端状态" value={backendStatus(feed)} />
        {feed.mode === "fallback" && (
          <Text style={s.note}>当前使用备用直连。仅提供公开成交价，后端监控状态未知。</Text>
        )}
        <Row
          label="显示时区"
          value={Intl.DateTimeFormat().resolvedOptions().timeZone}
        />
        <Row label="交易权限" value="无" />
        <Text style={s.note}>当前服务 · {origin || "直连 BingX"}</Text>
        {!fixed && (
          <>
            <Text style={s.note}>
              仅使用自己管理的 HTTPS
              服务，留空恢复直连。凭据绑定原地址。更换地址前请先停用原风险配置。
            </Text>
            <TextInput
              accessibilityLabel="专用后端 HTTPS 地址"
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
              editable={!device}
              maxLength={255}
              style={[
                s.value,
                { minHeight: 48, backgroundColor: "#091424", padding: 10 },
              ]}
              value={address}
              onChangeText={edit}
            />
            <Pressable
              accessibilityRole="button"
              disabled={checking || !address.trim()}
              style={{ paddingVertical: 14 }}
              onPress={() => void testBackend()}
            >
              <Text style={{ color: checking || !address.trim() ? muted : mint }}>
                {checking ? "正在测试…" : "测试 HTTPS 连接"}
              </Text>
            </Pressable>
            <Pressable
              accessibilityRole="button"
              disabled={!!device || checking}
              style={{ paddingVertical: 14 }}
              onPress={() =>
                void storeOrigin(address)
                  .then(() => show("已保存。完全退出应用并重新打开后生效。"))
                  .catch(() => show("地址无效或无法保存，仅支持 HTTPS 源站。"))
              }
            >
              <Text style={{ color: device ? muted : mint }}>保存服务地址</Text>
            </Pressable>
            {!!notice && <Text style={s.note} accessibilityLiveRegion="polite">{notice}</Text>}
          </>
        )}
      </View>
      <ShortWatchPanel />
      <AiSettings />
      {direct ? (
        <Text style={s.note}>风险设置需连接专用 HTTPS 后端。</Text>
      ) : (
        <>
          <MonitorCard settings />
          <RiskForm />
        </>
      )}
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

type Part = {
  data: Record<string, number | string> | null;
  time: number;
  received: number;
  state: string;
  source: string;
};
type Summary = {
  ticker: Part;
  premiumIndex: Part;
  quality: { state: string };
  price: Part;
};
function Overview() {
  const [value, set] = useState<Summary>();
  const [error, setError] = useState("");
  useEffect(() => {
    let current: AbortController | undefined,
      timer: ReturnType<typeof setTimeout> | undefined;
    async function poll() {
      const ctrl = new AbortController();
      current = ctrl;
      try {
        const body = await request("overview", ctrl);
        if (
          body.symbol !== "BTC-USDT" ||
          !body.price ||
          !body.ticker ||
          !body.premiumIndex
        )
          throw Error();
        if (!ctrl.signal.aborted) {
          set(body);
          setError("");
        }
      } catch {
        if (ctrl === current) {
          set(undefined);
          setError("后端请求失败，正在重试");
        }
      } finally {
        if (ctrl === current) timer = setTimeout(poll, 6000);
      }
    }
    function stop() {
      clearTimeout(timer);
      current?.abort();
      current = undefined;
    }
    const sub = AppState.addEventListener("change", (s) => {
      stop();
      set(undefined);
      if (s === "active") void poll();
    });
    if (AppState.currentState !== "background") void poll();
    return () => {
      stop();
      sub.remove();
    };
  }, []);
  if (!value)
    return <Text style={s.alert}>{error || "正在获取综合行情…"}</Text>;
  const { ticker: t, premiumIndex: p, quality: q } = value;
  const num = (x: Part, k: string) => {
    const n = x.data?.[k];
    return (x.state === "live" || x.state === "delayed") &&
      n !== undefined &&
      /^-?\d+(\.\d+)?$/.test(String(n)) &&
      Number.isFinite(Number(n))
      ? Number(n)
      : undefined;
  };
  const show = (v?: number) =>
    v === undefined
      ? "不可用"
      : v.toLocaleString("en-US", { maximumFractionDigits: 8 });
  const note = (x: Part) =>
    (labels[x.state] ?? "状态未知") +
    (x.received
      ? " · REST 接收 " + new Date(x.received).toLocaleTimeString("zh-CN")
      : "");
  const rate = num(p, "lastFundingRate"),
    next = num(p, "nextFundingTime"),
    change = num(t, "priceChangePercent");
  return (
    <>
      <Text style={{ color: q.state === "live" ? mint : amber }}>
        行情服务 · {labels[q.state] ?? "状态未知"} ·{" "}
        {value.price.source ?? "等待成交"}
      </Text>
      <View style={s.panel}>
        <View style={s.line}>
          <Text style={s.bold}>24 小时</Text>
          <Text
            style={[
              s.bold,
              {
                color:
                  change === undefined ? muted : change < 0 ? "#FF7286" : mint,
              },
            ]}
          >
            {change === undefined
              ? "不可用"
              : (change > 0 ? "+" : "") + show(change) + "%"}
          </Text>
        </View>
        <Text style={s.note}>{note(t)}</Text>
        <Row label="最高价" value={show(num(t, "highPrice"))} />
        <Row label="最低价" value={show(num(t, "lowPrice"))} />
        <Row label="成交量 · BTC" value={show(num(t, "volume"))} />
        <Row label="成交额 · USDT" value={show(num(t, "quoteVolume"))} />
      </View>
      <View style={s.panel}>
        <Text style={s.bold}>合约数据</Text>
        <Text style={s.note}>{note(p)}</Text>
        <Row label="标记价格" value={show(num(p, "markPrice"))} />
        <Row label="指数价格" value={show(num(p, "indexPrice"))} />
        <Row
          label="资金费率"
          value={rate === undefined ? "不可用" : show(rate * 100) + "%"}
        />
        <Row
          label="下次结算"
          value={
            next && next > Date.now()
              ? new Date(next).toLocaleString("zh-CN")
              : "不可用"
          }
        />
        <Row label="持仓量" value="不可用 · 单位待核实" />
      </View>
    </>
  );
}
