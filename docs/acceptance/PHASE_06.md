# BTC AI Pro v0.6.0 第六阶段开发自审

**可提交独立审查，最终验收尚未进行。** 分支 feat/phase6-monitoring-alerts，基线 cc501266c7caa1b780da984f59eedaec8348ffc5。文档前代码 13836e280d8949eaefe6fadecaa986c0f1a3ba8e。最终文档提交与 CI 见 PR 的 Commits 和 Checks。

## 本次任务、已完成功能与实现原理

BTC/USDT 永续公开行情辅助分析。复用单一行情服务和原策略风控，在 SQLite 0008 追加任务、事件、提醒和站内队列，唯一键和事务保护重启与重试。策略单原值保留，触及不推断成交。八周期监控、暂停恢复、六类提醒、风险事件、历史筛选、归档、消息已读、前台本地通知和设置接入现有安卓页面。详见 [监控](../MONITORING.md)、[生命周期](../STRATEGY_LIFECYCLE.md)、[提醒](../ALERTS.md)、[通知](../NOTIFICATIONS.md)、[数据库迁移](../DATABASE.md)、[私有 API](../API.md) 与 [部署](../DEPLOYMENT.md)。

## 测试结果

| 项目 | 自测状态 | 证据与限制 |
|---|---|---|
| 前五阶段回归 | 已通过 | [main CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50759139622)，改动前后端 297 项及 12 子测试，95.06%，移动 25 项。#8 有条件合并，复跑零量和同分钟边界等 34 项，minute-3 输出一致。30 天 1h/5m、90 天 5m、170 天 15m 历史证据复核均零交易，180/365/730 天历史不足 |
| 后端与迁移 | 已通过 | [完整日志](evidence/v06/backend.log)，333 通过另 12 子测试，0 失败 0 跳过。全 app 95.37%，分析 99.05%、策略 97.44%、回测 95.18%、监控 98.09%。迁移至 0008，历史兼容、回滚、并发、备份恢复及分页测试 |
| 信号、状态、预警、通知及 API | 已通过 | 监控相关 36 项含证据反例，策略与分析 156 项，回测 72 项，均为上行子集。确定性样本检查多空与阻断、非法转换、重复、重启、冷却、权限与投递恢复，不能证明盈利或实盘表现 |
| 安卓客户端 | 部分通过 | [移动日志](evidence/v06/android.log)，类型、32 项测试、导出通过，0 失败 0 跳过。组件使用原生替身，非设备实测 |
| 连续真实行情与独立恢复 | 已通过 | 下节实测，限流和数据缺口有记录，未出现正式单 |
| ARM64 构建 | 已通过 | 见下文，真机尚未验证 |
| 远程、后台和部署 | 尚未验证 | 无推送凭据、真机及常驻实例。设备令牌失效测试不适用 |
| 安全与成本 | 部分通过 | 见下文，最终 Actions 单列于 PR |

复现使用 Linux x86_64、Python 3.12 隔离环境，安装 requirements-dev.txt，BTC_DB 指向临时新库。在 backend 运行以下命令，分项门槛按 .github/workflows/phase1.yml 执行。

```sh
export PYTHONPATH=.
pip check
ruff check app tests migrations
ruff format --check app tests migrations
mypy app
alembic upgrade head
alembic current
pytest -q --cov=app --cov-report=term-missing --cov-fail-under=90 --cov-precision=2
for k in analysis:90 strategy:95 backtest:90 monitor:90; do
  coverage report --include="app/${k%:*}/*" --precision=2 --fail-under=${k#*:}
done
python tests/check_device_contract.py
python tests/check_backtest_device.py
python tests/check_phase4_guards.py
pytest -q tests/test_backtest*.py
pytest -q tests/test_strategy.py tests/test_analysis.py
pytest -v tests/test_monitor*.py tests/test_alerts.py tests/test_delivery.py
python tests/check_monitor_load.py
python tests/verify_phase6.py ../docs/acceptance/evidence/v06/soak.jsonl edff6b6115a2b430299d1a61564c9fc8aeb8c08c
```

移动端 apps/mobile 运行 npm ci、npm run check、npm test、npm audit --audit-level=moderate、npm run export:android -- --max-workers 2。日志移除本地工作目录。仍有 TestClient 依赖弃用及 Node 模块类型提示。

## 连续 120 分钟与性能

