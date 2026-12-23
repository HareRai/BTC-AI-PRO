import { themedStyles } from "./theme";
import { useCallback, useContext, useEffect, useRef, useState } from "react";
import { AppState, Pressable, StyleSheet, Switch, Text, View } from "react-native";
import { useFocusEffect } from "expo-router";
import { setStringAsync } from "expo-clipboard";
import * as SecureStore from "expo-secure-store";
import { call, Plans, type Device } from "./plans";
import { loadPending, missingRequestExpired, newPending, pendingKey, writePending, type PendingAi } from "./aiPending";
import {
  activeAiJob, aiHistory, aiJob, aiProviderLabel, aiReport, aiStatus,
  AiRequestGate, freshAiReport, mayRequestAi, type AiJob, type AiReport, type AiStatus,
} from "./aiAnalysis";

const preferenceKey = "btc.ai.display.v7";
type Prefs = { external: boolean; preview: boolean };
const defaults: Readonly<Prefs> = Object.freeze({ external: false, preview: true });
function readPreferences(): Prefs {
  try {
    const p = JSON.parse(SecureStore.getItem(preferenceKey) ?? "{}");
    return { external: p.external === true, preview: p.preview !== false };
  } catch {
    return defaults;
  }
}
const date = (t?: number) => t ? new Date(t).toLocaleString("zh-CN") : "不可用";
const messages: Record<string, string> = {
  disabled: "外部 AI 未启用",
  not_configured: "AI 服务未配置",
  unconfigured: "AI 服务未配置",
  not_authorized: "服务器未批准外部模型",
  invalid_config: "AI 服务设置错误",
  request_limit: "请求次数额度不足",
  invalid_order: "AI 校验失败",
  stale: "报告或快照已过期",
  unauthorized: "服务器未批准外部模型",
  budget: "AI 预算或次数不足",
  budget_exhausted: "AI 预算不足",
  daily_limit: "日请求额度不足",
  monthly_limit: "月请求额度不足",
  invalid_response: "AI 校验失败",
  invalid_output: "AI 校验失败",
  snapshot_expired: "报告或快照已过期",
  busy: "AI 请求并发已满",
  interrupted: "服务重启，请重新请求",
  expired: "报告或快照已过期",
  unavailable: "AI 服务不可用",
  timeout: "AI 请求超时",
  cancelled: "AI 请求已取消",
};
const reasonLabel = (reason: string | null | undefined) =>
  reason && Object.hasOwn(messages, reason) ? messages[reason] : reason?.startsWith("AI ")
    ? "AI 服务受限" : "请检查服务状态";
const endpoint = (d: Device, path: string, ctrl: AbortController, body?: unknown) =>
  call(d, path, ctrl, body, "ai");
type Invoke = (path: string, body?: unknown) => ReturnType<typeof endpoint>;

