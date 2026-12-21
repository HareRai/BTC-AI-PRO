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