[GitHub Actions](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50766324045) ubuntu-latest、Python 3.12，edff6b6115a2b430299d1a61564c9fc8aeb8c08c。完整命令及临时环境见 [workflow](../../.github/workflows/phase6-soak.yml)，核心为 `PYTHONPATH=. python -u tests/check_phase6.py`。只计修复后一次连续运行。2026-12-21 UTC 09:10:20.736 至 11:10:21.732，单调时钟 7201.018 秒。 [完整遥测](evidence/v06/soak.jsonl) 与控制台提取结果逐字节一致。[独立复核](evidence/v06/verified.json) 校验 66 个文件及 121 个采样点。原始 ZIP SHA256 a6131f613f243641bab853af9bf63558a23a81904c54b1c591da1205b04eee6c。

- 同一 WS 会话，断开 0，心跳 1440，成交 49871，八周期每分钟有更新，各自计数见 market。REST 954 请求，17 次限流与 17 次错误不叠加，invalid 26。运行质量正常 3375、缺口 128、受限 78、延迟 1，采样争议最大 0。缺口次数非丢失 K 线根数。
- 3582 次任务全部执行成功，失败和跳过均 0。阻断计数 3582，去重 3462，120 次评估全部为暂停，正式单 0。阻断包含重复周期，无法逐条归因。另一次[补充诊断](evidence/v06/diagnostic.jsonl)观察到 1m 极端波动，不能代表前两小时每次原因。未调低阈值。
- 风险记录新增 175，站内写入 287（累计 7 至 294），取消 63，重复与重试均 0，无设备送达证据。同期回测作业 48 完成、24 主动取消、24 预期拒绝 730 天缺历史请求。
- 进程 CPU 107.28 秒，RSS 采样 151624 至 170232 KiB，系统峰值接口 170044 KiB，口径不同。数据库 13594624 字节。含预热累计平均 8.151 ms、最大 391.917 ms。内存增长仍需长测，不能据此排除泄漏。
- [独立合成负载](evidence/v06/load.json) Python 3.12.16、SQLite 3.55.0，5 万历史，200 页每页 20 条，P95 9.81 ms，4 线程处理 1000 条耗时 0.157 秒，重复 0。不能外推到手机电耗或生产吞吐。

## 故障恢复、发现的问题和修复

计时结束后主动断开 WS，54.072 秒后第 2 会话恢复，未拼接计时。独立 test_monitor_faults.py 五项注入 REST 超时与限流、数据库写失败及回滚、缺失或未来数据、过期与容量、发送超时。另以队列租约、失败重试、持久化重开验证恢复。修复暂停时风险误恢复、断档后错误穿越及失效提示问题。磁盘持续不可写期间无法保证记录新事件。

## APK、安全及风险检查、是否产生额外费用

[构建](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50765191696) 3504840f85c030de31ec75ad13d8e5114a2b4793，后续移动端仅测试变更。[产物](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50765191696/artifacts/17423197655) 至 2026-12-28 18:11 JST。已核 ZIP 和提交。BTC-AI-Pro-0.6.0-arm64.apk 共 31509199 字节，SHA256 06911667cdc2d808af10076877e423633ab3da09af38ea4d118507044dde6531。临时签名不用于升级，见 [安装说明](../APK_BUILD.md)。

pip-audit --disable-pip --no-deps -r backend/requirements-dev.txt [锁定清单扫描](evidence/v06/audit.log) 与 npm audit 未发现已知漏洞。私有接口单设备凭据、大小及限流防护。detect-secrets scan 新增命中经人工核对为代码与日志摘要、提交编号及临时签名生成逻辑，未发现凭据。无交易账户、实盘指令、付费模型或第七阶段功能。未开通收费服务，本次已知新增费用 0，未核对外部账单。

## 尚未完成的功能与下一步建议

[Android 后台](../ANDROID_BACKGROUND.md)、权限撤销、通知跳转、厂商省电、真机性能待验证。远程推送未配置，停服时不监控。单实例单设备，采样可能漏掉短时触及，持仓量单位仍待确认。请独立复核数据缺口与阻断、故障重启、队列幂等、权限隔离和 APK。未自行合并或作最终验收结论。

## Git 提交记录及修改文件

以远端分支为准，以下列出代码与测试节点，最后一次文档及证据提交见 PR。