export function useAiPanel(device: Device, study?: string) {
  const gate = useRef(new AiRequestGate()).current;
  const session = useRef<Device | undefined>(undefined);
  const [p, preferences] = useState(readPreferences);
  const [busy, working] = useState(false);
  const [active, foreground] = useState(false);
  const [checked, markChecked] = useState(false);
  const [error, warn] = useState("");
  const [notice, message] = useState("");
  const [status, setStatus] = useState<AiStatus>();
  const [current, setCurrent] = useState<AiReport>();
  const [history, setHistory] = useState<AiReport[]>();
  const [cursor, setCursor] = useState<number | null>(null);
  const [detail, setDetail] = useState<AiReport>();
  const [job, setJob] = useState<AiJob>();
  const [pending, setPending] = useState<PendingAi>();
  const [restored, setRestored] = useState(false);
  const [detailRetry, setDetailRetry] = useState<AiJob>();
  const storage = useRef<string>(undefined);
  const restoreSerial = useRef(0);
  const waiting = useRef<PendingAi>(undefined);
  const requested = useRef<string>(undefined);
  const putPending = useCallback((next?: PendingAi) => {
    waiting.current = next;
    setPending(next);
  }, []);
  const [clock, tick] = useState(Date.now());
  const run = useCallback(
    (work: (
      send: Invoke,
      apply: (next: () => void, transportError?: boolean) => boolean,
      valid: () => boolean,
    ) => Promise<(() => void) | void>) => {
      if (session.current !== device) return;
      const ctrl = gate.begin();
      if (!ctrl) return;
      working(true);
      warn("");
      const valid = () => gate.valid(ctrl) && session.current === device;
      const apply = (next: () => void, transportError = false) => {
        // HTTP timeout aborts signal but retains ownership; screen changes reset it.
        if (!valid() && !(transportError && gate.owns(ctrl) && session.current === device)) return false;
        next();
        return true;
      };
      void work((path, body) => endpoint(device, path, ctrl, body), apply, valid)
        .then((next) => { if (next) apply(next); })
        .catch(() => {
          if (gate.owns(ctrl) && session.current === device) {
            setStatus(undefined);
            warn("网络或分析服务不可用；已生成的快照请按时间和有效期核对。");
          }
        })
        .finally(() => {
          if (gate.owns(ctrl) && session.current === device) working(false);
          gate.finish(ctrl);
        });
    },
    [device, gate],
  );
  const refresh = useCallback(() => {
    run(async (send) => {
      // Both are read-only; an unavailable optional status is never treated as permission.
      const [raw, config] = await Promise.all([
        send(study ? "local?backtest_id=" + study : "local"),
        send("status").then(aiStatus).catch(() => undefined),
      ]);
      const next = aiReport(raw.report);
      if (next.provider !== "local") throw Error();
      return () => {
        setStatus(config);
        setCurrent(next);
        markChecked(true);
        tick(Date.now());
        message("");
      };
    });
  }, [run, study]);
  const restore = useCallback(() => {
    const serial = ++restoreSerial.current;
    setRestored(false);
    void pendingKey(device, study)
      .then(async (key) => ({ key, record: await loadPending(key) }))
      .then(({ key, record }) => {
        if (serial !== restoreSerial.current || session.current !== device) return;
        storage.current = key;
        putPending(record);
        if (record) requested.current = record.snapshot_id;
        setRestored(true);
      })
      .catch(() => {
        if (serial === restoreSerial.current && session.current === device)
          message("无法读取待确认请求；已暂停发起外部分析。");
      });
  }, [device, putPending, study]);
  useFocusEffect(
    useCallback(() => {
      let shown = true;
      const onState = (value: string) => {
        gate.reset();
        working(false);
        markChecked(false);
        setRestored(false);
        restoreSerial.current++;
        session.current = value === "active" && shown ? device : undefined;
        foreground(!!session.current);
        if (!session.current) return;
        const next = readPreferences();
        preferences(next);
        if (!next.preview) setCurrent(undefined);
        tick(Date.now());
        refresh();
        restore();
      };
      onState(AppState.currentState ?? "active");
      const change = AppState.addEventListener("change", onState);
      return () => {
        shown = false;
        restoreSerial.current++;
        gate.reset();
        session.current = undefined;
        change.remove();
      };
    }, [device, gate, refresh, restore]),
  );
  useEffect(() => {
    if (!active || !current || current.expires_at <= clock) return;
    const delay = Math.max(0, Math.min(current.expires_at - Date.now() + 1, 15000));
    const timer = setTimeout(() => tick(Date.now()), delay);
    return () => clearTimeout(timer);
  }, [clock, active, current]);
  const getCompleted = useCallback(async (
    send: Invoke, next: AiJob, snapshot: string, apply: (next: () => void, transportError?: boolean) => boolean,
  ) => {
    if (next.state !== "complete" || !next.report_id) return;
    try {
      const report = aiReport((await send("reports/" + next.report_id + "?current=true")).report);
      if (report.report_id !== next.report_id || report.snapshot_id !== snapshot) throw Error();
      apply(() => {
        setDetailRetry(undefined);
        setCurrent((latest) => latest?.snapshot_id === report.snapshot_id ? report : latest);
        if (report.fallback_reason) message("已降级至本地分析 · " + reasonLabel(report.fallback_reason));
        tick(Date.now());
      });
    } catch {
      apply(() => {
        setDetailRetry(next);
        message("分析已完成，暂时无法读取详情；可重试或查看历史。");
      }, true);
    }
  }, []);
  const accept = useCallback(async (
    send: Invoke, next: AiJob, record: PendingAi, key: string,
    apply: (next: () => void, transportError?: boolean) => boolean,
  ) => {
    if (!apply(() => {
      requested.current = record.snapshot_id;
      setJob(next);
      setDetailRetry(undefined);
      message(next.state === "cancelled" ? "请求已取消" : "");
    })) return;
    if (activeAiJob(next)) return;
    // The server's terminal job state is independent of report-detail fetch.
    try {
      await writePending(key);
      apply(() => putPending(undefined));
    } catch {
      apply(() => message("无法清除待确认请求，重新核对后再发起新请求。"));
    }
    await getCompleted(send, next, record.snapshot_id, apply);
  }, [getCompleted, putPending]);
  const recover = useCallback(() => {
    const record = waiting.current;
    const key = storage.current;
    if (!record || !key || !restored) return;
    run(async (send, apply) => {
      const response = await send("jobs/by-request/" + record.request_id);
      if (response.job === null) {
        if (missingRequestExpired(record, Date.now())) {
          if (!apply(() => {})) return;
          await writePending(key);
          return () => {
            putPending(undefined);
            setJob(undefined);
            message("服务端未接收原请求，等待已过期；如需要，请手动重新发起。");
          };
        }
        return;
      }
      const next = aiJob(response.job);
      if (job && next.id !== job.id) throw Error();
      await accept(send, next, record, key, apply);
    });
  }, [accept, job, putPending, restored, run]);
  useEffect(() => {
    if (!active || busy || error || !pending || !restored) return;
    const timer = setTimeout(recover, 2500);
    return () => clearTimeout(timer);
  }, [active, busy, error, pending, recover, restored]);
  const local = checked && !error && freshAiReport(current, clock);
  function requestReport() {
    const key = storage.current;
    if (!key || !restored || waiting.current || !checked || error ||
        !p.external || !mayRequestAi(status) || !current ||
        !freshAiReport(current, Date.now()) || activeAiJob(job)) return;
    run(async (send, apply, valid) => {
      const record = await newPending(current.snapshot_id);
      if (!valid()) return;
      await writePending(key, record);
      if (!apply(() => {
        putPending(record);
        setJob(undefined);
        setDetailRetry(undefined);
        requested.current = record.snapshot_id;
      })) return;
      const next = aiJob((await send("reports", {
        snapshot_id: record.snapshot_id, request_id: record.request_id,
      })).job);
      await accept(send, next, record, key, apply);
    });
  }
  function cancel() {
    const record = waiting.current;
    const key = storage.current;
    if (!record || !key || !job || !activeAiJob(job)) return;
    run(async (send, apply) => {
      const next = aiJob((await send("jobs/" + job.id + "/cancel", {})).job);
      if (next.id !== job.id) throw Error();
      await accept(send, next, record, key, apply);
      if (next.state !== "cancelled") apply(() => message("请求已处理，无法取消或撤回费用"));
    });
  }
  function retryCompleted() {
    const snapshot = requested.current;
    if (!detailRetry || !snapshot) return;
    run((send, apply) => getCompleted(send, detailRetry, snapshot, apply));
  }
  function load(before?: number) {
    run(async (send) => {
      const next = aiHistory(await send("reports" + (before === undefined ? "" : "?before=" + before)), before);
      return () => {
        setHistory((old) => {
          const map = new Map((before === undefined ? [] : old ?? []).map((x) => [x.report_id, x]));
          next.items.forEach((x) => map.set(x.report_id, x));
          return Array.from(map.values()).slice(-100);
        });
        setCursor(next.next);
        setDetail(undefined);
      };
    });
  }
  function show(report: AiReport) {
    run(async (send) => {
      const found = aiReport((await send("reports/" + report.report_id)).report);
      if (found.report_id !== report.report_id) throw Error();
      return () => setDetail(found);
    });
  }
  return { p, active, busy, error, notice, status, current, local, job, pending, restored, detailRetry,
    history, cursor, detail, load, show, refresh, recover, restore, retryCompleted,
    requestReport, cancel, message, clearHistory: () => {
      setHistory(undefined);
      setCursor(null);
      setDetail(undefined);
    }};
}

