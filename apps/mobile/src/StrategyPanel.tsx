import { themedStyles, useTheme } from "./theme";
import { useState, useContext, useEffect, useRef, type ReactNode } from "react";
import {
  Alert,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
  AppState,
} from "react-native";
import { useFocusEffect } from "expo-router";
import { useCallback } from "react";
import * as Clipboard from "expo-clipboard";
import { Plans, call } from "./plans";
import {
  fields,
  names,
  sections,
  side,
  stamp,
  copyText,
  currentRows,
  currentCandidates,
  validRecord,
  type RecordView,
  type Form,
} from "./strategy";

const useStyles = themedStyles((colors) => StyleSheet.create({
  card: {
    padding: 16,
    backgroundColor: colors.surface,
    gap: 9,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: colors.border,
  },
  h: { fontSize: 17, fontWeight: "700", color: colors.text },
  detail: {
    color: colors.muted,
    lineHeight: 22,
    fontSize: 14,
    fontVariant: ["tabular-nums"],
  },
  row: { flexDirection: "row", gap: 8, flexWrap: "wrap" },
  button: {
    justifyContent: "center",
    minHeight: 46,
    paddingHorizontal: 13,
    paddingVertical: 8,
    borderRadius: 10,
    backgroundColor: colors.control,
  },
  input: {
    color: colors.text,
    fontSize: 16,
    padding: 12,
    backgroundColor: colors.input,
    borderRadius: 10,
    minHeight: 48,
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
  return <Text style={[s.detail, { color: color ?? muted }]}>{children}</Text>;
}
function Button({
  label,
  onPress,
  active = false,
  busy = false,
}: {
  label: string;
  onPress: () => void;
  active?: boolean;
  busy?: boolean;
}) {
  const s = useStyles();
  const { colors } = useTheme();
  const { accent: mint } = colors;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: active, disabled: busy }}
      disabled={busy}
      onPress={onPress}
      style={[s.button, active && { backgroundColor: colors.selected }]}
    >
      <Note color={active ? mint : colors.body}>{label}</Note>
    </Pressable>
  );
}
export function Brief() {
  const s = useStyles();
  const { colors: { accent: mint, danger: red, warning: amber } } = useTheme();
  const { active, data, error } = useContext(Plans);
  return (
    <View style={s.card}>
      <Text style={s.h}>策略观察 · {active.length} 张有效</Text>
      {data?.direction && (
        <Note>
          {data.direction} · 4h {data.regime}
        </Note>
      )}
      {active.map(({ snapshot: t, state }) => (
        <Note key={t.id} color={t.side === 1 ? mint : red}>
          {t.name} · {side(t.side)} · {state} · {t.grade}
        </Note>
      ))}
      {!active.length && data?.configured && data.ready && (
        <Note>当前无符合条件的策略，继续观察。</Note>
      )}
      {!!error && <Note color={amber}>{error}</Note>}
      {data && (
        <>
          <Note color={data.ready ? mint : amber}>
            {data.ready ? "行情已核对" : "暂停发布"} ·{" "}
            {data.reasons.join(" · ") || "持续监控"}
          </Note>
          <Note>
            {data.as_of ? stamp(data.as_of) : "待首次更新"} · 仅供手动参考
          </Note>
        </>
      )}
    </View>
  );
}
export function RiskForm() {
  const s = useStyles();
  const { colors: { muted, warning: amber } } = useTheme();
  const { device, save, clear } = useContext(Plans);
  const [form, set] = useState<Form>({});
  const [token, auth] = useState("");
  const [selected, select] = useState<string[]>([]);
  const [message, show] = useState("");
  const [busy, working] = useState(false);
  useEffect(() => {
    if (device) {
      set(device.form);
      auth(device.token);
      select(device.enabled);
    }
  }, [device]);
  async function submit(remove = false) {
    working(true);
    show("");
    try {
      if (remove) {
        await clear();
        auth("");
        set({});
        select([]);
        show("已停用并清除设备配置，历史记录仍保留");
      } else {
        await save(token, form, selected);
        show("已保存并启用，等待行情复核");
      }
    } catch (e) {
      show(e instanceof Error ? e.message : "保存失败，请重试");
    } finally {
      working(false);
    }
  }
  return (
    <View style={s.card}>
      <Text style={s.h}>风险设置 · 手动确认</Text>
      <Note>
        仅用于本人专用 HTTPS
        后端。设备凭据由你自己的服务签发，禁止填写交易所密钥。风险设置保存在本机，加密传输至私有服务内存，私有库保留仓位和风险快照。
      </Note>
      <TextInput
        style={s.input}
        accessibilityLabel="专用设备凭据"
        autoCorrect={false}
        autoCapitalize="none"
        secureTextEntry
        placeholderTextColor={muted}
        placeholder="64 位设备凭据"
        value={token}
        onChangeText={auth}
        maxLength={64}
      />
      <Note color={amber}>
        百分数填 1 表示
        1%。费率、滑点与资金费均为正数假设。倍数只限制名义规模，不估算强平价。
      </Note>
      {(Object.keys(fields) as (keyof Form)[]).map((k) => (
        <View key={k}>
          <Note>{fields[k][0]}</Note>
          <TextInput
            style={s.input}
            accessibilityLabel={fields[k][0]}
            placeholderTextColor={muted}
            placeholder="未设置"
            keyboardType="decimal-pad"
            value={form[k] ?? ""}
            maxLength={19}
            onChangeText={(v) => set((x) => ({ ...x, [k]: v }))}
          />
        </View>
      ))}
      <Note>允许的策略 · 至少选择一项</Note>
      <View style={s.row}>
        {names.map((x) => (
          <Button
            key={x}
            label={x}
            active={selected.includes(x)}
            onPress={() =>
              select((a) =>
                a.includes(x) ? a.filter((y) => y !== x) : [...a, x],
              )
            }
          />
        ))}
      </View>
      <Note color={amber}>
        变更或停用会使当前计划失效。关闭应用不会停止后端监控。
      </Note>
      <Button
        active
        label={busy ? "正在核验…" : "确认参数并启用"}
        busy={busy}
        onPress={() => void submit()}
      />
      {device && (
        <Button
          label="停用并清除本机配置"
          busy={busy}
          onPress={() => void submit(true)}
        />
      )}
      {!!message && <Note color={amber}>{message}</Note>}
    </View>
  );
}

