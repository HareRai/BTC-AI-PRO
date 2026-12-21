# v0.6.0 · PR #9 最终验收补测

**开发补测结论：两项原始缺陷的专项关闭条件均满足，待最终独立验收。** 对照[首次审查](https://github.com/HareRai/BTC-AI-PRO/pull/9#pullrequestreview-6439691041)，实际测试 `b75106d077285c21c8779c9d34a51f79baf1f65f`。本次提交只保存文档、测试脚本及证据，运行时代码、策略/风控规则、依赖和工作流均不变；没有重跑公开行情长测，没有合并，也没有启动第七阶段。

## 环境、命令与原始记录

2026-12-22 JST，Linux x86_64，Python 3.12.16 / pytest 9.2.0，Node.js 24.24.0。用仓库锁定依赖、独立 SQLite 临时库、确定性时钟和模拟 Android 原生接口，不连接交易账户。补测最终执行：**后端 16 通过，安卓 24 通过，0 失败、0 跳过**。后端初次试跑有一项测试夹具错误（标为 live 的模拟资金费率没有数据）；补齐夹具后重新完整执行，未改产品代码。日志中的环境目录已作占位替换；用例输出未改动。

```bash
D=docs/acceptance/evidence/v06/final-retest
(cd backend && PYTHONPATH=.:tests PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  python -m pytest -sv "../$D/test_final_monitor.py" \
  tests/test_monitor_service.py tests/test_monitor_api.py tests/test_delivery.py)
cp "$D/final-notifications.test.mjs" apps/mobile/tests/pr9-final-temp.test.mjs
(cd apps/mobile && node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --test \
  tests/pr9-final-temp.test.mjs tests/local.test.mjs tests/notices.test.mjs)
rm apps/mobile/tests/pr9-final-temp.test.mjs
```

原始执行记录：[后端测试](backend-test.log)、[安卓测试](android-test.log)；历史同版本[完整 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50849684449)和[预览 APK 构建](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50849676653)仍单独保留。

## 风险误报 · 实际监控与策略准入

调用真实 `Monitor.observe_feed()`、策略调度 `tick()`、SQLite 风险及站内投递。以 UTC epoch 毫秒 `T=1797724804000` 为采样开始，健康采样为 T+2，评估时钟为 T+3；正常合成价 50000。下表预期和实测一致。

| 场景 | 输入与预期 | 实测 |
|---|---|---|
| 首查原始时序 | 正常报价 T+1，读取时比 T 新，评估时不在未来 | 0 条严重过期风险；策略准入正常；诊断计到 1 个采样中新报价、0 个误报 |
| 真未来 | T+60000，源标识正常，时间超前 | 按旧门槛生成 4 级不可用风险，策略不放行 |
| 旧价 | T−60000，状态 stale | 4 级不可用，策略不放行 |
| 缺失 | 无时间戳、无价，状态 unavailable | 4 级不可用，策略不放行 |
| 断线 | 正常旧报价仍在，但连接 reconnecting | 4 级连接中断，策略不放行 |
| 重复与恢复 | 每个异常重复观察，再恢复为 live 和正常报价 | 每个异常仅 1 条风险投递，恢复时间写入且仅 1 条恢复投递；旧价/新异常再触发由原回归用例覆盖 |

以原审核版本比对策略、行情和配置实现；没有放宽行情新鲜度（该夹具为 10000 ms）、未来时间判定或风险等级。仅监控采样基准移至读取后。

## 静默通知 · 实际调度和展示路径

运行 `freshNotices`、真实 `local()`，并调用应用注册的系统展示处理器；模拟 Android 权限、渠道、存储及原生通知接口。

| 场景 | 预期与实测（相同） |
|---|---|
| 21:59:55 产生，22:00:05 轮询 | 筛掉，0 调度，站内记录仍为 1 |
| 静默前轮询，权限检查完成已是 22:00:00.001 | 真实投递入口经过权限和渠道检查，0 调度 |
| 静默前轮询，渠道准备完成已是 22:00:00.001 | 0 调度 |
| 静默前已有调度，展示回调在 22:00:00.001 | 横幅、通知列表和声音均不展示 |
| 跨午夜和时区 | UTC 起点含、终点不含；Asia/Tokyo 使用指定时区；纽约夏令时回拨时的两次 01:30 均静默 |
| 严重例外与开关 | 严重例外可展示；总开关关闭或对应类别关闭时，即使严重也不展示 |
| 重复轮询、并发与静默结束 | 同一消息没有补弹；仍新鲜的静默记录继续保留在站内；并发允许消息只调度 1 次 |

## 长测附件与原始证据

原始 [Actions](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50849676713) / [遥测附件 17468953740](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50849676713/artifacts/17468953740) 下载后以原样保存为 [telemetry.zip](telemetry.zip)，ZIP 完整性测试通过，SHA256 与 GitHub 元数据一致。包含 154 条 JSONL 原始日志和 [verified.json](verified.json)，详细见 [SHA256SUMS](SHA256SUMS)。

```bash
D=docs/acceptance/evidence/v06/final-retest
OUT=$(mktemp -d)
unzip -t "$D/telemetry.zip"
unzip -q "$D/telemetry.zip" -d "$OUT"
sha256sum "$D/telemetry.zip" "$OUT/soak.jsonl" "$OUT/verified.json"
(cd backend && python tests/verify_phase6.py "$OUT/soak.jsonl" b75106d077285c21c8779c9d34a51f79baf1f65f) > "$OUT/recomputed.json"
cmp "$OUT/recomputed.json" "$OUT/verified.json"
```

- ZIP SHA256：`b98faf44f7ea2f030738ee935611dd6540f676ea284d03c215565d96f408ab99`；原始 JSONL：`9745047803e0aae0f3a7ab4c53737af617522266c369c4db758346e5a2f517be`。验证器重算结果与附件摘要逐字节一致，并核对启动记录的 SHA 和 66 个版本文件摘要。
- UTC 2026-12-21 16:49:51.997 至 18:49:52.989（JST 次日 01:49:51.997 至 03:49:52.989，分钟采样时间）。单调时钟 **7201.033 秒**，121 个采样，同一会话，50,253 条公开成交、0 意外断线。计时后单独主动断开，40.087 秒恢复至第二会话。
- 24 批合成测试任务编排，各 2 项完成、1 项主动取消、1 项故意请求超出预热覆盖的历史。原始日志每批都有预期状态，且同 SHA 的 `check_phase6.py` 每批继续前断言失败原因含「预热」。因此 **48 完成、24 取消、24 预期失败**不是监控任务失败。监控自身 3565 成功、0 失败、0 未处理异常。
- REST 请求 952 次，25 次限流、25 次 REST 错误计数；47 次无效行情计数。长测最大及结束争议区间均为 0，但监控任务仍有 145 次 gap、106 次 limited，不能说全程无缺口或限流。120 次独立策略评估均暂停：gap 68、limited 5、周线极端波动 42、1 分钟极端波动 4、分析有效性异常 1。正式策略单 0，不为出单调整规则。
- 294 条新增站内投递、重复 0、重试 0。行情采样 7154 次，实际新报价竞争样本 0，不能用其中的误报计数 0 代替专项证据。两项 4 级行情过期/断线事件在计时窗口内均未新增；主动断开不计入窗口。CPU 约 186.62 秒，首尾 RSS 采样约 150968 至 170080 KiB；不据此推断长期内存行为。

**未验证及成本**：安卓真机安装、前后台通知、权限/电池限制、远程推送、生产部署和超过两小时的长期趋势，留待后续整体验收。本次补测未购买或开通服务，已知新增费用 0，未核对外部账单。开发补测通过不等于最终独立验收通过。