function Button({ label, onPress, disabled = false }: {
  label: string; onPress: () => void; disabled?: boolean;
}) {
  const s = useStyles();
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ disabled }} disabled={disabled}
      onPress={onPress} style={[s.button, disabled && s.disabled]}>
      <Text style={disabled ? s.note : s.buttonText}>{label}</Text>
    </Pressable>
  );
}

function ReportView({ report, historic, tell }: {
  report: AiReport; historic: boolean; tell: (s: string) => void;
}) {
  const s = useStyles();
  const [expanded, expand] = useState(false);
  const [sources, showSources] = useState(false);
  const pin = new Set(["risk", "limits", "backtest"]);
  const sections = expanded ? report.sections : report.sections.filter((item, i) => i < 3 || pin.has(item.id));
  const heading = (historic ? "历史快照 · " : "") + aiProviderLabel(report.provider);
  return (
    <View style={s.group}>
      <Text style={s.heading}>{heading}</Text>
      <Text style={s.note}>数据时间 {date(report.data_as_of)} · 生成 {date(report.generated_at)}</Text>
      <Text style={s.note}>快照有效期至 {date(report.expires_at)} · 不用于自动交易</Text>
      {!!report.fallback_reason && <Text style={s.alert}>已降级至本地分析 · {reasonLabel(report.fallback_reason)}</Text>}
      {sections.map((item) => (
        <View key={item.id} style={s.section}>
          <Text style={pin.has(item.id) ? [s.heading, s.alert] : s.heading}>{item.title}</Text>
          <Text selectable style={s.text}>{item.text}</Text>
        </View>
      ))}
      {report.sections.length > 3 && <Button label={expanded ? "折叠完整报告" : "展开完整报告"} onPress={() => expand(!expanded)} />}
      <Button label={sources ? "隐藏报告来源" : "查看报告来源"} onPress={() => showSources(!sources)} />
      {sources && <>
        <Text selectable style={s.note}>行情：BingX BTC/USDT USDT 本位永续 · 报告规则 {report.schema_version} · 提示词 {report.prompt_version}</Text>
        <Text selectable style={s.note}>快照 ID：{report.snapshot_id} · 校验：{report.provider === "local" ? "本地规则" : report.provider === "mock" ? "模拟测试" : report.validation_status}</Text>
        {report.source_references.map((ref, i) => <Text selectable key={i} style={s.note}>{ref}</Text>)}
      </>}
      <Button label="复制分析报告" onPress={() => {
        if (!historic && !freshAiReport(report, Date.now())) {
          tell("报告已过期，请刷新或从历史查看");
          return;
        }
        void setStringAsync([heading, "数据时间 " + date(report.data_as_of), "快照 " + report.snapshot_id,
          ...report.sections.map((part) => part.title + "\n" + part.text)].join("\n\n"))
          .then((ok) => tell(ok ? "已复制分析报告" : "无法复制分析报告"))
          .catch(() => tell("无法复制分析报告"));
      }} />
    </View>
  );
}

