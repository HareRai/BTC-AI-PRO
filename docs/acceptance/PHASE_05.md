# BTC AI Pro v0.5.0 · 第五阶段开发者验收报告

本报告为开发者自检。正式验收由项目所有者独立进行。本阶段没有启用通知、付费 AI、实盘执行或资金操作。

## PR #8 复验 · minute-3

第五阶段首次独立验收发现两项模拟成交缺陷。以下是修复后的开发者自检，仍待独立复验。[成交顺序](../EXECUTION_MODEL.md)与[适用边界](../BACKTEST_LIMITATIONS.md)以 minute-3 为准。后文第 1 至 6 节保留首次提交的实验与测试记录。

| 版本 | 对应内容 |
| --- | --- |
| [c7980dc](https://github.com/HareRai/BTC-AI-PRO/commit/c7980dc645aad6569b0df88a15c65b60a69c0752) | 首次提交验收的版本，保留[原始复现](evidence/v05/minute-3/before.json) |
| [34ae273](https://github.com/HareRai/BTC-AI-PRO/commit/34ae27334bd90f73877d9f4f5887590ba2bf166d) | minute-3 后端、[复现结果](evidence/v05/minute-3/after.json)、离线任务与历史回放运行版本 |
| [43640be](https://github.com/HareRai/BTC-AI-PRO/commit/43640beb46d4cb93078877416fbaef0bb40d3211) | 安卓执行事件、明细、导出和旧报告提示 |
| [87504ca](https://github.com/HareRai/BTC-AI-PRO/commit/87504caed6a226a91c8a5e01c66e30782ef4ac30) | 补充 9 项边界回归，应用代码与上行相同。版本与最终检查均可在 [PR #8](https://github.com/HareRai/BTC-AI-PRO/pull/8) 核对 |

### 两项缺陷的修复与复现

使用同一份 [check_execution5.py](../../backend/tests/check_execution5.py) 在新旧账本和回放逻辑上运行，输出均与留存文件逐字节相同。下表全部是**合成测试**，上一分钟成交量均为 100 BTC。每个用例独立执行。

| 输入 | 旧版模拟持仓 | 修复结果 |
| --- | ---: | --- |
| 多头市价，OHLC 均为 50000，成交量 0 | 0.2401 BTC | 0，记录 no_liquidity 并撤单 |
| 空头市价，OHLC 均为 50000，成交量 0 | 0.2398 BTC | 0，记录 no_liquidity 并撤单 |
| 多头限价 50050，OHLC 50060 / 50300 / 50049 / 50050 | 0.2401 BTC | 0，记录 ambiguous 与 cancel_first |
| 空头限价 49950，OHLC 49940 / 49951 / 49700 / 49950 | 0.2398 BTC | 0，记录 ambiguous 与 cancel_first |

- 上一已收盘分钟的量参与开盘预估。本分钟量只在收盘核验，不能据此反推事前下单数量。零量不入场、不平仓。市价失败即撤，限价或条件单继续受偏离、到期和持续条件约束。已有仓的止损延至恢复有量时，按恢复开盘与原止损中更差者再计不利滑点，期间照常承担资金费。期末仍无法退出时拒绝出具完整报告。
- 开盘已经越界先撤。开盘已满足价格条件且通过流动性核验的订单，后续偏离不能追溯撤销。分钟内入场与撤单竞争时先撤，若也可能止损则模拟先入场后止损，保留损失与双边费用。入场分钟不兑现止盈。
- [执行回归](../../backend/tests/test_backtest_execution.py)和[边界回归](../../backend/tests/test_backtest_liquidity.py)覆盖多空三类订单、先后顺序、跳空、严格穿透、部分成交、分批退出、跨结算缺量、持仓恢复、账本对账及导出。歧义事件、歧义撤单与歧义交易分列。未成交撤单可在事件和执行事件 CSV 中核查，交易 CSV 不增加虚构行。

### 测试、构建与安全

[本地结果](evidence/v05/minute-3/backend-tests.txt)对应 87504ca。Linux、Python 3.12.16，2026-12-21 04:10:31 至 04:13:36 UTC，路径已脱敏。297 项及 12 个子测试通过，失败与跳过均为 0，有一条 Starlette TestClient 弃用提示。本地安卓测试首次缺少 TypeScript，使用与锁文件一致的 6.0.3 后 25 项全部通过。未改变依赖。

[同版本 CI 50725946136](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50725946136) 的[后端作业](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50725946136/job/156528793141)通过 297 项及 12 个子测试，独立复查回测 72 项、分析与策略 156 项。两组专项已包含在全量统计中。PR #6、#7 回归包含多空反转失效、14 次篡改拒绝、12 份合成快照跨端检查。Ruff、mypy、迁移、依赖审计、敏感路径与密钥模式检查通过。

| 覆盖范围 | 本地与该次 CI | 门槛 |
| --- | ---: | ---: |
| 后端 | 95.06% | 90% |
| 分析 | 99.05% | 90% |
| 策略和风险 | 98.10% | 95% |
| 回测 | 95.18% | 90% |

[安卓作业](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50725946136/job/156528792523)通过 25 项测试、类型检查、依赖审计、Expo 导出与 ARM64 调试编译。调试包 79184903 字节，SHA256 为 ed4ae645e70d1c5a360168e4def45297aa7a998e8b1da7c43fa93537b583221f。未发布包或签名，尚无真机安装、系统目录授权及网络切换验证。

### 长测适用范围与离线任务复核

旧版 42566ede 的 7201 秒实时长测保留原件。使用旧版运行文件重新校验日志，结果与 [verified.json](evidence/v05/verified.json) 一致。57 个运行文件中 52 个未变，变化集中在 app/backtest 下的 api.py、ledger.py、metrics.py、replay.py、report.py。旧记录支持当时的连接、行情和任务稳定性结论，不能证明新版成交模型经受了同等时长的运行。没有重复发起公网长测。

[新版离线复核](evidence/v05/minute-3/jobs.json)于 2026-12-21 04:07:01 至 04:08:39 UTC 使用同一 strict.gz、临时迁移库、真实队列与隔离进程。4 个不同任务中，720 与 180 分钟任务完成，240 分钟任务主动取消，730 天任务因预热不足按预期拒绝。重复请求复用任务。48 次健康检查通过，写入 902 行模拟明细，实时策略表零写入，数据库完整性检查通过。已核验完成任务的报告版本与事件导出，取消和失败任务不能读取报告。此次未接实时行情。

### 修复后真实回放

沿用第 2 节的 BingX 原始快照、冲突隔离和 [quality.json](evidence/v05/minute-3/quality.json)。使用同一份 strict.gz、同一策略版本、成本假设和参数。检查了 57 个运行文件与 jobs.json 中的 SHA256。下表为 2026-12-21 UTC，Linux、Python 3.12.16。最初的 30 日 1h 已完成，另四次计算曾中断。中断日志没有作为结果使用，按原配置从窗口起点重新计算。

| 区间与周期 | 运行时段 | 秒 | 峰值 KiB | 账户数 | 候选 | 有效计划 / 交易 | 完整证据 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 30d-1h | 04:04:41 至 04:09:32 | 291.24 | 346032 | 30 | 1 | 0 / 0 | [报告](evidence/v05/minute-3/30d-1h.json) · [摘要](evidence/v05/minute-3/30d-1h-summary.json) |
| 30d-5m | 05:37:44 至 05:52:32 | 888.35 | 346920 | 30 | 31 | 0 / 0 | [报告](evidence/v05/minute-3/30d-5m.json) · [摘要](evidence/v05/minute-3/30d-5m-summary.json) |
| 90d-5m | 05:37:44 至 06:15:17 | 2253.31 | 436856 | 32 | 272 | 0 / 0 | [报告](evidence/v05/minute-3/90d-5m.json) · [摘要](evidence/v05/minute-3/90d-5m-summary.json) |
| 170d-15m | 05:37:44 至 06:16:34 | 2330.33 | 555748 | 42 | 165 | 0 / 0 | [报告](evidence/v05/minute-3/170d-15m.json) · [摘要](evidence/v05/minute-3/170d-15m-summary.json) |

30 日 5m [独立重复运行](evidence/v05/minute-3/30d-5m-repeat.json)于 05:37:44 至 05:52:43 UTC 完成，用时 898.96 秒，峰值 346188 KiB。两个报告逐字节相同，文件只保存一份。报告 SHA256 为 `0e23d7ba37d9493becdd4864bfa8ee28a61c634b4dd4600e04281c223daffc8a`，含全部明细的规范摘要均为 `b38d73516983ab61536df5ff4beb61fa188cd6a96223f425381980f012c90c16`。

逐组核对旧版，快照、配置、各账户候选与成交、所有原有绩效指标、权益曲线、基准和压力结果一致。八周期区间及预期结算无缺口，四组组合和全部对照账户均无交易。新增歧义、撤单竞争、流动性拒绝及缺量持仓计数均为 0。没有可执行计划进入成交环节，所以真实回放只能检验输入与既有研究结论是否发生变化。两项缺陷的直接验证来自上面的合成测试。胜率、盈利因子和重采样概率仍无法估计。数据覆盖、历史修订与设备限制见第 2、6 节。

### 复验命令

从本次交付的 backend 目录运行。使用原有冻结 strict.gz 并核对第 2 节摘要。运行文件与 34ae273 相同，离线检查脚本随证据提交。

```bash
EV=../docs/acceptance/evidence/v05
FIX=34ae27334bd90f73877d9f4f5887590ba2bf166d
PYTHONPATH=. python tests/check_execution5.py > /tmp/phase5-after.json
cmp /tmp/phase5-after.json "$EV/minute-3/after.json"
pytest -q tests/test_backtest_execution.py tests/test_backtest_liquidity.py
PYTHONPATH=. python tests/check_execution_jobs5.py strict.gz "$FIX" "$EV"
python tests/verify_history5.py "$EV/minute-3" 30d-1h 30d-5m 90d-5m 170d-15m
# 仅在需要从原始快照重算时执行以下命令
for pair in "30 1h" "30 5m" "90 5m" "170 15m"; do
  set -- $pair
  PYTHONPATH=. python tests/check_history5.py strict.gz "$1" "$2" "$FIX" research-output
done
PYTHONPATH=. python tests/check_history5.py strict.gz 30 5m "$FIX" research-repeat
cmp research-output/30d-5m.json research-repeat/30d-5m.json
```

复现旧缺陷时，将同一 check_execution5.py 临时复制到 c7980dc 的 backend/tests 下运行，比对 before.json。旧长测校验须在 42566ede 的运行文件上使用第 5 节的脚本与留存日志，不能在新版跳过源码校验。

## 1. 范围与代码身份（首次送审）

| 项目 | 记录 |
| --- | --- |
| 分支 | feat/phase5-backtesting，目标 main，未合并 |
| 基线 | [a43cc6ef](https://github.com/HareRai/BTC-AI-PRO/commit/a43cc6ef4cf7984c3b5730700c14b0e0c54596c0)，第四阶段 [PR #7](https://github.com/HareRai/BTC-AI-PRO/pull/7) 已合并 |
| 本阶段实施计划 | [d19142cd](https://github.com/HareRai/BTC-AI-PRO/commit/d19142cdd0e9fedb39bfdc138d1205fd76a0322f) |
| 后端运行提交 | [42566ede95df08ebc83b69e52184a46a822693ab](https://github.com/HareRai/BTC-AI-PRO/commit/42566ede95df08ebc83b69e52184a46a822693ab)，minute-2。长测、历史回放和报告摘要绑定此版本 |
| 安卓运行提交 | f05369c54f449cda8886cfed744aedd0c38fddc3 |
| 最终交付提交 | 见本报告所在 PR 的 head.sha 与同 SHA 的 Actions 记录。文档不自引用包含自身内容的 Git 哈希。可在交付检出执行 git rev-parse HEAD 复核 |

### 实现与修正

- [回放引擎](../BACKTEST_ENGINE.md)复用第三阶段指标、结构、状态和第四阶段六类策略的生成、评分、风控、确认及持续规则。引入历史模式，实时发布依然要求在线准入。没有改变正式参数。
- [成交和账本](../EXECUTION_MODEL.md)分开候选、模拟订单、成交、持仓和交易。下一分钟执行，部分入场、三级退出、同根歧义先止损，按事件与最终余额对账。修复可立即成交的限价单滑点越界，并统一压力预估和记账价格。缺结算明确标记，不制造历史费率。
- [绩效](../PERFORMANCE_METRICS.md)及[验证](../STRATEGY_VALIDATION.md)包括净额、成本、回撤、R、基准、状态归属、组合、独立对照、留出、滚动、单参数试验、压力、蒙特卡洛与证据分级。
- [迁移 0007](../BACKTEST_DATABASE.md)添加 backtest_run 和 backtest_row，明细外键、批写、签名去重、终态发布。一个低优先级 Linux 子进程，队列含运行中最多四项，3 GiB 地址空间，4 小时超时。
- [私有 API](../API.md) 提供排队、进度、取消、重跑、分页、历史、比较、删除与 JSON、CSV、Markdown 导出。安卓新增[研究入口](../BACKTESTING.md)，支持配置、后台任务状态、12 种图表、筛选和系统目录选择器。修复未配对设备判空，增加结果版本核对。
- 沿用原有观察时钟测试夹具，使 SQLite 版本退休和读取时间一致，修复跨 UTC 分钟时 test_chart_versions[low] 偶发取不到版本的问题。没有删减断言或修改生产时间检查。

## 2. 真实 BingX 冻结历史

[下载运行](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50673089991) 使用 BTC-USDT 永续公开接口。仅研究，不使用交易所密钥。首次采集因暂时不可用只拿到约 15 天，改为限速和有界退避后获取本次原件。下载运行成功仅表示文件已生成。

| 文件 | SHA256 |
| --- | --- |
| [Actions 原始 ZIP 17386492706](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50673089991/artifacts/17386492706) | 82f5e042213d6c5c51f550178776a041a05a2d1d6d771994f9fcdf0d414d0eca |
| bingx.jsonl.gz | 45f5f992cd22609e5e2db2116f492fb13423ef5ffb5b5fba55a3c02f7393b16b |
| strict.gz | 74e0094286ae4df1edf3d23a67b23691488cf7ed2a3971c3421c2700a98e3e01 |

原始 1m 共 524640 根，从 2025-12-20 16:00 至 2026-12-20 00:00 UTC，左含右不含。原生 5m、15m 近期各 1000 根参与对照。历史结算共 1547 条，原始全时段按 8 小时预期有 240 个内部缺口。完整原件无法通过原有硬检查。2026-01-09、02-13 和 06-23 有 3 个 30m 桶价格冲突，06-23 另有 1 个 1h 冲突。冲突双方价格与量均保留在[原始审计与逐周期质量记录](evidence/v05/quality.json)。

按[隔离规程](../DATA_QUALITY.md)去除截至最后一个冲突结束的所有 1h 及更细周期前缀，后缀从 2026-06-23 18:00 UTC 开始。没有插值、替换价格或按收益筛选。已通过原件重叠价格核验的更高周期仅按收盘可见使用。后缀分钟连续 258120 根，所有重叠 OHLC 一致。成交量仍有逐桶差异，采用连续分钟累加值并保留差异计数。

| 周期 | 可用根数含预热 | 原生重叠检查 | 量不一致桶 |
| --- | ---: | ---: | ---: |
| 1m | 258120 | 基础 | — |
| 5m | 51624 | 1000 | 0 |
| 15m | 17208 | 1000 | 3 |
| 30m | 8604 | 8604 | 19 |
| 1h | 4302 | 4302 | 17 |
| 4h | 5020 | 1075 | 14 |
| 1d | 1370 | 179 | 11 |
| 1w | 341 | 24 | 5 |

各周期在各自保留区间内完整率 100%。30、90 天通过，另取可用的 170 个完整日。180 日含 200 根预热缺 1280 根分钟数据，365 日缺 267680 根，730 日缺 793280 根。均未出具收益。快照为事后下载，不能声称已还原历史上每个时刻首次可见的版本。

## 3. 真实历史回放与可复现性

所有组合和独立策略均使用同一冻结后缀，截止 2026-12-20 00:00 UTC，不含右端点。分钟为执行基准，每组分析八周期。初始模拟资金 10000 USDT，风险 0.5%，绝对上限 50 USDT，名义上限 5000，杠杆 1 倍，同时最多 1 个计划。手续费 Maker 0.02%、Taker 0.06%，双向各 0.03% 不利滑点，历史实际结算时点与费率，成交价代理标记价。各运行区间预热与预期结算缺口均为 0。

| 历史区间与决策频率 | 起日 UTC | 分钟数 | 候选 | 有效计划 / 成交 | 耗时秒 | 进程峰值 KiB | 证据 |
| --- | --- | ---: | ---: | --- | ---: | ---: | --- |
| 30 日 1h 对照 | 11-20 | 43200 | 1 | 0 / 0 | 244.40 | 345376 | [报告](evidence/v05/30d-1h.json) · [摘要](evidence/v05/30d-1h-summary.json) |
| 30 日 5m | 11-20 | 43200 | 31 | 0 / 0 | 996.91 | 343088 | [报告](evidence/v05/30d-5m.json) · [摘要](evidence/v05/30d-5m-summary.json) |
| 90 日 5m | 09-21 | 129600 | 272 | 0 / 0 | 2422.03 | 433512 | [报告](evidence/v05/90d-5m.json) · [摘要](evidence/v05/90d-5m-summary.json) |
| 170 日 15m | 07-03 | 244800 | 165 | 0 / 0 | 2475.71 | 552908 | [报告](evidence/v05/170d-15m.json) · [摘要](evidence/v05/170d-15m-summary.json) |

以上为 Linux Python 3.12.16 实际墙钟和进程 ru_maxrss，包含读取、校验、预热、多个验证账户及报告生成。本次通过命令行并发执行独立对照，机器可见 9 个逻辑处理器、约 9.7 GiB 内存。运行时间受并发负载影响，不是独占性能基准。在线任务服务仍限一个工作进程。

### 六策略单独账户

表中是每个独立账户检测到的候选事件数，非收益、非独立成交次数。同一事实可能在多个决策边界重复出现。各区间重叠，不可把表格相加视为独立样本。

| 策略 | 30 日 1h | 30 日 5m | 90 日 5m | 170 日 15m |
| --- | ---: | ---: | ---: | ---: |
| 趋势跟随 | 0 | 0 | 18 | 6 |
| 趋势回调 | 0 | 0 | 0 | 2 |
| 结构突破 | 1 | 31 | 231 | 145 |
| 震荡区间 | 0 | 0 | 0 | 0 |
| 假突破反转 | 0 | 0 | 3 | 3 |
| 多周期共振 | 0 | 0 | 20 | 9 |

组合在 30 日 5m 共过滤 31 个候选，未确认 20、止损距离异常 2、结构空间不足 9。90 日相应为 194、9、69。170 日为 105、8、50，另有净盈亏比不足 2。所有独立账户与组合均零交易，没有为制造交易降低门槛。90 日及 170 日均观察到上涨、下跌、震荡、高低波动、极端和趋势转换等 4h 状态。缺少实际模拟成交，不能从观察次数推断环境适应性。

最终权益均 10000 USDT，毛收益、手续费、滑点、资金费用、净收益及最大回撤均为 0。空仓与现金基准一致。同期价格基准的期末等值依次为 7595.27、7595.27、5800.10 和 7646.79 USDT。按成本模型推算 1 倍永续多头分别为 7543.54、7543.54、5633.40 和 7278.96 USDT。基准风险不同，空仓不能作为策略有效的证据。

### 验证与压力

- 按时间 60/20/20 锁参拆分，各段均无交易，回撤和收益为零。30 日用 14 日训练及 7 日测试，得到 2 个窗。90 日和 170 日用 45 日训练及 15 日测试，分别得到 3、8 个窗。无样本窗均有原因。配置、分段、试验和全账户结果见报告 validation.table。
- 事先冻结风险比例 0.5、1.0、1.5 三档，固定 50 USDT 风险上限可能压平差异。各档无成交，未找到可评估的稳定区。成本、冲击、资金费、延迟、失败和顺序压力情景均已计算，收益变化全为 0。实际压力承受能力未知。历史极端窗口归因可见 extreme_market_window。连续亏损聚集无真实负样本。
- 历史样本不足以计算胜率、盈利因子、平均 R、相关性或蒙特卡洛分布。统计模块按设计返回不可评估原因。固定种子的重采样行为由人工单元测试验证，不作为真实策略结果。所有组均为“样本不足”。
- 30 日 5m 另一次[同输入重跑](evidence/v05/30d-5m-repeat.json)用时 1016.83 秒，峰值 343112 KiB，报告文件逐字节一致。文件 SHA256 为 81e7995200b9411e58a7b4f8d0c069b82bc6cd8cf10c82a9afa4d00ed8fbd0a3，包含明细的规范结果摘要均为 1eccdc9fcda86d8516ac5c93e59747b1d56a65df89bf7b3ee457a2484ce67955。

## 4. 综合稳定性证据

沿用已通过的 [Actions 50675333662](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50675333662)。[原始 171 行日志](evidence/v05/soak.jsonl)与 Actions 工件 17390884029 以及作业输出逐行一致。[独立离线复核结果](evidence/v05/verified.json)覆盖 57 个运行文件、启动、121 个分钟采样、24 批任务、24 次核对和结束事件。日志 SHA256 为 9ff59f695b783b3350331455ca8729f66d463cdaea1d14ff037ccf9760654b24。未重新启动已通过的长测。

| 项目 | 实测 |
| --- | --- |
| UTC 采样 | 2026-12-20 20:26:19.584 至 22:26:20.578，单调计时 7201.026 秒 |
| 实时数据 | 9 路订阅确认，心跳增加 1441，公开成交消息增加 46061，八个周期每分钟均有推进，断线 0 |
| 状态 | 120 次 live，1 次 limited。限流计数增加 20。策略调度推进 3585 次，异常 0 |
| 回测 | 96 个任务，完成 48、按设计排队取消 24、因特意请求 730 天且缺预热而拒绝 24。24 个验证批次摘要不同 |
| 持久化 | 21648 条明细，数据库文件采样峰值 12189696 字节。实时策略表未写入模拟票据 |
| 接口 | 385 次研究 API 调用，单次最高约 12.1 ms，进程内 TestClient，不代表手机网络延迟 |
| 内存 | Linux 主进程峰值 171220 KiB，子进程峰值 170944 KiB |

另有[较早运行](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50674278274)，未计入上述结果。长测是对 minute-2 运行逻辑与数据流的验证，不涵盖安卓实体设备。

## 5. 回归、跨端、安全与构建

[本地 Python 原始结果](evidence/v05/backend-tests.txt)保留唯一的 TestClient 弃用提示，已将工作区绝对路径替换为占位符。Linux Python 3.12.16，2026-12-21 00:25:21 至 00:28:15 UTC，和多个真实历史研究进程同机。pytest 用时 160.79 秒，通过 263 项，另 12 个子测试通过，失败 0、跳过 0。未删除旧测试。新回测模块与原核心均计入覆盖。

| 范围 | 覆盖率 | 门槛 |
| --- | ---: | ---: |
| 全后端 | 94.85% | 90% |
| 分析 | 99.05% | 90% |
| 策略及风控 | 98.10% | 95% |
| 回测 | 94.59% | 90% |

- tests/test_backtest.py 逐方向手工核算盈亏、滑点、双边费、正负资金费、保证金、R、分批退出、止损优先、跳空、同根歧义、连续亏损与破产。四类盈亏、可成交限价和压力成本有明确预期值。篡改余额会触发核对失败。
- tests/test_backtest_data.py 检查改写和截断未来、未结束的高周期、结构确认越界、缺口拒绝、预热、重复隔离结果、滚动、样本外及固定种子模拟。第三阶段测试额外验证波段在右侧确认前不出现。
- tests/test_backtest_jobs.py 核对重复任务、超时、取消、进程中断、相同输入的摘要、私有 API 和导出。0006→0007→0006→0007 保留原始策略及事件和防改触发器，检查完整性、外键和孤儿明细拒绝。
- 保留前三阶段及 PR #6、#7 专项。两方向无内部冲突的反转均失效，14 次篡改均拒绝。12 份合成多空快照通过已有跨端检查。新增从 Android 表单到实际 FastAPI、1440 分钟合成行情研究、导出及安卓解析的闭环。人工数据仅作程序测试。
- [分支 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50675618354)及[作业摘录](evidence/v05/ci-50675618354.json)对应 1d83e86，当时后端 261 项及 12 子测试，安卓 23 项全部通过。新增迁移和隔离测试后的计数以上表对应运行及 PR 检查为准。Python 依赖检查、pip-audit、npm audit、敏感路径和密钥模式检查通过。Expo 版本、导出和 Android ARM64 原生调试编译通过，构建耗时 8 分 29 秒，APK 79184903 字节，SHA256 为 f6309388227f07014a82232ca41af8f6f2809b5658f2418aab28c184fcbca12e。按现有流程未公开调试包和签名。最终提交对应状态与运行链接见 PR 说明。
- 过程中修复了临时工作流 YAML、安卓 TS18048、图表测试跨分钟不稳定及新增测试数据不足的问题。失败记录保留在提交历史或开发记录中。[安卓复查](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50675438158)已通过。

### 命令与复现

本节为旧版命令。验证旧长测与重现旧回放时，在单独的 42566ede 检出中使用送审版核验脚本与证据目录，按 [回测说明](../BACKTESTING.md)准备隔离环境。测试用临时库。请使用原始下载和相同版本，切勿用最新行情冒充原件。运行验证脚本无需重做实时长测。

```bash
cd backend
python -m pip check
ruff check app tests migrations
ruff format --check app tests migrations
mypy app
pytest -q --cov=app --cov-report=term-missing --cov-fail-under=90 --cov-precision=2
coverage report --include='app/analysis/*' --precision=2 --fail-under=90
coverage report --include='app/strategy/*' --precision=2 --fail-under=95
coverage report --include='app/backtest/*' --precision=2 --fail-under=90
PYTHONPATH=. python tests/check_device_contract.py
PYTHONPATH=. python tests/check_phase4_guards.py
PYTHONPATH=. python tests/check_backtest_device.py
REV=42566ede95df08ebc83b69e52184a46a822693ab
EV=../docs/acceptance/evidence/v05
python tests/verify_phase5.py "$EV/soak.jsonl" "$REV"
python tests/verify_history5.py "$EV" 30d-1h 30d-5m 90d-5m 170d-15m
# 需要重算时，按 DATA_QUALITY.md 解压并生成 strict.gz，先核对运行文件与上游摘要
PYTHONPATH=. python tests/check_history5.py strict.gz 30 5m "$REV" research-output
cd ../apps/mobile
npm ci
npm run check
npm test
npm audit --audit-level=moderate
npx expo install --check
```

历史复现实验只改变天数与频率，详见对应报告中的 config。规范摘要包括全量明细，不从抽样展示曲线反推。verify_history5.py 独立复核发布报告文件哈希、资金守恒、账户、时钟与分割，完整结果摘要需原数据重算。GitHub 下载工件有保留期，需妥善归档原始 ZIP。

## 6. 未决项、费用与独立验收建议

- 暂无安卓真机安装条件。未验证实体机的 SAF 目录授权、弱网及前后台恢复、电池、内存、不同屏幕和签名覆盖安装。未开通公网部署或发布正式安装包。
- 公开数据存在历史修订、价格冲突与量差，实际费率、逐笔深度、历史标记价格和维持保证金资料不完整。没有精确模拟强平。缺失的长区间、成交样本和稳健性限制须在研究结论中保留。详见[限制](../BACKTEST_LIMITATIONS.md)。
- 单机单用户，有界工作进程。中断后重新执行，不支持断点续算。图表抽样，盈亏及 R 分布按当前交易明细页展示，完整交易以 CSV 为准。模拟结果不能升级为实时建议。
- 开发和测试使用现有环境、公开行情及公开仓库普通托管运行器。未购买算力、服务器、EAS、AI 或交易服务，未发生本次授权范围外费用，未查询账户账单。未请求交易所凭据。
- 建议独立验收先复核数据隔离与摘要，再抽查六类策略、财务守恒、缺样本状态和任务中断，最后在安卓实体机验证导出与恢复。商业表现没有作为测试通过条件。未自行批准或合并 PR，未启动第六阶段。

**首次送审时的开发者结论**　已完成上述可执行的开发与技术验证，提交独立审查。历史数据只支持所列区间，尚未获得真实行情成交链路的样本证据，未证明任何交易优势。请保留这些边界后独立判定是否验收。
