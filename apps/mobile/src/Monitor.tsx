import { themedStyles, useTheme } from "./theme";
import {
  createContext,
  useContext,
  useState,
  useRef,
  useEffect,
  type ReactNode,
} from "react";
import {
  AppState,
  Modal,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
  StyleSheet,
  Alert,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Plans, call, type Device } from "./plans";
import { sections, stamp, validRecord } from "./strategy";
import { permission, local, listen } from "./local";
import {
  categories,
  sources,
  modes,
  levels,
  validMessage,
  checkStatus,
  signature,
  canInterrupt,
  freshNotices,
  route,
  clock,
  parseClock,
  checkedInt,
  requestId,
  type Status,
  type Notice,
  type Rule,
  type Preferences,
} from "./notices";
const useStyles = themedStyles((colors) => StyleSheet.create({
  panel: {
    backgroundColor: colors.surface,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: colors.border,
    padding: 16,
    gap: 11,
  },
  row: { flexDirection: "row", gap: 8, flexWrap: "wrap", alignItems: "center" },
  heading: { fontSize: 18, fontWeight: "700", color: colors.text },
  text: {
    fontSize: 14,
    lineHeight: 22,
    color: colors.muted,
    fontVariant: ["tabular-nums"],
  },
  btn: {
    paddingHorizontal: 13,
    minHeight: 46,
    justifyContent: "center",
    borderRadius: 12,
    backgroundColor: colors.control,
  },
  input: {
    backgroundColor: colors.input,
    borderRadius: 10,
    color: colors.text,
    paddingHorizontal: 12,
    minHeight: 48,
    fontSize: 16,
  },
}));
function Note({
  children,
  color,
}: {
  children: ReactNode;
  color?: string;
}) {
  const s = useStyles();
  const { colors: { muted } } = useTheme();
  return <Text style={[s.text, { color: color ?? muted }]}>{children}</Text>;
}
function Button({
  label,
  on,
  selected = false,
  busy = false,
}: {
  label: string;
  on: () => void;
  selected?: boolean;
  busy?: boolean;
}) {
  const s = useStyles();
  const { colors } = useTheme();
  const { accent: mint, text: white } = colors;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected, disabled: busy }}
      disabled={busy}
      style={[
        s.btn,
        selected && { backgroundColor: colors.selected },
        busy && { opacity: 0.5 },
      ]}
      onPress={on}
    >
      <Note color={selected ? mint : white}>{label}</Note>
    </Pressable>
  );
}
function Field({
  label,
  value,
  on,
  numeric = false,
}: {
  label: string;
  value: string;
  on: (v: string) => void;
  numeric?: boolean;
}) {
  const s = useStyles();
  return (
    <View style={{ gap: 5 }}>
      <Note>{label}</Note>
      <TextInput
        accessibilityLabel={label}
        value={value}
        onChangeText={on}
        maxLength={numeric ? 19 : 48}
        keyboardType={numeric ? "decimal-pad" : "default"}
        style={s.input}
      />
    </View>
  );
}
const tabs = {
  messages: "消息",
  rules: "价格提醒",
  risks: "预警",
  settings: "设置",
} as const;
type Tab = keyof typeof tabs;
type Page = {
  tab: Tab;
  message?: { id: number; sent: number };
  risk?: number;
  rule?: string;
};
type Context = {
  snapshot?: Status;
  error: string;
  access: string;
  open: (p: Page) => void;
  refresh: () => void;
  request: () => Promise<void>;
};
const Watch = createContext<Context>({
  error: "",
  access: "待检查",
  open: () => {},
  refresh: () => {},
  request: async () => {},
});
const monitor = (
  d: Device,
  path: string,
  ctrl: AbortController,
  body?: unknown,
) => call(d, path, ctrl, body, "monitor");
export function MonitorProvider({ children }: { children: ReactNode }) {
  const { device } = useContext(Plans);
  return <Session device={device}>{children}</Session>;
}
function Session({
  device,
  children,
}: {
  device?: Device;
  children: ReactNode;
}) {
  const s = useStyles();
  const { colors } = useTheme();
  const { accent: mint, text: white, warning: amber } = colors;
  const [snapshot, set] = useState<Status>(),
    [error, warn] = useState(""),
    [page, open] = useState<Page>(),
    [banner, show] = useState<Notice>(),
    [access, grant] = useState("待检查");
  const [revision, refresh] = useState(0),
    known = useRef(new Set<string>()),
    generation = useRef(0);
  useEffect(() => {
    set(undefined);
    show(undefined);
    open(undefined);
    known.current.clear();
    if (device)
      return listen((id, sent) =>
        open({ tab: "messages", message: { id, sent } }),
      );
  }, [device]);
  useEffect(() => {
    if (!device) return;
    const d = device;
    const session = generation.current;
    let preferences: Preferences | undefined;
    let timer: ReturnType<typeof setTimeout>,
      ctrl: AbortController,
      epoch = 0;
    function stop() {
      epoch++;
      preferences = undefined;
      clearTimeout(timer);
      ctrl?.abort();
      set(undefined);
      show(undefined);
    }
    async function poll(id: number) {
      ctrl = new AbortController();
      try {
        const value = checkStatus(await monitor(d, "status", ctrl));
        if (epoch !== id || generation.current !== session) return;
        preferences = value.preferences;
        set(value);
        warn("");
        const items = freshNotices(value, known.current, Date.now());
        if (known.current.size > 512)
          known.current = new Set([...known.current].slice(-128));
        show((previous) =>
          items[0] ??
          (previous && canInterrupt(previous, value.preferences, Date.now())
            ? previous
            : undefined),
        );
        try {
          const access = await permission();
          if (epoch !== id) return;
          grant(access);
          await local(items, value.preferences, () =>
            epoch === id && generation.current === session ? preferences : undefined,
          );
        } catch {
          if (epoch === id) grant("本地通知不可用，站内信仍可读");
        }
      } catch {
        if (epoch === id) {
          preferences = undefined;
          set(undefined);
          show(undefined);
          warn("后端暂不可用，监控状态未知 · 正在重试");
        }
      } finally {
        if (epoch === id) timer = setTimeout(() => void poll(id), 5000);
      }
    }
    function change(active: boolean) {
      stop();
      if (active) void poll(epoch);
    }
    const sub = AppState.addEventListener("change", (state) =>
      change(state === "active"),
    );
    change(AppState.currentState !== "background");
    return () => {
      stop();
      sub.remove();
    };
  }, [device, revision]);
  useEffect(() => {
    if (banner) {
      const id = setTimeout(() => show(undefined), 6000);
      return () => clearTimeout(id);
    }
  }, [banner]);
  const context = {
    snapshot,
    error,
    access,
    open,
    refresh: () => {
      generation.current++;
      show(undefined);
      refresh((x) => x + 1);
    },
    request: async () => {
      if (snapshot) grant(await permission(snapshot.preferences));
    },
  };
  return (
    <Watch.Provider value={context}>
      {children}
      {banner && snapshot && canInterrupt(banner, snapshot.preferences, Date.now()) && !page && (
        <Pressable
          accessibilityRole="button"
          style={[
            s.panel,
            {
              position: "absolute",
              top: 55,
              left: 14,
              right: 14,
              borderColor: mint,
            },
          ]}
          onPress={() => {
            show(undefined);
            open({ tab: "messages", message: banner });
          }}
        >
          <Note color={mint}>新消息 · {categories[banner.category]}</Note>
          <Note color={white}>{banner.title}</Note>
        </Pressable>
      )}
      {device && page && (
        <Modal
          visible
          onRequestClose={() => open(undefined)}
          animationType="slide"
        >
          <SafeAreaView
            style={{
              flex: 1,
              backgroundColor: colors.background,
              padding: 14,
              gap: 12,
            }}
          >
            <View style={[s.row, { justifyContent: "space-between" }]}>
              <Text style={s.heading}>监控中心</Text>
              <Button label="关闭" on={() => open(undefined)} />
            </View>
            <View style={s.row}>
              {(Object.keys(tabs) as Tab[]).map((tab) => (
                <Button
                  key={tab}
                  label={tabs[tab]}
                  selected={page.tab === tab}
                  on={() => open({ tab })}
                />
              ))}
            </View>
            <ScrollView
              key={JSON.stringify(page)}
              keyboardShouldPersistTaps="handled"
              contentContainerStyle={{ gap: 12, paddingBottom: 50 }}
            >
              {!!error && (
                <Note color={amber}>{error} · 已载入内容仅作历史核对</Note>
              )}
              <Content key={JSON.stringify(page)} device={device} page={page} />
            </ScrollView>
          </SafeAreaView>
        </Modal>
      )}
    </Watch.Provider>
  );
}
export function MonitorCard({ settings = false }: { settings?: boolean }) {
  const s = useStyles();
  const { colors: { accent: mint, warning: amber } } = useTheme();
  const { device, time } = useContext(Plans);
  const { snapshot: x, error, open, access } = useContext(Watch);
  const fresh = x && Math.abs(time - x.time) < 12000;
  const ready =
    fresh &&
    x.tasks.monitor &&
    x.tasks.strategy &&
    x.config.running &&
    x.freshness === "live";
  if (!device) return <Note>监控中心需在设置中连接个人后端。</Note>;
  return (
    <View style={s.panel}>
      <View style={[s.row, { justifyContent: "space-between" }]}>
        <Text style={s.heading}>自动监控</Text>
        <Note color={ready ? mint : amber}>
          {!fresh
            ? "状态未知"
            : !x.config.running
              ? "已暂停"
              : ready
                ? "● 运行中"
                : "行情待核验"}
        </Note>
      </View>
      {fresh ? (
        <>
          <Note>
            市场风险 · {ready ? levels[x.risk ?? 0] : "待核验"}　待发送{" "}
            {x.pending}
          </Note>
          <Note>
            最近信号 ·{" "}
            {x.signal
              ? x.signal.kind +
                " / " +
                x.signal.name +
                " · " +
                stamp(x.signal.at)
              : "等待评估"}
          </Note>
          {x.alert && (
            <Button
              label={
                x.alert.code + (x.alert.recovered ? " · 已结束" : " · 查看")
              }
              on={() => open({ tab: "risks", risk: x.alert?.id })}
            />
          )}
          <Note>
            上次分析 {x.last_analysis ? stamp(x.last_analysis) : "—"}
            {"\n"}计划检查 {x.next ? stamp(x.next) : "—"}
          </Note>
          <Note>
            站内消息 · {x.tasks.monitor ? "服务在线" : "不可用"}　远程推送待配置
          </Note>
        </>
      ) : (
        <Note color={amber}>{error || "正在核对监控服务…"}</Note>
      )}
      {settings && <Note>本地通知 · {access}</Note>}
      <View style={s.row}>
        <Button
          selected
          label={"消息中心" + (fresh ? " · " + x.unread : "")}
          on={() => open({ tab: "messages" })}
        />
        <Button label="价格提醒" on={() => open({ tab: "rules" })} />
        <Button label="预警记录" on={() => open({ tab: "risks" })} />
        <Button label="监控设置" on={() => open({ tab: "settings" })} />
      </View>
    </View>
  );
}
type Send = (path: string, body: unknown, after?: () => void) => void;
function Content({ device, page }: { device: Device; page: Page }) {
  const s = useStyles();
  const { colors: { warning: amber, muted, text: white, accent: mint } } = useTheme();
  const { refresh, snapshot } = useContext(Watch);
  const { tab } = page;
  const [category, filter] = useState(""),
    [items, list] = useState<any[]>([]),
    [cursor, more] = useState<number>(),
    [busy, setBusy] = useState(false),
    [notice, say] = useState(""),
    [loading, load] = useState(true),
    [detail, show] = useState<string[]>([]),
    [editing, edit] = useState<{ id: string; revision: number; body: Rule }>(),
    [hits, history] = useState(page.rule);
  const request = useRef<AbortController | null>(null),
    lock = useRef(false);
  const [revision, reset] = useState(0);
  function stop() {
    request.current?.abort();
    request.current = null;
    lock.current = false;
  }
  async function run(work: (ctrl: AbortController) => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    say("");
    const ctrl = new AbortController();
    request.current = ctrl;
    try {
      await work(ctrl);
    } catch (e) {
      if (request.current === ctrl)
        say(e instanceof Error ? e.message : "加载失败，请重试");
    } finally {
      if (request.current === ctrl) {
        lock.current = false;
        setBusy(false);
        load(false);
      }
    }
  }
  async function expand(m: Notice, ctrl: AbortController) {
    const dest = route(m, Date.now());
    const lines = [
      m.title,
      stamp(m.sent) + " · " + levels[m.level],
      "站内已发送 · 设备接收未确认",
    ];
    if (dest?.page === "ticket") {
      const r = await call(device, "history/" + dest.key, ctrl);
      if (!validRecord(r.record) || r.record.snapshot.id !== dest.key)
        throw Error("快照无法核验");
      lines.push("策略历史 · 仅供核对", ...sections(r.record).flat());
    } else if (dest?.page === "risk") {
      const r = await monitor(device, "risks?id=" + dest.key, ctrl);
      if (r.items[0]) lines.push(...riskText(r.items[0]));
    } else if (dest?.page === "hits") {
      const r = await monitor(device, "hits?rule=" + dest.key, ctrl);
      for (const h of r.items)
        lines.push(stamp(h.at) + " · " + h.value + " USDT");
    } else if (m.expires <= Date.now())
      lines.push("消息已过期，仅保留历史内容");
    await monitor(device, "read", ctrl, { id: m.id });
    if (request.current !== ctrl) return;
    show(lines);
    list((rows) =>
      rows.map((x) => (x.id === m.id ? { ...x, seen: Date.now() } : x)),
    );
    refresh();
  }
  function fetchPage(before?: number) {
    void run(async (ctrl) => {
      if (tab === "settings") return;
      const params = ["limit=20"];
      if (category) params.push("category=" + category);
      if (before) params.push("before=" + before);
      if (page.message) params.push("id=" + page.message.id);
      if (page.risk) params.push("id=" + page.risk);
      if (hits) params.push("rule=" + hits);
      const r = await monitor(
        device,
        (hits ? "hits" : tab) + "?" + params.join("&"),
        ctrl,
      );
      if (request.current !== ctrl) return;
      if (
        !Array.isArray(r.items) ||
        r.items.length > 20 ||
        r.items.some((x: any) => !validRow(hits ? "hits" : tab, x))
      )
        throw Error("消息数据无效");
      list((prev) => (before ? [...prev, ...r.items].slice(-100) : r.items));
      more(r.cursor);
      const m = r.items[0];
      if (
        page.message &&
        m &&
        m.id === page.message.id &&
        m.sent === page.message.sent
      )
        await expand(m, ctrl);
    });
  }
  useEffect(() => {
    function start() {
      stop();
      list([]);
      show([]);
      more(undefined);
      load(true);
      fetchPage();
    }
    start();
    const sub = AppState.addEventListener("change", (state) => {
      if (state === "active") start();
      else {
        stop();
        setBusy(false);
        say("已暂停 · 当前为缓存记录");
      }
    });
    return () => {
      stop();
      sub.remove();
    };
  }, [device, category, revision, hits]);
  const send: Send = (path, body, after) =>
    void run(async (ctrl) => {
      await monitor(device, path, ctrl, body);
      if (request.current !== ctrl) return;
      refresh();
      after?.();
      say("已保存");
      if (tab !== "settings") reset((x) => x + 1);
    });
  return (
    <>
      {!!notice && <Note color={amber}>{notice}</Note>}
      {tab === "settings" ? (
        snapshot ? (
          <Options x={snapshot} send={send} busy={busy} />
        ) : (
          <Note>等待已授权的后端响应</Note>
        )
      ) : (
        <>
          {tab === "messages" && !page.message && (
            <View style={s.row}>
              {Object.entries({ "": "全部", ...categories }).map(([k, v]) => (
                <Button
                  key={k}
                  selected={category === k}
                  label={v}
                  on={() => filter(k)}
                />
              ))}
              <Button
                busy={busy}
                label="全部已读"
                on={() => send("read-all", {})}
              />
            </View>
          )}
          {tab === "rules" && !hits && (
            <RuleEditor
              key={editing?.id ?? "new"}
              current={editing}
              close={() => edit(undefined)}
              busy={busy}
              send={send}
            />
          )}
          {hits && <Button label="返回提醒" on={() => history(undefined)} />}
          {!!detail.length && (
            <View style={s.panel}>
              {detail.map((v, i) => (
                <Note key={i} color={i ? muted : white}>
                  {v}
                </Note>
              ))}
              <Button label="收起详情" on={() => show([])} />
            </View>
          )}
          <View style={s.row}>
            <Text style={s.heading}>{hits ? "触发历史" : tabs[tab]}</Text>
            <Button label="刷新" busy={busy} on={() => reset((x) => x + 1)} />
          </View>
          {!items.length && <Note>{loading ? "正在读取…" : "暂无记录"}</Note>}
          {items.map((x) => (
            <View key={x.id} style={s.panel}>
              {hits ? (
                <Note>
                  {stamp(x.at)} · {String(x.value)} USDT
                </Note>
              ) : tab === "messages" ? (
                <>
                  <Note color={x.seen ? muted : mint}>
                    {x.seen ? "已读" : "未读"} ·{" "}
                    {categories[x.category as keyof typeof categories]} ·{" "}
                    {stamp(x.sent)}
                  </Note>
                  <Button
                    label={x.title}
                    busy={busy}
                    on={() => void run((ctrl) => expand(x, ctrl))}
                  />
                </>
              ) : tab === "risks" ? (
                riskText(x).map((v, i) => (
                  <Note key={i} color={i ? muted : amber}>
                    {v}
                  </Note>
                ))
              ) : (
                <>
                  <Text style={s.heading}>
                    {x.body.name} · {x.enabled ? "启用" : "已停用"}
                  </Text>
                  <Note>
                    {sources[x.body.source as keyof typeof sources]} ·{" "}
                    {modes[x.body.mode as keyof typeof modes]} {x.body.target} ·{" "}
                    {x.body.repeat ? "重复" : "单次"}
                    {"\n"}
                    {x.body.expires
                      ? "到期 " + stamp(x.body.expires)
                      : "长期有效"}
                  </Note>
                  <View style={s.row}>
                    <Button busy={busy} label="编辑" on={() => edit(x)} />
                    <Button
                      busy={busy}
                      label={x.enabled ? "暂停" : "启用"}
                      on={() =>
                        send("toggle", {
                          id: x.id,
                          revision: x.revision,
                          enabled: !x.enabled,
                        })
                      }
                    />
                    <Button label="触发历史" on={() => history(x.id)} />
                    <Button
                      busy={busy}
                      label="删除"
                      on={() =>
                        Alert.alert("删除提醒？", "保留历史触发记录。", [
                          { text: "取消" },
                          {
                            text: "确认删除",
                            onPress: () => send("remove", { id: x.id }),
                          },
                        ])
                      }
                    />
                  </View>
                </>
              )}
            </View>
          ))}
          {!!cursor && (
            <Button label="更早记录" busy={busy} on={() => fetchPage(cursor)} />
          )}
        </>
      )}
    </>
  );
}
function validRow(kind: string, x: any) {
  if (!x || !Number.isSafeInteger(x.cursor)) return false;
  if (kind === "messages") return validMessage(x);
  if (kind === "hits")
    return Number.isSafeInteger(x.at) && typeof x.value === "string";
  if (kind === "risks")
    return (
      typeof x.code === "string" &&
      Number.isSafeInteger(x.at) &&
      !!x.body &&
      Number.isInteger(x.level)
    );
  return (
    typeof x.id === "string" &&
    /^[a-f0-9]{32}$/.test(x.id) &&
    Number.isInteger(x.revision) &&
    typeof x.body?.name === "string" &&
    typeof x.body.target === "string" &&
    Object.hasOwn(modes, x.body.mode) &&
    Object.hasOwn(sources, x.body.source)
  );
}
function riskText(x: any) {
  return [
    x.code + " · " + levels[x.level],
    stamp(x.at) +
      (x.recovered ? " · 已结束 " + stamp(x.recovered) : " · 处理中"),
    "条件 " + JSON.stringify(x.body.threshold),
    "观测 " + JSON.stringify(x.body.value),
    String(x.body.quality) + " · " + String(x.body.source),
  ];
}
function RuleEditor({
  current,
  send,
  busy,
  close,
}: {
  current?: { id: string; revision: number; body: Rule };
  send: Send;
  busy: boolean;
  close: () => void;
}) {
  const s = useStyles();
  const { colors: { warning: amber } } = useTheme();
  const [rule, set] = useState<Rule>(
    current?.body ?? {
      name: "",
      target: "",
      source: "price",
      mode: "above",
      repeat: false,
      enabled: true,
      window: 300,
      cooldown: 300,
      expires: null,
    },
  );
  const [window, period] = useState(String(rule.window)),
    [cooldown, wait] = useState(String(rule.cooldown)),
    [hours, expiry] = useState(""),
    [error, warn] = useState("");
  const id = useRef(requestId());
  function save() {
    try {
      const expires = hours
        ? Date.now() + checkedInt(hours, 1, 87600) * 3600000
        : rule.expires;
      if (
        !rule.name.trim() ||
        !/^\d{1,10}(\.\d{1,8})?$/.test(rule.target) ||
        Number(rule.target) <= 0 ||
        (["rise", "fall"].includes(rule.mode) && Number(rule.target) > 100)
      )
        throw Error("请填写名称及有效正数阈值，百分比不超过 100");
      if (expires && expires <= Date.now()) throw Error("请重新设置有效期");
      const payload = {
        ...rule,
        expires,
        window: checkedInt(window, 60, 86400),
        cooldown: checkedInt(cooldown, 0, 86400),
      };
      warn("");
      send(
        current ? "edit" : "create",
        {
          id: current?.id ?? id.current,
          revision: current?.revision,
          rule: payload,
        },
        () => {
          id.current = requestId();
          set({ ...rule, name: "", target: "" });
          close();
        },
      );
    } catch (e) {
      warn((e as Error).message);
    }
  }
  return (
    <View style={s.panel}>
      <Text style={s.heading}>{current ? "编辑提醒" : "创建价格提醒"}</Text>
      <Field
        label="名称"
        value={rule.name}
        on={(name) => set({ ...rule, name })}
      />
      <View style={s.row}>
        {(Object.keys(sources) as (keyof typeof sources)[]).map((source) => (
          <Button
            key={source}
            label={sources[source]}
            selected={source === rule.source}
            on={() => set({ ...rule, source })}
          />
        ))}
      </View>
      <View style={s.row}>
        {(Object.keys(modes) as (keyof typeof modes)[]).map((mode) => (
          <Button
            key={mode}
            label={modes[mode]}
            selected={mode === rule.mode}
            on={() => set({ ...rule, mode })}
          />
        ))}
      </View>
      <Field
        label={
          ["rise", "fall"].includes(rule.mode) ? "变化幅度 %" : "目标价 USDT"
        }
        numeric
        value={rule.target}
        on={(target) => set({ ...rule, target })}
      />
      {["rise", "fall"].includes(rule.mode) && (
        <Field
          label="窗口秒数 · 60 至 86400"
          numeric
          value={window}
          on={period}
        />
      )}
      <Field label="冷却秒数 · 0 至 86400" numeric value={cooldown} on={wait} />
      <Field
        label={
          "有效小时数 · 留空" +
          (rule.expires ? "保留至 " + stamp(rule.expires) : "长期有效")
        }
        numeric
        value={hours}
        on={expiry}
      />
      <View style={s.row}>
        {rule.expires && (
          <Button
            label="取消到期时间"
            on={() => {
              set({ ...rule, expires: null });
              expiry("");
            }}
          />
        )}
        <Button
          label={rule.repeat ? "重复 · 离开后再触发" : "单次"}
          selected={rule.repeat}
          on={() => set({ ...rule, repeat: !rule.repeat })}
        />
        <Button
          label={rule.enabled ? "已启用" : "暂停"}
          selected={rule.enabled}
          on={() => set({ ...rule, enabled: !rule.enabled })}
        />
      </View>
      <Note>按采样价判断，短暂触价可能漏报。标记价和指数价的更新较慢。</Note>
      {!!error && <Note color={amber}>{error}</Note>}
      <Button
        busy={busy}
        selected
        label={current ? "保存修改" : "创建提醒"}
        on={save}
      />
      {current && <Button label="取消" on={close} />}
    </View>
  );
}
const switches = {
  enabled: "全部通知",
  ...categories,
  local: "安卓本地通知",
  sound: "声音",
  vibration: "振动",
  critical: "严重风险跳过静默与门槛",
};
function Options({ x, send, busy }: { x: Status; send: Send; busy: boolean }) {
  const s = useStyles();
  const { colors: { warning: amber } } = useTheme();
  const { access, request } = useContext(Watch);
  const [p, set] = useState<Preferences>(x.preferences);
  const [form, update] = useState({
    start: clock(p.start),
    end: clock(p.end),
    score: String(p.score),
    cooldown: String(p.cooldown),
    seconds: String(x.config.seconds),
    signal_cooldown: String(x.config.signal_cooldown),
    retention_days: String(x.config.retention_days),
  });
  const [error, warn] = useState("");
  function save(config: boolean) {
    try {
      warn("");
      if (config)
        send("config", {
          seconds: checkedInt(form.seconds, 2, 8),
          signal_cooldown: checkedInt(form.signal_cooldown, 0, 86400),
          retention_days: checkedInt(form.retention_days, 0, 3650),
        });
      else
        send("preferences", {
          ...p,
          start: parseClock(form.start),
          end: parseClock(form.end),
          cooldown: checkedInt(form.cooldown, 0, 86400),
          score: checkedInt(form.score, 0, 100),
          zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        });
    } catch (e) {
      warn((e as Error).message);
    }
  }
  const field = (key: keyof typeof form, label: string) => (
    <Field
      label={label}
      numeric={key !== "start" && key !== "end"}
      value={form[key]}
      on={(value) => update({ ...form, [key]: value })}
    />
  );
  return (
    <>
      <View style={s.panel}>
        <Text style={s.heading}>
          自动监控 · {x.config.running ? "运行开关已开" : "已暂停"}
        </Text>
        <Note>
          最近采样 {x.observed ? stamp(x.observed) : "—"} · {x.freshness}
        </Note>
        <Button
          label={x.config.running ? "暂停监控" : "启动或恢复"}
          busy={busy}
          on={() => send(x.config.running ? "pause" : "resume", {})}
        />
        {field("seconds", "定时检查间隔 · 2 至 8 秒")}
        {field("signal_cooldown", "同类信号冷却秒数")}
        {field("retention_days", "运行日志保留天数 · 0 表示不清理")}
        <Button
          selected
          busy={busy}
          label="保存监控设置"
          on={() => {
            if (form.retention_days !== "0")
              Alert.alert(
                "启用定期清理？",
                "只清理超过保留天数的任务运行记录。",
                [{ text: "取消" }, { text: "确认", onPress: () => save(true) }],
              );
            else save(true);
          }}
        />
      </View>
      <View style={s.panel}>
        <Text style={s.heading}>消息偏好</Text>
        <Note>本地权限 · {access}　远程推送待配置</Note>
        <Button
          label="检查并请求通知权限"
          busy={busy}
          on={() => void request().catch(() => warn("请在系统设置中检查权限"))}
        />
        <View style={s.row}>
          {(Object.keys(switches) as (keyof typeof switches)[]).map((k) => (
            <Button
              key={k}
              label={switches[k] + (p[k] ? " · 开" : " · 关")}
              selected={p[k]}
              on={() => set({ ...p, [k]: !p[k] })}
            />
          ))}
        </View>
        <Note>最低等级 · 已关闭类别不会收到例外提醒</Note>
        <View style={s.row}>
          {levels.map((label, minimum) => (
            <Button
              key={minimum}
              label={label}
              selected={p.minimum === minimum}
              on={() => set({ ...p, minimum })}
            />
          ))}
        </View>
        {field("score", "最低策略评分 · 0 至 100")}
        {field("cooldown", "通知冷却秒数")}
        <Note>
          使用设备时区 {Intl.DateTimeFormat().resolvedOptions().timeZone}{" "}
          保存。起止相同表示不静默。
        </Note>
        {field("start", "静默开始 HH:mm")}
        {field("end", "静默结束 HH:mm")}
        {!!error && <Note color={amber}>{error}</Note>}
        <Button
          label="保存通知设置"
          selected
          busy={busy}
          on={() => save(false)}
        />
        <Button
          label="测试站内通道"
          busy={busy}
          on={() => send("test", { id: requestId() })}
        />
        <Note>
          测试遵守通知设置。仅前台接收更新，后台或关闭应用后请重新打开查看站内信。系统通知渠道设置优先。
        </Note>
      </View>
    </>
  );
}