export function AiPanel({ backtestId }: { backtestId?: string }) {
  const s = useStyles();
  const { device } = useContext(Plans);
  const key = useRef<{ device?: Device; index: number }>({ device, index: 0 });
  if (key.current.device !== device) key.current = { device, index: key.current.index + 1 };
  const study = backtestId && /^[A-Za-z0-9_-]{1,64}$/.test(backtestId) ? backtestId : undefined;
  if (backtestId && !study) return null;
  if (!device)
    return <View style={s.card}><Text style={s.heading}>智能分析报告</Text>
      <Text style={s.note}>结构化报告需连接专用 HTTPS 后端并配置设备凭据。上方多周期量化分析不依赖外部 AI。</Text></View>;
  return <ReportSession key={key.current.index + ":" + (study ?? "live")} device={device} study={study} />;
}

function ReportSession({ device, study }: { device: Device; study?: string }) {
  const s = useStyles();
  const a = useAiPanel(device, study);
  return (
    <View style={s.card}>
      <Text style={s.title}>{study ? "回测解释 · 历史模拟" : "智能分析报告"}</Text>
      <Text style={s.note}>
        {a.status?.provider === "mock" ? "模拟 AI，仅测试；不会调用真实模型" : a.status ? mayRequestAi(a.status) ? a.p.external ? "可主动请求 AI 辅助解释" : "外部 AI 本机入口关闭" :
          "AI 分析未启用 · " + (a.status.reason ? reasonLabel(a.status.reason) : "服务器未开放") : "AI 服务状态未验证"}
      </Text>
      <View style={s.actions}>
        <Button label="刷新本地报告" onPress={a.refresh} disabled={!a.active || a.busy} />
        {mayRequestAi(a.status) && a.p.external && (
          <Button label="请求 AI 解释" onPress={a.requestReport}
            disabled={!a.active || !a.local || a.busy || !a.restored || !!a.pending || activeAiJob(a.job)} />
        )}
        <Button label={a.history ? "关闭历史报告" : "查看历史报告"}
          onPress={() => a.history ? a.clearHistory() : a.load()} disabled={!a.active || a.busy} />
      </View>
      {a.pending && !activeAiJob(a.job) && <View style={s.group}>
        <Text style={s.text}>正在确认先前请求；不会自动重新发送。</Text>
        <Button label="核对先前请求" onPress={a.recover} disabled={!a.active || a.busy || !a.restored} />
      </View>}
      {!a.restored && !!a.notice && <Button label="重新读取待确认请求" onPress={a.restore}
        disabled={!a.active || a.busy} />}
      {a.detailRetry && <Button label="重试读取已完成报告" onPress={a.retryCompleted}
        disabled={!a.active || a.busy} />}
      {activeAiJob(a.job) && <View style={s.group}>
        <Text style={s.text}>AI 分析生成中 · 不影响行情和风控</Text>
        <Button label="取消分析请求" onPress={a.cancel} disabled={a.busy || !a.active} />
      </View>}
      {a.job?.state === "cancelled" && <Text style={s.note}>AI 请求已取消</Text>}
      {a.job?.state === "complete" && <Text style={s.note}>分析请求已完成；以下按真实来源标注</Text>}
      {a.job?.state === "failed" && <Text style={s.alert}>AI 分析失败 · {reasonLabel(a.job.reason)}</Text>}
      {!!a.error && <Text accessibilityLiveRegion="polite" style={s.alert}>{a.error}</Text>}
      {!!a.notice && <Text accessibilityLiveRegion="polite" style={s.note}>{a.notice}</Text>}
      {a.current && (a.local && a.active ? <ReportView key={a.current.report_id} report={a.current} historic={false} tell={a.message} /> :
        <Text style={s.alert}>报告已过期或暂不可确认；旧报告不作为当前结论。</Text>)}
      {a.history && <View style={s.group}>
        <Text style={s.heading}>历史报告 · 只读</Text>
        {!a.history.length && <Text style={s.note}>暂时没有历史报告</Text>}
        {a.history.map((r) => <Button key={r.report_id} disabled={!a.active || a.busy}
          label={aiProviderLabel(r.provider) + " · " + date(r.generated_at)} onPress={() => a.show(r)} />)}
        {a.cursor !== null && <Button label="加载更多历史报告" onPress={() => a.load(a.cursor!)} disabled={!a.active || a.busy} />}
        {a.detail && a.active && <ReportView key={a.detail.report_id} report={a.detail} historic tell={a.message} />}
      </View>}
    </View>
  );
}