```text
23c4f9d docs: record phase 6 baseline, implementation sequence and evidence gates
747267c feat: migrate monitoring journals, preferences and transactional event handoff without replaying old tickets
78622df feat: link immutable decisions and manual archives to strategy transactions with a leased priority inbox
056a705 feat: detect market and service incidents and persist six edge-triggered reminder types
2732cf7 feat: run event-driven strategy and alert monitoring with persistent pause, backoff and bounded work
dc23f55 feat: expose protected monitoring API, bounded filtering and message operations for the paired owner
136236b test: run 120 continuous minutes of public eight-frame monitoring, minute-3 workload and separate WS drill
e2a3237 feat(android): add SDK 58 local channels, permission checks and validated message routing
2d7ba7a feat(android): add foreground monitor, reminders, message inbox, filters and private backend selection
3504840 ci: preserve regression gates and build a standalone ARM64 preview with an ephemeral test signature
189f3a0 test: inject storage, network and delivery faults and measure inbox load and screen rendering
edff6b6 fix: keep paused incidents open, expire invalid prompts and distinguish levels from crossings across gaps
13836e2 test: independently verify continuous timing, immutable runtime hashes and live recovery evidence
M	.github/workflows/phase1.yml
A	.github/workflows/phase6-apk.yml
A	.github/workflows/phase6-soak.yml
M	CHANGELOG.md
M	README.md
M	ROADMAP.md
M	apps/mobile/app.json
M	apps/mobile/app/_layout.tsx
M	apps/mobile/app/backtest.tsx
M	apps/mobile/package-lock.json
M	apps/mobile/package.json
A	apps/mobile/src/Monitor.tsx
M	apps/mobile/src/StrategyPanel.tsx
M	apps/mobile/src/feed.tsx
A	apps/mobile/src/local.ts
M	apps/mobile/src/market.ts
A	apps/mobile/src/notices.ts
A	apps/mobile/src/origin.ts
M	apps/mobile/src/plans.tsx
M	apps/mobile/src/view.tsx
A	apps/mobile/tests/local.test.mjs
A	apps/mobile/tests/monitor-ui.test.mjs
A	apps/mobile/tests/notices.test.mjs
M	backend/app/collector.py
M	backend/app/main.py
A	backend/app/monitor/__init__.py
A	backend/app/monitor/alerts.py
A	backend/app/monitor/api.py
A	backend/app/monitor/delivery.py
A	backend/app/monitor/journal.py
A	backend/app/monitor/service.py
A	backend/app/monitor/store.py
M	backend/app/strategy/lifecycle.py
M	backend/app/strategy/service.py
A	backend/migrations/versions/0008_monitor.py
A	backend/tests/check_monitor_load.py
A	backend/tests/check_phase6.py
A	backend/tests/test_alerts.py
A	backend/tests/test_delivery.py
A	backend/tests/test_monitor_api.py
A	backend/tests/test_monitor_evidence.py
A	backend/tests/test_monitor_faults.py
A	backend/tests/test_monitor_journal.py
A	backend/tests/test_monitor_service.py
A	backend/tests/test_monitor_store.py
A	backend/tests/verify_phase6.py
A	docs/ALERTS.md
A	docs/ANDROID_BACKGROUND.md
M	docs/API.md
M	docs/APK_BUILD.md
M	docs/ARCHITECTURE.md
M	docs/BINGX_API.md
M	docs/DATABASE.md
A	docs/DEPLOYMENT.md
A	docs/MONITORING.md
A	docs/NOTIFICATIONS.md
A	docs/STRATEGY_LIFECYCLE.md
A	docs/acceptance/PHASE_06.md
A	docs/acceptance/evidence/v06/android.log
A	docs/acceptance/evidence/v06/audit.log
A	docs/acceptance/evidence/v06/backend.log
A	docs/acceptance/evidence/v06/diagnostic.jsonl
A	docs/acceptance/evidence/v06/load.json
A	docs/acceptance/evidence/v06/soak.jsonl
A	docs/acceptance/evidence/v06/verified.json
```

## PR #9 独立验收修复（修复后证据待核对）

- [独立验收意见](https://github.com/HareRai/BTC-AI-PRO/pull/9#pullrequestreview-6439691041) 针对 `cb0e49c`。上文旧长测与 APK 仅为修复前证据。
- 风险评估沿用原门槛，事务中先读取健康状态及报价，再取 UTC 时间用于行情过滤、风险、去重与投递。单元复现验证采样中到达的正常报价、真未来数据、真实旧价与恢复。
- 安卓用已配置的 IANA 时区在轮询、本地调度与系统展示前重查静默时段。使用确定性时钟和模拟原生边界测试，不作为真机收到通知的证据。
- 新长测记录风险等级/原因、暂停原因、行情采样与新报价诊断；未观察到的情形仅可引用确定性测试，不推断真实触发结果。新 APK 构建不等于安装验证。

### PR #9 最终验收补测

[补测报告、确定性用例、日志与原始遥测](evidence/v06/final-retest/README.md) 固定在修复版 `b75106d077285c21c8779c9d34a51f79baf1f65f`。专项后端 16 项与安卓 24 项通过；复用既有连续 7201.033 秒公开行情证据，不重跑，不改运行时代码。两项缺陷满足专项关闭条件，待最终独立验收；真机安装及后台通知未验证。
