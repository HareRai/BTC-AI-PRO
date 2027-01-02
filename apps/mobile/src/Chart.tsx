import { useTheme } from "./theme";
import { useContext } from "react";
import { Plans } from "./plans";
import { lines } from "./strategy";
import { aligned, layerData } from "./layers";
import { useLayers } from "./useAnalysis";
import { useEffect, useRef, useState } from "react";
import { AppState, Linking, Pressable, Text, View } from "react-native";
import { WebView } from "react-native-webview";
import { html, license } from "./chartBundle";
import { intervals, labels, request, type Interval } from "./market";
import { parseBar, revised } from "./bars";

const source = { html };
function Button({
  text,
  active = false,
  onPress,
}: {
  text: string;
  active?: boolean;
  onPress: () => void;
}) {
  const { colors } = useTheme();
  const { accent: mint, muted } = colors;
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      style={{
        minHeight: 44,
        minWidth: 46,
        justifyContent: "center",
        alignItems: "center",
        paddingHorizontal: 9,
        backgroundColor: active ? colors.selected : colors.control,
        borderRadius: 9,
      }}
    >
      <Text style={{ color: active ? mint : muted, fontWeight: "600" }}>
        {text}
      </Text>
    </Pressable>
  );
}
const group = { flexDirection: "row", flexWrap: "wrap", gap: 6 } as const;
export function Chart() {
  const { colors: { muted } } = useTheme();
  const [period, select] = useState<Interval>("15m");
  const [notice, toggle] = useState(false);
  return (
    <>
      <View style={group}>
        {(Object.keys(intervals) as Interval[]).map((i) => (
          <Button
            text={i}
            key={i}
            active={period === i}
            onPress={() => select(i)}
          />
        ))}
      </View>
      <Series key={period} period={period} />
      <Text
        style={{ color: muted, fontSize: 12 }}
        accessibilityRole="link"
        onPress={() =>
          void Linking.openURL("https://www.tradingview.com/").catch(() => {})
        }
      >
        TradingView Lightweight Charts™{"\n"}Copyright (с) 2025 TradingView,
        Inc. https://www.tradingview.com/
      </Text>
      <Pressable onPress={() => toggle(!notice)} style={{ minHeight: 44 }}>
        <Text style={{ color: muted }}>
          Apache 2.0 授权说明 {notice ? "−" : "+"}
        </Text>
      </Pressable>
      {notice && <Text style={{ color: muted }}>{license}</Text>}
    </>
  );
}
function Series({ period }: { period: Interval }) {
  const { colors, colorScheme } = useTheme();
  const { accent: mint, warning: warn, muted } = colors;
  const ref = useRef<WebView<unknown>>(null);
  const [loaded, setLoaded] = useState(false);
  const applyChartTheme = () => ref.current?.injectJavaScript(
    'window.setChartTheme(' + JSON.stringify(colorScheme) + ');true;',
  );
  useEffect(() => { if (loaded) applyChartTheme(); }, [loaded, colorScheme]);
  const [epoch, retry] = useState(0);
  const [state, status] = useState("正在载入…");
  const [layers, setLayers] = useState<string[]>([]);
  const [pane, subchart] = useState("成交量");
  const [ma, lengthMA] = useState(50);
  const enabled = layers.length > 0 || pane !== "成交量";
  const current = useRef("");
  const [version, setVersion] = useState("");
  const { data, error } = useLayers(
    period,
    enabled && !!version,
    version + ":" + epoch,
  );
  const { active: plans } = useContext(Plans);
  const plan = layers.includes("策略")
    ? lines(
        plans,
        period,
        version,
        data?.algorithm_version,
        data?.config_version,
      )
    : null;
  const planId = plan?.id;
  const [mismatch, mark] = useState(false);
  const invalidate = () => {
    ref.current?.injectJavaScript("window.layers(null);true;");
    current.current = "";
    setVersion("");
  };
  useEffect(() => {
    if (!mismatch) return;
    invalidate();
    const timer = setTimeout(() => {
      mark(false);
      retry((n) => n + 1);
    }, 1200);
    return () => clearTimeout(timer);
  }, [mismatch]);
  const active = state.startsWith("正常");
  const [bad, flag] = useState(false);
  useEffect(() => {
    if (!loaded) return;
    let payload = null;
    try {
      if (
        active &&
        data?.analysis_validity &&
        enabled &&
        !mismatch &&
        version === current.current
      ) {
        if (!aligned(period, version, data)) mark(true);
        else payload = { ...layerData(data), layers, pane, ma, plan };
      }
      flag(false);
    } catch {
      flag(true);
      mark(true);
    }
    ref.current?.injectJavaScript(
      "window.layers(" + JSON.stringify(payload) + ");true;",
    );
  }, [
    loaded,
    active,
    data,
    layers,
    pane,
    ma,
    enabled,
    epoch,
    version,
    period,
    mismatch,
    planId,
  ]);
  const synced = useRef("");
  const [older, history] = useState("");
  const load = useRef(() => {});
  const send = (op: string, rows: ReturnType<typeof parseBar>[] = []) =>
    ref.current?.injectJavaScript(
      "window.renderBars(" +
        JSON.stringify(op) +
        "," +
        JSON.stringify(rows) +
        "," +
        JSON.stringify(current.current) +
        ");true;",
    );
  useEffect(() => {
    if (!loaded) return;
    let generation = 0,
      timer: ReturnType<typeof setTimeout> | undefined;
    let first = 0,
      last = 0,
      total = 0,
      more = true,
      problem = false;
    let recent: ReturnType<typeof parseBar>[] = [];
    let poller: AbortController | undefined,
      previous: AbortController | undefined;
    const step = intervals[period] * 60000;
    const parse = (r: unknown) => parseBar(r, period, step);
    function validate(rows: ReturnType<typeof parse>[]) {
      for (let j = 1; j < rows.length; j++)
        if (rows[j]!.time - rows[j - 1]!.time !== step / 1000)
          throw Error("缺口");
    }
    async function poll(id: number, full: boolean) {
      const ctrl = new AbortController();
      poller = ctrl;
      try {
        const body = await request(
          (full ? "klines" : "latest") + "?interval=" + period,
          ctrl,
        );
        if (id !== generation) return;
        if (
          typeof body.data_version !== "string" ||
          !/^[a-f0-9]{64}$/.test(body.data_version)
        )
          throw Error("缺少行情版本");
        if (!full && body.data_version !== current.current) {
          // A revision can precede the two-row delta. Replace the whole visible snapshot.
          invalidate();
          previous?.abort();
          status("行情版本变更 · 重新核对");
          problem = true;
          return;
        }
        if (
          body.disputed?.length ||
          body.quality.disputedIntervals?.includes(period)
        ) {
          previous?.abort();
          invalidate();
          first = 0;
          recent = [];
          send("reset");
          synced.current = "";
          history("");
          problem = true;
          status("该周期存在争议 K 线 · 暂停显示，等待复核");
          return;
        }
        const data: unknown[] = full ? body.history : body.closed;
        if (!data.length) throw Error("尚无已确认历史");
        const rows = data.map(parse);
        if (rows.some((x) => !x.closed)) throw Error("历史异常");
        if (body.forming) rows.push(parse(body.forming));
        validate(rows);
        if (!full && revised(recent, rows)) {
          problem = true;
          invalidate();
          status("交易所已修订近期 K 线 · 正在重新核对");
          return;
        }
        if (!full && rows[0]!.time * 1000 > last) {
          problem = true;
          throw Error("需要重新同步");
        }
        const end = rows.at(-1)!;
        if (!full && end.time * 1000 < last) throw Error("等待收盘复核");
        if (full) {
          previous?.abort();
          previous = undefined;
          history("");
          first = rows[0]!.time * 1000;
          total = rows.length;
          more = !!body.next;
          current.current = body.data_version;
          setVersion(body.data_version);
          send("reset", rows);
        } else {
          const delta = rows.filter((r) => r.time * 1000 >= last);
          total += delta.filter((r) => r.time * 1000 > last).length;
          send("update", delta);
        }
        recent = rows.slice(-3);
        last = end.time * 1000;
        problem = total > 2400;
        const fresh = body.forming?.freshness;
        synced.current = new Date(
          body.forming?.updated ?? body.quality.asOf,
        ).toLocaleTimeString("zh-CN");
        const info = labels[body.quality.state] ?? "状态未知";
        status(
          info +
            " · " +
            (end.closed
              ? "仅已收盘缓存"
              : fresh === "live"
                ? "未收盘"
                : "未收盘 · 数据延迟") +
            " · " +
            synced.current,
        );
      } catch {
        if (id !== generation) return;
        invalidate();
        problem = true;
        status(
          "网络异常、数据缺失或未就绪 · 自动重试" +
            (synced.current ? " · 缓存于 " + synced.current : ""),
        );
      } finally {
        if (id === generation)
          timer = setTimeout(
            () => void poll(id, problem),
            problem ? 5000 : 2500,
          );
      }
    }
    load.current = async () => {
      if (previous || !first) return;
      if (!more || total >= 2200) {
        history(more ? "已达本机加载上限" : "已到本地归档起点");
        return;
      }
      const ctrl = new AbortController();
      previous = ctrl;
      const id = generation;
      history("正在加载历史…");
      try {
        const body = await request(
          "klines?interval=" + period + "&before=" + first,
          ctrl,
        );
        if (id !== generation || ctrl.signal.aborted) return;
        if (body.data_version !== current.current) {
          invalidate();
          mark(true);
          return;
        }
        if (body.disputed?.length || body.window?.pending?.length) {
          history("历史记录仍待核实，已停止加载");
          return;
        }
        const rows: ReturnType<typeof parse>[] = body.history.map(parse);
        validate(rows);
        if (rows.length) {
          if (
            rows.at(-1)!.time * 1000 + step !== first ||
            rows.some((r) => !r.closed)
          )
            throw Error("跨页缺口");
          send("older", rows);
          first = rows[0]!.time * 1000;
          total += rows.length;
        }
        more = !!body.next;
        history(more ? "" : "已到本地归档起点");
      } catch {
        if (!ctrl.signal.aborted) history("历史加载失败或存在缺口，请重试");
      } finally {
        if (previous === ctrl) previous = undefined;
      }
    };
    function cancel() {
      generation++;
      clearTimeout(timer);
      poller?.abort();
      previous?.abort();
      previous = undefined;
      first = 0;
    }
    function change(active: boolean) {
      cancel();
      invalidate();
      status(active ? "正在同步…" : "暂停 · 仅缓存");
      if (active) void poll(generation, true);
    }
    const sub = AppState.addEventListener("change", (s) =>
      change(s === "active"),
    );
    change(AppState.currentState !== "background");
    return () => {
      cancel();
      sub.remove();
      load.current = () => {};
    };
  }, [loaded, epoch, period]);
  return (
    <>
      <Text
        accessibilityLiveRegion="polite"
        style={{ color: state.startsWith("正常") ? mint : warn }}
      >
        {mismatch ? "图层与行情不一致 · 正在重新请求" : state}
      </Text>
      <View style={group}>
        {[
          "SMA",
          "EMA",
          "布林带",
          "Supertrend",
          "VWAP",
          "区域",
          "结构",
          "背离",
          "策略",
        ].map((x) => (
          <Button
            key={x}
            text={x}
            active={layers.includes(x)}
            onPress={() =>
              setLayers((a) =>
                a.includes(x) ? a.filter((k) => k !== x) : [...a, x],
              )
            }
          />
        ))}
      </View>
      {(layers.includes("SMA") || layers.includes("EMA")) && (
        <View style={group}>
          {[20, 50, 100, 200].map((n) => (
            <Button
              key={n}
              text={String(n)}
              active={ma === n}
              onPress={() => lengthMA(n)}
            />
          ))}
        </View>
      )}
      <View style={group}>
        {["成交量", "MACD", "RSI", "ADX", "ATR", "OBV"].map((x) => (
          <Button
            key={x}
            text={x}
            active={pane === x}
            onPress={() => subchart(x)}
          />
        ))}
      </View>
      {layers.includes("策略") && (
        <Text style={{ color: plan && active ? mint : warn }}>
          {plan && active && !mismatch
            ? "当前计划 " + plan.id.slice(0, 8) + " · 仅供参考"
            : "无有效同版本计划，已隐藏策略线"}
        </Text>
      )}
      {enabled && (
        <Text
          style={{
            color: active && data?.analysis_validity && !bad ? muted : warn,
          }}
        >
          {bad
            ? "图层数据异常"
            : (error ??
              (!active
                ? "等待行情恢复"
                : !data
                  ? "正在核对…"
                  : !data.analysis_validity
                    ? data.analysis_reasons.join(" · ")
                    : "仅已确认 · 缺值留空 · VWAP 为滚动20根近似值 · 区域为当前快照" +
                      (ma === 20 && layers.includes("EMA")
                        ? " · EMA 使用21期"
                        : "")))}
        </Text>
      )}
      <View style={{ height: 400, marginHorizontal: -14 }}>
        <WebView<unknown>
          ref={ref}
          source={source}
          style={{ backgroundColor: colors.background }}
          // Route every URI through the deny-by-default callback instead of opening external apps.
          originWhitelist={["*"]}
          onShouldStartLoadWithRequest={(r) => r.url === "about:blank"}
          allowFileAccess={false}
          allowFileAccessFromFileURLs={false}
          allowUniversalAccessFromFileURLs={false}
          mixedContentMode="never"
          javaScriptCanOpenWindowsAutomatically={false}
          thirdPartyCookiesEnabled={false}
          domStorageEnabled={false}
          scrollEnabled={false}
          onOpenWindow={() => {}}
          onMessage={({ nativeEvent }) => {
            if (nativeEvent.data === "layer-mismatch") mark(true);
          }}
          onLoadEnd={() => { applyChartTheme(); setLoaded(true); }}
          onError={() => status("图表载入失败")}
        />
      </View>
      <View style={group}>
        <Button text="更早历史" onPress={() => load.current()} />
        <Button text="回到最新" onPress={() => send("home")} />
        <Button text="重新同步" onPress={() => retry((v) => v + 1)} />
      </View>
      {!!older && <Text style={{ color: warn }}>{older}</Text>}
    </>
  );
}