export function AiSettings() {
  const s = useStyles();
  const { device } = useContext(Plans);
  const [p, set] = useState(readPreferences);
  const [status, put] = useState<AiStatus>();
  const [info, note] = useState("");
  const saveGate = useRef(new AiRequestGate()).current;
  const statusGate = useRef(new AiRequestGate()).current;
  useFocusEffect(useCallback(() => {
    set(readPreferences());
    put(undefined);
    note("");
    const ctrl = device && statusGate.begin();
    if (ctrl) void endpoint(device, "status", ctrl)
      .then((x) => { if (statusGate.valid(ctrl)) put(aiStatus(x)); })
      .catch(() => { if (statusGate.valid(ctrl)) note("无法核对服务器 AI 状态"); })
      .finally(() => statusGate.finish(ctrl));
    return () => { statusGate.reset(); saveGate.reset(); };
  }, [device, statusGate, saveGate]));
  function change(patch: Partial<typeof defaults>) {
    const ctl = saveGate.begin();
    if (!ctl) return;
    const next = { ...p, ...patch };
    void SecureStore.setItemAsync(preferenceKey, JSON.stringify(next))
      .then(() => { if (saveGate.valid(ctl)) set(next); })
      .catch(() => { if (saveGate.valid(ctl)) note("无法保存本机分析偏好"); })
      .finally(() => saveGate.finish(ctl));
  }
  return (
    <View style={s.card}>
      <Text style={s.title}>分析与 AI</Text>
      <Text style={s.text}>本地量化分析不需要外部模型，需连接项目后端 · 自动降级开启</Text>
      <View style={s.toggle}><Text style={s.text}>允许手动请求外部 AI（仅本机入口）</Text>
        <Switch accessibilityLabel="允许手动请求外部 AI" value={p.external}
          onValueChange={(value) => change({ external: value })} />
      </View>
      <View style={s.toggle}><Text style={s.text}>保留有效报告的会话预览</Text>
        <Switch accessibilityLabel="保留有效报告的会话预览" value={p.preview}
          onValueChange={(value) => change({ preview: value })} />
      </View>
      <Text style={s.note}>服务：{!device ? "未配置设备授权" : !status ? "未核对" : status.provider === "mock" ? "模拟 AI（仅测试）" : mayRequestAi(status) ? "可用（仍需手动请求）" : "外部 AI 关闭，使用本地报告"}</Text>
      {status && <>
        <Text style={s.note}>模型：{status.model || "无外部模型"} · 服务缓存 {status.cache_ttl_seconds} 秒</Text>
        <Text style={s.note}>请求 {status.usage.requests} 次 · 真实 {status.usage.real} 次 · 模拟 {status.usage.simulated} 次</Text>
        <Text style={s.note}>日剩余 {status.usage.daily_remaining} USD · 月剩余 {status.usage.monthly_remaining} USD（估算）</Text>
      </>}
      <Text style={s.note}>客户端不开通付费服务、不保存模型密钥、不上传交易账户信息。只有服务端授权且你主动请求，才可使用外部解释；不改变任何策略与风控结果。</Text>
      {!!info && <Text style={s.alert}>{info}</Text>}
    </View>
  );
}

const useStyles = themedStyles((colors) => StyleSheet.create({
  card: { padding: 16, gap: 10, borderRadius: 14, backgroundColor: colors.surface, borderColor: colors.border, borderWidth: 1 },
  group: { gap: 8 },
  section: { gap: 5, paddingVertical: 8, borderTopColor: colors.border, borderTopWidth: StyleSheet.hairlineWidth },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  button: { minHeight: 48, paddingHorizontal: 11, paddingVertical: 10, borderRadius: 9, backgroundColor: colors.control, justifyContent: "center" },
  disabled: { opacity: 0.65 },
  buttonText: { color: colors.accent, lineHeight: 22 },
  toggle: { minHeight: 48, flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: 8, justifyContent: "space-between" },
  title: { fontSize: 20, color: colors.text, fontWeight: "700" },
  heading: { fontSize: 16, color: colors.text, fontWeight: "700" },
  note: { color: colors.muted, lineHeight: 21, flexShrink: 1 },
  text: { color: colors.body, lineHeight: 24, flexShrink: 1 },
  alert: { color: colors.warning, lineHeight: 22 },
}));
