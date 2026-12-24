import { themedStyles, useTheme } from "../src/theme";
import { useCallback, useContext, useEffect, useRef, useState } from "react";
import {
  Alert,
  AppState,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { StorageAccessFramework } from "expo-file-system/legacy";
import { useFocusEffect } from "expo-router";
import { Page } from "../src/view";
import { AiPanel } from "../src/AiPanel";
import { Plans } from "../src/plans";
import { endpoint } from "../src/quote";
import { names, fields, profile } from "../src/strategy";
import { StudyChart } from "../src/StudyChart";
import {
  defaults,
  settings,
  validateGrid,
  metric,
  periods,
  iso,
  day,
  histogram,
  entryLabel,
  executionNote,
  incidentPage,
  verify,
  type Point,
} from "../src/research";

import {origin} from "../src/origin";
const useStyles = themedStyles((colors) => StyleSheet.create({
  box: {
    padding: 14,
    borderRadius: 16,
    borderColor: colors.border,
    borderWidth: 1,
    backgroundColor: colors.surface,
    marginBottom: 14,
    gap: 10,
  },
  title: { fontWeight: "700", fontSize: 17, color: colors.text },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8, alignItems: "center" },
  label: { color: colors.muted, fontSize: 13, lineHeight: 20 },
  edit: {
    color: colors.text,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 9,
    padding: 10,
    backgroundColor: colors.input,
  },
  pill: {
    borderRadius: 10,
    backgroundColor: colors.control,
    paddingHorizontal: 12,
    paddingVertical: 11,
  },
  val: { color: colors.text, fontSize: 18, fontWeight: "600" },
}));
type Row = Record<string, any>;
type Run = {
  id: string;
  state: string;
  created: number;
  checksum?: string;
  finished?: number;
  started?: number;
  error?: string;
  progress?: Row;
  config: Row;
};
const labels: Record<string, string> = {
  ...Object.fromEntries(Object.entries(fields).map(([k, v]) => [k, v[0]])),
  start: "起始日 UTC",
  end: "结束日 UTC（不含）",
  maker: "Maker %",
  slip_size: "成交滑点数值（默认沿用上方数值，按所选单位）",
  participation: "前分钟参与上限 %",
  drawdown: "最大回撤 %",
  daily: "日亏损限制 %",
  cooldown: "冷却分钟",
  streak: "连续亏损上限",
  delay: "入场延迟分钟",
  simulations: "重采样次数",
  train: "训练天数",
  test: "测试天数",
  stride: "步长天数",
  utilization: "资金使用上限 %",
  seed: "随机种子",
  scenario_rate: "情景结算费率 %",
  grid: "参数最小,最大,步长",
  split: "验证起日,样本外起日（空为 60/20/20）",
};
const headings: Record<string, string> = {
  total_return: "总收益率",
  net: "净收益 USDT",
  max_drawdown: "最大回撤",
  win_rate: "历史胜率",
  trades: "完整交易",
  profit_factor: "盈利因子",
  sharpe: "夏普比率",
  avg_r: "平均 R",
  costs: "总成本",
  fees: "手续费",
  slippage: "滑点成本",
  funding: "资金费",
  signals: "候选",
  orders: "订单",
  filled: "入场成交",
  ambiguous: "歧义交易",
  ambiguity_events: "顺序歧义事件",
  cancelled_ambiguous: "歧义撤单",
  liquidity_rejections: "流动性拒绝次数",
  illiquid_position_minutes: "缺量持仓分钟数",
};
const sorts: Record<string, string> = {
  ...headings,
  holdout: "样本外收益",
  robustness: "滚动平均",
};
const graphs = [
  "权益",
  "累计收益 %",
  "回撤 %",
  "价格基准 %",
  "每日净收益",
  "每月净收益",
  "盈亏分布",
  "R 分布",
  "多空净收益",
  "策略净收益",
  "重采样分位 %",
  "滚动收益 %",
];
function series(r: Row, k: number, trades: Row[]): Point[] {
  const curve = r.curve as Row[];
  if (k < 4)
    return curve.map((p) => ({
      x: new Date(p.at).toISOString().slice(0, 16),
      y:
        k === 0
          ? +p.equity
          : k === 2
            ? -p.drawdown * 100
            : 100 * (p.equity / r.metrics.initial - 1),
      other: k === 3 ? 100 * (p.mark / curve[0]!.mark - 1) : undefined,
    }));
  if (k < 6)
    return (k === 4 ? r.daily : r.monthly).map((p: Row) => ({
      x: p.label,
      y: +p.pnl,
    }));
  if (k < 8) return histogram(trades.map((t) => Number(k === 6 ? t.net : t.r)));
  if (k === 8)
    return [1, -1].map((n) => ({
      x: n === 1 ? "多" : "空",
      y: +r.groups.side[n].net,
    }));
  if (k === 9)
    return Object.entries<Row>(r.validation.table ?? {})
      .filter(([n]) => n.startsWith("single/"))
      .map(([x, v]) => ({ x: x.slice(7), y: +v.net }));
  if (k === 10)
    return (r.monte.block?.returns ?? []).map((v: number, i: number) => ({
      x: ["P5", "P25", "P50", "P75", "P95"][i],
      y: v * 100,
    }));
  return (r.validation.walk ?? []).map((w: Row) => ({
    x: iso(w.frozen),
    y: w.return * 100,
  }));
}