type Journal = { at: number; state: string; note: string };
export function StrategyList() {
  const s = useStyles();
  const { colors: { warning: amber, accent: mint, danger: red } } = useTheme();
  const { active, device, data, time } = useContext(Plans);
  const [filter, change] = useState("有效");
  const [history, list] = useState<RecordView[]>([]);
  const [cursor, next] = useState<number>();
  const [id, open] = useState("");
  const [events, journal] = useState<Journal[]>([]);
  const [message, show] = useState("");
  const epoch = useRef(0);
  function reset() {
    epoch.current++;
    open("");
    journal([]);
    show("");
  }
  useEffect(() => {
    reset();
    list([]);
    change("有效");
    const sub = AppState.addEventListener("change", () => {
      reset();
      list([]);
      change("有效");
    });
    return () => {
      epoch.current++;
      sub.remove();
    };
  }, [device]);
  useFocusEffect(
    useCallback(
      () => () => {
        epoch.current++;
      },
      [],
    ),
  );
  const [sideFilter, chooseSide] = useState("");
  const [grade, chooseGrade] = useState("");
  const [stateFilter, chooseState] = useState("");
  const [days, chooseDays] = useState("");
  const applied = useRef("");
  const saving = useRef(false);
  const archived = filter === "历史";
  const candidates = currentCandidates(data, time);
  async function older(before?: number) {
    reset();
    change("历史");
    if (!before) {
      list([]);
      next(undefined);
    }
    if (!device) return;
    const gen = epoch.current;
    try {
      if (!before) {
        const parts = ["limit=10"];
        if (sideFilter) parts.push("side=" + sideFilter);
        if (grade) parts.push("grade=" + encodeURIComponent(grade));
        if (stateFilter) parts.push("state=" + encodeURIComponent(stateFilter));
        if (days) parts.push("since=" + (Date.now() - Number(days) * 86400000));
        applied.current = parts.join("&");
      }
      const page = await call(
        device,
        "tickets/list?" + applied.current + (before ? "&before=" + before : ""),
        new AbortController(),
        undefined,
        "monitor",
      );
      if (gen !== epoch.current) return;
      if (!page.rows.every(validRecord)) throw Error();
      list((old) => (before ? [...old, ...page.rows].slice(-50) : page.rows));
      next(page.cursor ?? undefined);
    } catch {
      if (gen === epoch.current) show("无法读取历史，请重试");
    }
  }
  async function expand(key: string) {
    reset();
    if (id === key || !device) return;
    open(key);
    const gen = epoch.current;
    try {
      const detail = await call(
        device,
        "history/" + key,
        new AbortController(),
      );
      if (
        gen === epoch.current &&
        detail.record.snapshot.id === key &&
        detail.events.every(
          (e: Journal) =>
            typeof e.note === "string" && typeof e.state === "string",
        )
      )
        journal(detail.events);
    } catch {
      if (gen === epoch.current) show("事件暂不可用");
    }
  }
  async function archive(key: string) {
    if (!device || saving.current) return;
    saving.current = true;
    const gen = epoch.current;
    try {
      await call(
        device,
        "archive",
        new AbortController(),
        { id: key },
        "monitor",
      );
      if (epoch.current === gen) await older();
    } catch {
      if (gen === epoch.current) show("归档失败，请检查连接后重试");
    } finally {
      saving.current = false;
    }
  }
  async function copy(row: RecordView) {
    if (!device) return;
    const gen = epoch.current;
    try {
      const json = await call(device, "current", new AbortController());
      const verified = currentRows(json, Date.now()).find(
        (x) => x.snapshot.id === row.snapshot.id,
      );
      if (
        !verified ||
        gen !== epoch.current ||
        verified.state !== row.state ||
        JSON.stringify(verified.snapshot) !== JSON.stringify(row.snapshot)
      )
        throw Error();
      if (!(await Clipboard.setStringAsync(copyText(verified, Date.now()))))
        throw Error();
      show("已复制，含仓位和风险数据，请注意剪贴板隐私。");
    } catch {
      if (gen === epoch.current) show("快照或状态无法复核，未复制");
    }
  }
  function choices(labels: string[], value: string, set: (v: string) => void) {
    return (
      <View style={s.row}>
        {labels.map((label) => (
          <Button
            key={label}
            label={label}
            active={value === label}
            onPress={() => set(value === label ? "" : label)}
          />
        ))}
      </View>
    );
  }
  const rows = archived
    ? history
    : active.filter(
        (x) =>
          filter === "有效" ||
          (filter === "等待入场"
            ? ["等待入场", "已进入区间"].includes(x.state)
            : x.state === filter),
      );
  return (
    <>
      <Brief />
      <View style={s.row}>
        {["有效", "待观察", "等待入场", "入场条件满足", "历史"].map((x) => (
          <Button
            key={x}
            label={x}
            active={filter === x}
            onPress={() => {
              if (x === "历史") void older();
              else {
                reset();
                change(x);
              }
            }}
          />
        ))}
      </View>
      {filter === "待观察" ? (
        candidates.length ? (
          candidates.map((x) => (
            <View key={x.name + x.side} style={s.card}>
              <Text style={s.h}>
                {x.name} · {side(x.side)}
              </Text>
              <Note>{x.evidence}</Note>
              <Note>观察截止 {stamp(x.expires)}</Note>
              <Note color={amber}>
                待观察 ·{" "}
                {x.confirmed ? "信号已确认，仍须核验风险与去重" : "入场未确认"}{" "}
                · 非正式策略
              </Note>
            </View>
          ))
        ) : (
          <Note>暂无可展示候选</Note>
        )
      ) : (
        <>
          {archived && (
            <View style={s.card}>
              <Text style={s.h}>历史筛选</Text>
              <View style={s.row}>
                {[1, -1].map((d) => (
                  <Button
                    key={d}
                    label={side(d)}
                    active={sideFilter === String(d)}
                    onPress={() =>
                      chooseSide(sideFilter === String(d) ? "" : String(d))
                    }
                  />
                ))}
                {["1", "7", "30"].map((v) => (
                  <Button
                    key={v}
                    label={"近" + v + "天"}
                    active={days === v}
                    onPress={() => chooseDays(days === v ? "" : v)}
                  />
                ))}
              </View>
              {choices(
                ["正常观察风险", "较高风险", "高风险"],
                grade,
                chooseGrade,
              )}
              {choices(
                [
                  "等待入场",
                  "已进入区间",
                  "入场条件满足",
                  "触及TP1",
                  "触及TP2",
                  "触及TP3",
                  "触及止损",
                  "已失效",
                  "已过期",
                  "监控暂停",
                  "事件顺序不确定",
                  "已归档",
                ],
                stateFilter,
                chooseState,
              )}
              <Button label="应用筛选" onPress={() => void older()} active />
              <Note color={amber}>
                历史快照 · 含失效、过期及暂停记录。仅供核对，不表示当前有效。
              </Note>
            </View>
          )}
          {!rows.length && <Note>此分类暂无记录</Note>}
          {rows.map((row) => {
            const t = row.snapshot;
            const remaining = Math.max(0, Math.ceil((t.expires - time) / 1000));
            return (
              <View key={t.id} style={s.card}>
                <Text style={[s.h, { color: t.side === 1 ? mint : red }]}>
                  {t.name} · {side(t.side)}
                </Text>
                <Note color={archived ? amber : mint}>
                  {archived ? "历史 · " : ""}
                  {row.state} · {t.grade} · {t.score.total} 分
                </Note>
                <Note>
                  {t.plan.low} – {t.plan.high} USDT ·{" "}
                  {archived ? stamp(t.published) : "剩余 " + remaining + " 秒"}
                </Note>
                <Button
                  label={id === t.id ? "收起详情" : "查看详情"}
                  onPress={() => void expand(t.id)}
                />
                {id === t.id && (
                  <>
                    {sections(row).map(([header, ...lines]) => (
                      <View key={header}>
                        <Text style={s.h}>{header}</Text>
                        {lines.map((v, i) => (
                          <Note key={i}>{v}</Note>
                        ))}
                      </View>
                    ))}
                    {!archived && (
                      <Button
                        active
                        label="核验并复制完整策略单"
                        onPress={() => void copy(row)}
                      />
                    )}
                    {row.state !== "已归档" && (
                      <Button
                        label="手动归档"
                        onPress={() =>
                          Alert.alert(
                            "停止跟踪这张策略单？",
                            "归档会保留原始快照和全部事件，不代表平仓。",
                            [
                              { text: "取消" },
                              {
                                text: "归档",
                                onPress: () => void archive(t.id),
                              },
                            ],
                          )
                        }
                      />
                    )}
                    <Text style={s.h}>状态事件 · 展开时读取</Text>
                    {events.map((e, i) => (
                      <Note key={i}>
                        {stamp(e.at)} · {e.state} · {e.note}
                      </Note>
                    ))}
                  </>
                )}
              </View>
            );
          })}
          {archived && cursor && (
            <Button label="更早记录" onPress={() => void older(cursor)} />
          )}
        </>
      )}
      {!!message && <Note color={amber}>{message}</Note>}
      <Note>
        评分不代表胜率。触价、条件满足和实际成交相互独立。本应用不执行交易。
      </Note>
    </>
  );
}
