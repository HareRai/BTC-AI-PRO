# 第七阶段回测报告指标完整性矩阵

范围：第五阶段的完整回测报告仍是原始研究入口；第七阶段只解释用户选择的已完成回测，不重算或扩充策略。依据为 [永久规范 §5–6](../../AGENTS.md)、[需求 §11–12](../../PROJECT_SPEC.md)、[第五阶段验收](PHASE_05.md)、已批准第七阶段指令 §4.5／§14／§19，以及 [第三次复验](https://github.com/HareRai/BTC-AI-PRO/pull/10#pullrequestreview-6465829562)。**必**：当前已选有效回测必须可查；**条**：有本区间可核验统计时显示，缺失标不可用或无此区间；**选**：仍可在回测详情审计，不是 AI 报告必须；**外**：AI 摘要原规范未要求；**无**：当前未单列或不适用，不从别处补值。

## 来源和输出位置

- 原始可审计材料为模拟成交 `trade.net/gross/fees/slippage/funding/r` 与分段各自账户曲线；`backend/app/backtest/metrics.py` 的 `trade_stats`、`performance`、`drawdown`、`benchmarks` 是生产计算。交易是平仓后的模拟成交，保本计入分母但非胜、非负。每个研究分段以独立回放账户计算，分段之间不可当作全区间可相加子集。
- 数据库 `backtest_run.report` 按 JSON 保持原件；以下 `M` 表示 `metrics`（回测结果汇总），`T` 表示 `validation.table[train|validation|holdout]`（历史产物也可有原样 `holdout`），`W` 表示 `validation` 测试窗口结果；API 路径为 `/api/v1/backtests/{id}` 及其 `/validation`，共同的数学字段名称不变。
- AI 快照字段是 `backtest.numeric_metrics[full|train|validation|holdout|rolling][指标 ID]`。证据编号为 `backtest`，每个区间在同一证据段中有唯一 `指标明细[scope]` 和指标 ID。Local 与 Mock 使用同一份程序生成的 Section；Android 使用既有 `ReportView` 显示该文本，不解析计算。这一合约不为模型新增权限，不改变 `ai-report-1` API 包装。
- 校验：计数整数精确；金额 USDT 保留十进制及符号；`比例` 是原始比率、不是百分数数值，`倍` 与 `R` 不可交换。分段的人读胜率百分数最多两位，十进制四舍五入，机器核查仍保留原比例。数值合约不使用统一容差、不会填造空字段。0 不是缺失；零交易胜率、平均盈亏比、盈利因子、平均 R 不可用；当全亏时平均盈亏比不定义但盈利因子可为 0，全赢无亏损时两者不可用。原钱包权益、风险参数、策略规则均未改。
- 测试引用：E＝`test_ai_backtest_economics.py`（独立账本至 SQLite、API、快照、Local 和 Mock）；V＝`test_ai_metric_verifier.py`（正确对照、定向变异及错误证据），A＝`ai-backtest-ui.test.mjs`（实际安卓报告组件模拟）。逐项实测记录见[验收正文](PHASE_07.md)，不以此矩阵替代日志。

## 必列及条件性列项：稳定 ID、单位、口径和字段

| 指标 ID | 全区间 | 训练、验证、留出 | 滚动测试 | 口径、显示及自动化 |
| --- | --- | --- | --- | --- |
| 起止 / `windows` | 必：`config.start/end`，UTC 毫秒 | 条：T.start/end | 条：`len(W.walk)` 个；训练窗不冒充测试期，不拼为连续区间 | 正整数时间，核对对应区间；E/V |
| `trades` | 必：M.trades | 条：T.trades | 条：W.walk_trades | 已平仓模拟成交笔数；精确，E/V |
| `wins` | 必：M.wins | 条：T.wins | 条：W.walk_wins | 单笔净收益大于零；E/V |
| `losses` | 必：M.losses | 条：T.losses | 无：不推断 | 单笔净收益小于零；E/V |
| `win_rate` | 必：M.win_rate | 条：T.win_rate | 条：W.walk_win_rate | 胜场／全部已平仓笔数；0 至 1，滚动按测试交易数加权；E/V/A |
| `return_rate` | 必：M.total_return | 条：T.return_rate | 条：W.walk_mean | (期末权益−初始资金)／初始资金；滚动是窗口算术平均，不是复利；E/V |
| `drawdown` | 必：M.max_drawdown | 条：T.drawdown | 外：单窗已有 drawdown，但不定义合并回撤 | 同范围权益峰谷比例，不能用金额；E/V |
| `net` | 必：M.net | 条：T.net | 外：不合并可能重叠的独立账户 | 单笔净额之和，USDT；保留正负，不重扣成本、不拿权益或毛利润代替；E/V/A |
| `payoff` | 必：M.payoff | 条：T.payoff | 外：不平均各窗倍数 | 平均盈利／平均亏损绝对值；无赢或无分母不可用；E/V/A |
| `profit_factor` | 条：M.profit_factor | 条：T.profit_factor | 外：未发布独立总体口径 | 总盈利／亏损总额绝对值；不是 payoff；E/V/A |
| `avg_r` | 条：M.avg_r | 条：T.avg_r | 外：未发布总体口径 | 逐笔风险倍数均值，单位 R；E/V/A |
| `fees` / `slippage` / `funding` | 必：M 同名 | 条：T 同名 | 外：不合并独立测试账户成本 | 分别为账本 USDT 手续费、滑点、带符号资金费；正资金费成本、负为收入；E/V |
| `missing_funding` | 条：M.missing_funding | 条：T.missing_funding | 外：不能重复累计同一结算 | 按次计数，须与金额分别显示；E/V |

## 已审查不列或不可推断的指标

| 指标/标识 | 分类 | 原始来源、统计口径和保留位置 |
| --- | --- | --- |
| 初始资金 `initial`、期末权益 `equity` | 选 | M；币种 USDT，净收益不能用期末权益替换。阶段五回测摘要保留。 |
| 毛盈利 `profit`、毛亏损 `loss`、费用前总量 `gross` | 选 | M 与多空/市场组统计；`profit/loss` 为净单笔正负汇总，不误称为不含费用；`gross` 为账本毛额。 |
| 已实现/未实现变动 | 选/无 | 已平仓模拟净额与资金曲线仍可区分；未实现期末收益不是可伪造的 M 独立指标。 |
| 基准与超额 `benchmarks`（`cash` 不交易、`price_only`/`perpetual` 被动持有/相对表现） | 选 | 以阶段五报告实际 `benchmarks` 键为准，独立资金曲线；不与 AI 分段净收益串用。 |
| 保本交易 `breakeven` | 无 | 原统计未单列字段，不新增推算；保本仍进入已平仓分母。 |
| 平均盈利 `avg_win`、平均亏损 `avg_loss` | 选 | M；USDT；作为 `payoff` 原始输入，仍在回测详情。 |
| 平均持仓时间 `avg_hold_ms`、最长盈/亏连胜 `max_wins/max_losses` | 选 | M；毫秒/笔；未扩充 AI 报告。 |
| 回撤金额/时长/修复时长 `drawdown_amount/duration_ms/recovery_ms` | 选 | M；USDT/毫秒，权益路径或未恢复，不替换比例指标。 |
| 风险调整 `sharpe/sortino/calmar`、波动率、期望收益 `expectancy` | 选 | M 或 T 已提供值，样本或分母不足为无；保留在回测/可信度详情。 |
| R 总和、极值、逐笔 `sum_r/min_r/max_r/r` | 选 | M 及逐笔分析；AI 的平均 R 不代替其他 R 统计。 |
| 风险退出、暂停、回测强平 `risk_events/halted/liquidations` | 选/无 | 模拟事件与暂停在报告保留；交易所真实强平未建模，`liquidations` 为 null。 |
| Maker/Taker 费用、总交易成本 `costs` | 选 | 按已有成交明细费率与阶段五成本对账；总成本由账本提供，不把成本相加第二次扣到 `net`。AI 展示三类基础成本，Maker/Taker 未在验证段强造独立小计。 |
| 参数敏感性、费用/滑点/资金费/延迟等压力 `table.grid/*`、`stress` | 选 | 阶段五的预设候选、同范围压力差值及校验；非新开发，不按胜率自动选策略。 |
| 日/月收益、蒙特卡洛、市场组对比 | 外 | 阶段五研究详情与适用样本限制继续保留；无任何 AI 自行产生统计。 |

## 正文校验补充

第四次修复的[正文契约](PHASE_07_BODY_VERIFICATION.md)要求笔数、时间、胜率等同时匹配结构化明细及实际 Local/Mock 正文；不容许额外事实。旧工件只验证实际记录的段落，新专项验整份报告。