export default function Backtest() {
  const style = useStyles();
  const { colors } = useTheme();
  const { accent: mint, warning: amber, muted } = colors;
  const { device } = useContext(Plans);
  const [explained, setExplained] = useState<string>();
  const [token, setToken] = useState(""),
    [form, setForm] = useState({ ...defaults });
  const [enabled, enable] = useState([...names]),
    [cadence, setCadence] = useState("5m"),
    [advanced, expand] = useState(false);
  const [funding, setFunding] = useState("historical"),
    [slip, setSlip] = useState("percent"),
    [order, setOrder] = useState("auto"),
    [param, setParam] = useState("risk"),
    [isolated, isolate] = useState(false),
    [expanding, extend] = useState(false);
  const [screen, view] = useState("配置"),
    [msg, message] = useState(""),
    [busy, lock] = useState(false),
    [cap, setCap] = useState<Row>();
  const [run, setRun] = useState<Run>(),
    [rows, list] = useState<Run[]>([]),
    [report, show] = useState<Row>(),
    [trades, details] = useState<Row[]>([]);
  const [chart, graph] = useState(0),
    [page, setPage] = useState(0),
    [eventPage, setEventPage] = useState(0),
    [offset, skip] = useState(0);
  const [desc, reverse] = useState(true),
    [side, direction] = useState(""),
    [name, filter] = useState("");
  const [selected, select] = useState<string[]>([]),
    [comparison, compare] = useState<Row[]>([]),
    [sort, orderBy] = useState("max_drawdown");
  const paired = device && device.origin === origin;
  const auth = paired ? device.token : token.trim();
  const epoch = useRef(0);
  const invoke = useCallback(
    async (path: string, body?: unknown, raw = false, id = "") => {
      if (
        !origin ||
        !/^https:\/\//.test(origin) ||
        !/^[0-9a-f]{64}$/.test(auth)
      )
        throw Error("请配置专用 HTTPS 后端和设备凭据");
      const ctrl = new AbortController(),
        timeout = setTimeout(() => ctrl.abort(), 20000);
      try {
        const res = await fetch(
          endpoint(origin).replace(/market\/ticker$/, "backtests" + path),
          {
            method: body ? "POST" : "GET",
            signal: ctrl.signal,
            redirect: "error",
            headers: {
              "Content-Type": "application/json",
              Authorization: "Bearer " + auth,
              "Cache-Control": "no-store",
            },
            body: body ? JSON.stringify(body) : undefined,
          },
        );
        if (!res.ok)
          throw Error(
            res.status === 403
              ? "设备凭据无效"
              : res.status === 429
                ? "请求受限，请稍后重试"
                : res.status === 422
                  ? "参数有误，请检查范围或日期"
                  : res.status === 409
                    ? "任务、快照或对比条件不满足"
                    : "服务不可用，请检查网络",
          );
        if (raw) return await res.text();
        const data = await res.json();
        verify(data, id, Date.now());
        return data;
      } finally {
        clearTimeout(timeout);
      }
    },
    [auth],
  );
  async function perform(job: () => Promise<void>) {
    if (busy) return;
    lock(true);
    message("");
    try {
      await job();
    } catch (e) {
      message(e instanceof Error ? e.message : "网络异常");
    } finally {
      lock(false);
    }
  }
  function button(label: string, action: () => void, on = false, key = label) {
    return (
      <Pressable
        accessibilityRole="button"
        key={key}
        disabled={busy}
        onPress={action}
        style={[
          style.pill,
          on && { backgroundColor: colors.selected },
          busy && { opacity: 0.6 },
        ]}
      >
        <Text style={{ color: on ? mint : colors.body, fontWeight: "600" }}>
          {label}
        </Text>
      </Pressable>
    );
  }
  function menu(items: string[], value: string, change: (s: string) => void) {
    return (
      <View style={style.row}>
        {items.map((x) => button(x, () => change(x), x === value))}
      </View>
    );
  }
  function showRun(id: string) {
    epoch.current++;
    show(undefined);
    details([]);
    setPage(0);
    direction("");
    filter("");
    view("任务");
    setRun({ id, state: "读取中", created: Date.now(), config: {} });
  }
  const id = run?.id;
  useFocusEffect(
    useCallback(() => {
      if (screen !== "任务" || !id || run?.finished) return;
      const ticket = ++epoch.current;
      let timer: ReturnType<typeof setTimeout>;
      async function poll() {
        try {
          if (AppState.currentState === "active") {
            const data = await invoke("/" + id + "/progress");
            if (epoch.current !== ticket || data.run.id !== id) return;
            setRun(data.run);
            message("");
            if (data.run.finished) return;
          }
        } catch {
          if (epoch.current === ticket)
            message("进度暂不可用，正在重试。任务仍可能运行。");
        }
        if (epoch.current === ticket) timer = setTimeout(poll, 4000);
      }
      void poll();
      return () => {
        epoch.current++;
        clearTimeout(timer);
      };
    }, [screen, id, run?.finished, invoke]),
  );
  useEffect(() => {
    show(undefined);
    list([]);
    details([]);
    compare([]);
    select([]);
    setRun(undefined);
    setCap(undefined);
    view("配置");
  }, [auth]);
  async function history(n = 0) {
    const data = await invoke("?limit=12&offset=" + n);
    list(data.items);
    skip(n);
    view("历史");
  }
  async function begin() {
    const c = settings(form, Date.now());
    validateGrid(param, c.grid);
    const p = profile(form, enabled);
    const data = await invoke("", {
      ...c,
      profile: p,
      maker: c.maker,
      order,
      cadence,
      funding,
      slip_model: slip,
      parameter: param,
      expanding,
      margin: isolated ? "isolated" : "cross",
    });
    showRun(data.id);
  }
  function edit(k: string) {
    return (
      <View
        key={k}
        style={{
          minWidth: k === "split" || k === "grid" ? "100%" : "46%",
          flexGrow: 1,
        }}
      >
        <Text style={style.label}>
          {k === "slip" ? "滑点 · " + slip : labels[k]}
        </Text>
        <TextInput
          accessibilityLabel={labels[k]}
          style={style.edit}
          autoCapitalize="none"
          maxLength={50}
          value={form[k]}
          onChangeText={(v) => setForm((old) => ({ ...old, [k]: v }))}
        />
      </View>
    );
  }
  async function loadReport() {
    const result = await invoke("/" + id + "/report", undefined, false, id);
    const data = result.data;
    if (!result.checksum || result.checksum !== run?.checksum)
      throw Error("结果版本与任务不一致");
    if (
      !data?.metrics ||
      !Array.isArray(data.curve) ||
      !data.curve.length ||
      !data.validation ||
      !data.quality ||
      !data.groups
    )
      throw Error("报告不完整");
    const items = await invoke(
      "/" + id + "/trades?desc=" + desc + "&limit=15",
      undefined,
      false,
      id,
    );
    setEventPage(0);
    show(data);
    details(items.data);
    setPage(0);
    direction("");
    filter("");
    view("结果");
  }
  async function loadTrades(n: number, s = side, d = desc, strategy = name) {
    const q =
      "?desc=" +
      d +
      "&limit=15&offset=" +
      15 * n +
      (s ? "&side=" + s : "") +
      (strategy ? "&name=" + encodeURIComponent(strategy) : "");
    details(
      (await invoke("/" + id + "/trades" + q, undefined, false, id)).data,
    );
    setPage(n);
    direction(s);
    reverse(d);
    filter(strategy);
  }
  async function share(format: string) {
    const content = await invoke(
      "/" + id + "/export?format=" + format,
      undefined,
      true,
    );
    if (!content) throw Error("导出内容为空");
    const permission =
      await StorageAccessFramework.requestDirectoryPermissionsAsync();
    if (!permission.granted) return;
    const mime =
      format === "md"
        ? "text/markdown"
        : format === "csv" || format === "incidents"
          ? "text/csv"
          : "application/json";
    const filename =
      "BTC-" + id?.slice(0, 10) + "-" + Date.now() + "." + (format === "incidents" ? "incidents.csv" : format);
    const uri = await StorageAccessFramework.createFileAsync(
      permission.directoryUri,
      filename,
      mime,
    );
    await StorageAccessFramework.writeAsStringAsync(uri, content);
    message("已保存 " + filename);
  }
  const main = [
    "start",
    "end",
    "capital",
    "risk",
    "leverage",
    "notional",
    "fee",
    "maker",
    "slip",
    "split",
  ];
  const m = report?.metrics;
  return (
    <Page title="历史回测">
      <View style={style.box}>
        <Text style={{ color: amber }}>
          历史模拟 · 不接交易账户 · 不代表未来收益
        </Text>
        <View style={style.row}>
          {button("配置", () => view("配置"), screen === "配置")}
          {button(
            "历史",
            () => void perform(() => history()),
            screen === "历史",
          )}
          {id && button("任务", () => view("任务"), screen === "任务")}
          {report && button("结果", () => view("结果"), screen === "结果")}
        </View>
        {!paired && (
          <TextInput
            editable={!busy}
            secureTextEntry
            autoCapitalize="none"
            autoCorrect={false}
            style={style.edit}
            placeholderTextColor={muted}
            placeholder="专用设备凭据（非交易密钥，仅本次）"
            value={token}
            onChangeText={setToken}
          />
        )}
        {!!msg && (
          <Text accessibilityLiveRegion="polite" style={{ color: amber }}>
            {msg}
          </Text>
        )}
        {busy && <Text style={style.label}>请求中…</Text>}
      </View>
      {screen === "配置" && (
        <>
          <View style={style.box}>
            <Text style={style.title}>01　策略与决策时点</Text>
            <View style={style.row}>
              {names.map((n) =>
                button(
                  n,
                  () =>
                    enable(
                      enabled.includes(n)
                        ? enabled.filter((k) => k !== n)
                        : [...enabled, n],
                    ),
                  enabled.includes(n),
                ),
              )}
            </View>
            <Text style={style.label}>
              八周期联合分析 · 下方设置新信号检查频率，持仓按分钟处理
            </Text>
            {menu(periods, cadence, setCadence)}
            {button(
              "检查历史快照",
              () =>
                void perform(async () => setCap(await invoke("/capabilities"))),
            )}
            <Text style={style.label}>
              {cap
                ? cap.configured
                  ? "快照截止 " +
                    iso(cap.end) +
                    " UTC，实际覆盖及预热由任务校验"
                  : "后端尚未配置历史快照"
                : "公开历史为事后重建，存在窗口限制"}
            </Text>
            <View style={style.row}>
              {[30, 90, 180, 365, 730].map((n) =>
                button(n + "天", () =>
                  setForm({
                    ...form,
                    start: iso((cap?.end ?? Date.now()) - n * day),
                    end: iso(cap?.end ?? Date.now()),
                  }),
                ),
              )}
            </View>
          </View>
          <View style={style.box}>
            <Text style={style.title}>02　模拟资金与验证区间</Text>
            <Text style={style.label}>
              金额为 USDT。日期格式 YYYY-MM-DD。费率为情景百分数，未模拟强平。
            </Text>
            <View style={style.row}>{main.map(edit)}</View>
            <Text style={style.label}>资金费模型</Text>
            <View style={style.row}>
              {button(
                "历史优先",
                () => setFunding("historical"),
                funding === "historical",
              )}
              {button(
                "情景费率",
                () => setFunding("scenario"),
                funding === "scenario",
              )}
            </View>
            <Text style={style.label}>
              历史缺失结算未扣计，成本不完整。杠杆上限 5
              倍，风险可能超过模拟值。
            </Text>
            {button(advanced ? "收起高级参数" : "高级参数与压力测试", () =>
              expand(!advanced),
            )}
            {advanced && (
              <>
                <Text style={style.label}>
                  成交方式 · 自动 / 市价 / 限价 / 条件触发
                </Text>
                {menu(["auto", "market", "limit", "trigger"], order, setOrder)}
                <Text style={style.label}>
                  滑点 · 百分数 / 基点 / 固定 USDT / ATR 百分数
                </Text>
                {menu(["percent", "bps", "fixed", "volatility"], slip, setSlip)}
                <Text style={style.label}>敏感性参数 · 请同步调整搜索范围</Text>
                {menu(
                  [
                    "risk",
                    "rvol",
                    "rsi",
                    "min_rr",
                    "minutes",
                    "buffer",
                    "targets",
                    "score",
                    "max_rank",
                  ],
                  param,
                  setParam,
                )}
                <View style={style.row}>
                  {button(
                    isolated ? "逐仓情景" : "全仓情景",
                    () => isolate(!isolated),
                    isolated,
                  )}
                  {button(
                    expanding ? "扩展训练" : "固定训练",
                    () => extend(!expanding),
                    expanding,
                  )}
                </View>
                <View style={style.row}>
                  {Object.keys(defaults)
                    .filter((k) => !main.includes(k))
                    .map(edit)}
                </View>
              </>
            )}
            {button("开始历史模拟", () => void perform(begin), true)}
          </View>
        </>
      )}
      {screen === "任务" && run && (
        <View style={style.box}>
          <Text style={style.title}>{run.state}</Text>
          <Text selectable style={style.label}>
            {run.id}
          </Text>
          <Text style={style.label}>
            已用{" "}
            {Math.max(
              0,
              Math.floor(
                ((run.finished || Date.now()) - (run.started || run.created)) /
                  1000,
              ),
            )}{" "}
            秒 · 已处理 {run.progress?.processed ?? 0} 条 · 交易{" "}
            {run.progress?.trades ?? 0} 笔
          </Text>
          {!!run.progress?.at && (
            <Text style={style.label}>
              {new Date(run.progress.at).toISOString()}
            </Text>
          )}
          {!!run.error && <Text style={{ color: amber }}>{run.error}</Text>}
          {run.state === "已完成" &&
            button("查看结果", () => void perform(loadReport), true)}
          {!run.finished ? (
            button(
              "取消任务",
              () =>
                void perform(async () => {
                  await invoke("/" + id + "/cancel", {});
                  setRun((await invoke("/" + id)).run);
                }),
            )
          ) : (
            <>
              {button(
                "按原配置重跑",
                () =>
                  void perform(async () =>
                    showRun((await invoke("/" + id + "/rerun", {})).id),
                  ),
              )}
              {button("删除历史记录", () =>
                Alert.alert("删除任务及明细？", "此操作无法撤销", [
                  { text: "返回" },
                  {
                    text: "删除",
                    style: "destructive",
                    onPress: () =>
                      void perform(async () => {
                        await invoke("/" + id + "/delete?confirm=" + id, {});
                        setRun(undefined);
                        show(undefined);
                        await history();
                      }),
                  },
                ]),
              )}
            </>
          )}
          <Text style={style.label}>任务配置</Text>
          <Text selectable style={style.label}>
            {JSON.stringify(run.config, null, 2)}
          </Text>
        </View>
      )}
      {screen === "历史" && (
        <View style={style.box}>
          <Text style={style.title}>历史任务 · 选择同条件记录对比</Text>
          {!rows.length && <Text style={style.label}>本页无任务</Text>}
          {rows.map((x) => (
            <View key={x.id} style={style.row}>
              {button(
                new Date(x.created).toLocaleString() + " · " + x.state,
                () => showRun(x.id),
              )}
              {x.state === "已完成" &&
                button(
                  x.id.slice(0, 6),
                  () =>
                    select(
                      selected.includes(x.id)
                        ? selected.filter((n) => n !== x.id)
                        : [...selected, x.id],
                    ),
                  selected.includes(x.id),
                )}
            </View>
          ))}
          <View style={style.row}>
            {offset > 0 &&
              button("上一页", () => void perform(() => history(offset - 12)))}
            {rows.length === 12 &&
              button("下一页", () => void perform(() => history(offset + 12)))}
          </View>
          <View style={style.row}>
            {[
              "total_return",
              "max_drawdown",
              "sharpe",
              "profit_factor",
              "avg_r",
              "trades",
              "holdout",
              "robustness",
            ].map((k) => button(sorts[k]!, () => orderBy(k), k === sort))}
          </View>
          {selected.length >= 2 &&
            button(
              "对比已选任务",
              () =>
                void perform(async () =>
                  compare(
                    (await invoke("/compare", { ids: selected, sort })).items,
                  ),
                ),
              true,
            )}
          {comparison.map((v) => (
            <Text key={v.id} style={style.label}>
              {v.id.slice(0, 6)} · {v.cadence} · {v.enabled.join("、")} ·{" "}
              {metric(v.score)}
            </Text>
          ))}
        </View>
      )}
      {screen === "结果" && report && (
        <View style={style.box}>
          <Text style={style.title}>
            {report.credibility.status} · 历史模拟
          </Text>
          {id && device && (
            <>
              {button(
                explained === id ? "关闭回测解释" : "查看本地量化解释",
                () => setExplained(explained === id ? undefined : id),
              )}
              {explained === id && <AiPanel backtestId={id} />}
            </>
          )}
          <Text style={{ color: amber }}>
            历史缺失结算 {report.quality.missing_settlements} 次 · 样本外收益{" "}
            {metric(report.validation.holdout?.return_rate, true)} · —
            表示不可计算
          </Text>
          <View style={style.row}>
            {Object.entries(headings).map(([k, label]) => (
              <View key={k} style={{ width: "47%", paddingVertical: 5 }}>
                <Text style={style.label}>{label}</Text>
                <Text style={style.val}>
                  {metric(
                    m[k],
                    ["total_return", "win_rate", "max_drawdown"].includes(k),
                  )}
                </Text>
              </View>
            ))}
          </View>
          <Text style={style.label}>
            研究费率 · {report.funding_source} · {report.execution}
          </Text>
          <View style={style.row}>
            {graphs.map((x, i) => button(x, () => graph(i), chart === i))}
          </View>
          {[6, 7].includes(chart) && (
            <Text style={style.label}>分布按当前交易明细页统计</Text>
          )}
          <StudyChart
            key={chart}
            points={series(report, chart, trades)}
            bars={chart >= 4}
          />
          <Text style={style.title}>验证与数据质量</Text>
          <Text selectable style={style.label}>
            样本外 {report.validation.holdout?.trades ?? "—"} 笔 · 回撤{" "}
            {metric(report.validation.holdout?.drawdown, true)}
            {"\n"}滚动窗口 {report.validation.walk?.length ?? 0} 个 · 平均收益{" "}
            {metric(report.validation.walk_mean, true)}
            {"\n"}压力情景最低收益 {metric(report.validation.worst_stress, true)}
            {"\n"}{report.validation.warning}
            {"\n"}快照 {report.snapshot.version}
            {"\n"}结果 {run?.checksum}
          </Text>
          {Object.entries<Row>(report.groups.regime).map(([label, group]) => (
            <Text key={label} style={style.label}>
              {label} · {group.trades} 笔 · 净额 {metric(group.net)} USDT
            </Text>
          ))}
          <Text style={style.title}>模拟执行记录 · {report.engine}</Text>
          {Array.isArray(report.incidents) ? (
            <>
              <Text style={style.label}>
                以分钟收盘时点核验成交。歧义撤单不算交易。共 {report.incidents.length} 条异常或歧义记录
              </Text>
              {incidentPage(report.incidents, eventPage).map((event: Row) => (
                <View key={event.seq} style={style.box}>
                  <Text style={{ color: amber }}>{executionNote(event)}</Text>
                  <Text selectable style={style.label}>
                    {new Date(event.at).toISOString()} · {event.key.slice(0, 12)}
                    {event.entry_phase && " · " + entryLabel(event.entry_phase)}
                    {event.estimated_qty != null && " · 事前估算 " + event.estimated_qty + " BTC"}
                  </Text>
                </View>
              ))}
              <View style={style.row}>
                {eventPage > 0 && button("前一页事件", () => setEventPage(eventPage - 1))}
                {report.incidents.length > (eventPage + 1) * 8 &&
                  button("下一页事件", () => setEventPage(eventPage + 1))}
              </View>
            </>
          ) : (
            <Text style={{ color: amber }}>旧版报告未记录撤单竞争及缺量事件，不能按零次解读。</Text>
          )}
          <Text style={style.title}>交易明细 · 第 {page + 1} 页</Text>
          <View style={style.row}>
            {["", "1", "-1"].map((s, i) =>
              button(
                ["全部", "做多", "做空"][i]!,
                () => void perform(() => loadTrades(0, s)),
                side === s,
              ),
            )}
            {button(
              desc ? "最新在前" : "最早在前",
              () => void perform(() => loadTrades(0, side, !desc)),
            )}
          </View>
          <View style={style.row}>
            {["", ...names].map((n) =>
              button(
                n || "全部策略",
                () => void perform(() => loadTrades(0, side, desc, n)),
                n === name,
              ),
            )}
          </View>
          {!trades.length && (
            <Text style={style.label}>
              无符合条件的完整交易，未将信号视为成交。
            </Text>
          )}
          {trades.map((t) => (
            <View key={t.id} style={style.box}>
              <Text style={style.title}>
                {t.name} · {t.side === 1 ? "多" : "空"}　{metric(t.net)} USDT
              </Text>
              <Text selectable style={style.label}>
                {t.version} · {t.regime}
                {report.quality.missing_settlements > 0 ? " · 区间资金费资料不全" : ""}
                {"\n"}信号 {new Date(t.signal).toISOString()}
                {"\n"}{t.entry_phase ? "成交核验" : "入场（旧模型）"} {new Date(t.entered).toISOString()} · {t.entry}
                {t.entry_phase && "\n" + entryLabel(t.entry_phase) + " · " + new Date(t.entry_minute).toISOString()}
                {t.deferred_exits > 0 && " · 缺量持仓 " + t.deferred_exits + " 分钟"}
                {"\n"}退出 {new Date(t.closed).toISOString()} ·{" "}
                {metric(t.exit_average)}
                {"\n"}
                {t.qty} BTC · 止损 {t.stop} · 目标 {t.targets.join(" / ")}
                {"\n"}手续费 {metric(t.fees)} · 滑点 {metric(t.slippage)} ·
                资金费 {metric(t.funding)}
                {"\n"}
                {metric(t.r)} R · {t.reason} {t.invalid ?? ""}{" "}
                {t.ambiguous ? " · 顺序不明" : ""}
                {Array.isArray(t.ambiguities) && t.ambiguities.map(executionNote).join("，")}
              </Text>
            </View>
          ))}
          <View style={style.row}>
            {page > 0 &&
              button("上一页", () => void perform(() => loadTrades(page - 1)))}
            {trades.length === 15 &&
              button("下一页", () => void perform(() => loadTrades(page + 1)))}
          </View>
          <Text style={style.title}>
            保存到所选文件夹 · 请妥善保护模拟资金参数
          </Text>
          <View style={style.row}>
            {Array.isArray(report.incidents) &&
              button("执行事件 CSV", () => void perform(() => share("incidents")))}
            {["json", "csv", "md"].map((f) =>
              button(f.toUpperCase(), () => void perform(() => share(f))),
            )}
          </View>
          <Text style={style.label}>{report.limits.join("。")}</Text>
        </View>
      )}
    </Page>
  );
}
