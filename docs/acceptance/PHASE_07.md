# BTC AI Pro v0.7.0 验收工作记录

**开发候选，不是独立验收通过。** 基线为第六阶段 PR #9 合并提交 `604fede2bbe6035ffbc402e0e4e8a2d176939013`。开发分支 `feat/phase7-ai-analysis`。第六阶段补测、长测及验收见[阶段六](PHASE_06.md)；物理安装、原生后台通知、远程推送及生产部署没有因本阶段被标记为完成。

本阶段增加本地报告、私有不可变快照、可选解释、Android 分析和设置、后台任务、SQLite 0009、预算及回归。外部模型关闭，真实 API 调用和已知新增费用均为 0；使用模拟 HTTP 与明确标记的 Mock，不能当作 OpenAI 真服务已核验。正负策略夹具与真正公开行情的证据分开。未对交易所账户或资金做任何操作。

## 复核清单

- 执行 `ruff check app tests migrations`、`ruff format --check app tests migrations`、`mypy app`、`pytest -q --cov=app --cov-fail-under=90`，核对原 CI 及新增 AI 覆盖门槛。
- 运行 `npm run check`、`npm test`、`npm run export:android -- --max-workers 2`；构建仅为 Android ARM64 预览，真机未验。
- 真实 120 分钟以同运行源码的 Actions 附件为准：`soak.jsonl`、`verified.json`、`SHA256SUMS` 和任务日志；仅 Mock 模型。核对实际持续时长、公开行情、隔离回测、故障、恢复、监控、CPU/内存及用量，不用旧阶段证据替代。
- 在 Actions 结果存档至此之前，**不判定长测、CI 或 APK 通过**。独立复验由用户另行安排，不自动合并、不启动第八阶段。

### 初次 Android 构建安全门槛

首轮 Android CI 与预览构建在 npm 审计识别到 [plist 高危通告](https://github.com/advisories/GHSA-rwwr-mcmf-whxp)。保留原门槛，不使用 force 修复关闭审核，仅升级该传递依赖至官方修复版本 5.0.1，重新执行 Android 构建。后端与长测运行源码不变。

## 持续段核验与后置演练恢复

[原长测 Actions](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50900210971)
提交 `5a73441d840ce201f08567a1c929e35daa8b8576` 原公开行情连续段执行
7201.030 秒，完成数据库完整性检查。整个作业在计时段之后因演练日志函数参数重名
报错，因此没有将原作业记作整体通过或补写原日志。

- [原始 ZIP](evidence/v07/continuous/original.zip)，SHA256
  `2f51fd6f291d48f0e49ff1678f6fdacd746cb479ed23c1efbdeaedbda32a5fc6`，符合
  [原工件](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50900210971/artifacts/17490727577)
  的公布摘要，ZIP 完整性通过。成员 `soak.jsonl` SHA256
  `bf779c222dbbe97f89a1cddb357cc8be03bafdceaf7d1a02d47a096f58c57d2e`。
- [连续段结构化复核](evidence/v07/continuous/verified-continuous.json) 校验原 SHA 和原脚本摘要、
  全部运行文件摘要、121 个样本、八周期及心跳连续进展、历史任务预期故障、无重复通知及真正 API 调用为 0。
  从 backend 用 `PYTHONPATH=. python tests/check_phase7.py --verify-continuous <soak.jsonl>` 重算。
  它只验证已完成的连续段，不能验收后置演练。
- 本恢复变更只更改测试脚本、工作流与验收证据，后端运行时和策略参数未变。用单独云工作流补验
  WebSocket 断开/恢复、进程重启、Mock 超时、无效输出、服务错误和预算耗尽，保留不同提交的证据。
  不重复已完成的两小时采样，也不将两次日志拼成同一次成功运行。补验未核实前继续保持草稿。

首次独立补验 [50930750893](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50930750893)
的临时历史归档有一处 5m 聚合冲突（1/1000），在演练开始前被严格校验拒绝。
独立演练不使用该历史归档，不提交回测任务，因此不下载它；保证迁移后的空库无回测任务，
继续使用真实公开行情确认八周期就绪，并在结束时核对数据库完整性。
包含历史任务的完整长测仍使用原有严格归档检查；该预检失败不算演练通过。
