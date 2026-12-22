# BTC AI Pro v0.7.0 开发验收报告

**开发候选，不是独立验收通过。** 基线为第六阶段 PR #9 合并提交 `604fede2bbe6035ffbc402e0e4e8a2d176939013`。开发分支 `feat/phase7-ai-analysis`。第六阶段补测、长测及验收见[阶段六](PHASE_06.md)；物理安装、原生后台通知、远程推送及生产部署没有因本阶段被标记为完成。

本阶段增加本地报告、私有不可变快照、可选解释、Android 分析和设置、后台任务、SQLite 0009、预算及回归。外部模型关闭，真实 API 调用和已知新增费用均为 0；使用模拟 HTTP 与明确标记的 Mock，不能当作 OpenAI 真服务已核验。正负策略夹具与真正公开行情的证据分开。未对交易所账户或资金做任何操作。

## 复核清单

- 执行 `ruff check app tests migrations`、`ruff format --check app tests migrations`、`mypy app`、`pytest -q --cov=app --cov-fail-under=90`，核对原 CI 及新增 AI 覆盖门槛。
- 运行 `npm run check`、`npm test`、`npm run export:android -- --max-workers 2`；构建仅为 Android ARM64 预览，真机未验。
- 真实 120 分钟以同运行源码的 Actions 附件为准：`soak.jsonl`、`verified.json`、`SHA256SUMS` 和任务日志；仅 Mock 模型。核对实际持续时长、公开行情、隔离回测、故障、恢复、监控、CPU/内存及用量，不用旧阶段证据替代。
- 以下列出的核验仅为开发交付证据。独立复验由用户另行安排，不自动合并、不启动第八阶段。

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
  不重复已完成的两小时采样，也不将两次日志拼成同一次成功运行。独立复验需分别检查这两套证据。

首次独立补验 [50930750893](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50930750893)
的临时历史归档有一处 5m 聚合冲突（1/1000），在演练开始前被严格校验拒绝。
独立演练不使用该历史归档，不提交回测任务，因此不下载它；保证迁移后的空库无回测任务，
继续使用真实公开行情确认八周期就绪，并在结束时核对数据库完整性。
包含历史任务的完整长测仍使用原有严格归档检查；该预检失败不算演练通过。

## PR #10 开发交付（2026-12-22 JST）

[PR #10](https://github.com/HareRai/BTC-AI-PRO/pull/10) 的测试候选为
`e72111637e59064c1aa74ee37010f8c10b501000`。本报告及原始证据之后的提交仅含文档和证据，
最终 HEAD 见 PR。GitHub 执行在 Ubuntu runner，Python 3.12.16、Node 24；依赖以候选版
`backend/requirements*.txt` 与 `apps/mobile/package-lock.json` 为准。SQLite 迁移到 0009。

- 已交付：不可变分析快照；简体中文本地报告；八周期、六类策略及拒绝原因、风险与可选回测解释；
  Provider 接口、模拟 Responses 契约、严格引用及自动降级；并发去重、额度预留和缓存；
  私有报告 API、历史及取消；Android 分析和设置。模型只选择已核准的证据项，不能给出原始自由文本、
  价格或交易动作。缺数据保留缺失标记，零交易不推断胜率。
- [核心回归](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50939223075) 和
  [AI 专项](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50939223031) 通过。
  PR 合并测试树 `1de2875773fb85ea7d281f0b8fd4d3e031d20072` 与候选树一致。
  后端 443 通过（另有 12 个通过子测试），Android 42 通过，失败、跳过均 0。
  后端 95.52%，AI 总计 96.54%，预算 100%，事实报告 96.59%，Provider 98.04%；
  API 文件单独为 94.55%。覆盖报告为[原始专项附件](evidence/v07/ci/ai-coverage.zip)。
  CI 涵盖迁移、权限、降级、依赖扫描及 Expo 导出。费用和策略状态均由服务端保护。
- 连续段 7201.030 秒：意外断线 0，监控 3573 次成功、0 失败，通知重复 0；
  策略评估 120 次、有效策略单 0，未修改任何策略规则。121 次状态采样中 5 次限流、1 次缺口；
  累计限流及 REST 错误计数各 21，不能把两项直接相加为 42 个独立故障。
  回测任务 48 完成，其余 24 取消及 24 预热不足失败均为有意测试。
- 连续段报告：60 次本地模式加 60 次 Mock 模式探测，Mock 模式 55 次返回 Mock 报告、5 次因
  快照过期回退本地，实际模拟 Provider 用量 56 次，缓存复用 60/60，重复任务 0。
  本地接口 P50/P95/最大 124.867/257.640/611.985 ms；成功 Mock 为 321.929/372.075/383.612 ms。
  本地/Mock 时段累计 CPU 81.392/84.611 秒，监控接口 P95 6.423/6.212 ms；
  峰值 RSS 233104 KiB，SQLite 文件由 344064 增至 40726528 字节。实际行情负载与回测任务交错，
  这些是观测对比，不是严格的性能归因试验。
- [独立演练](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50939212365)（与连续段同后端运行文件，
  独立测试 SHA 为上述候选）：主动断线恢复 30.064 秒，核验 8 个周期；服务重启和持久化恢复 34.076 秒。
  Mock 超时、无效输出、服务错误及预算耗尽均回落到本地；独立段用量统计 2 次模拟、0 次真实，
  回测任务 0，SQLite 完整性及外键检查通过。连续段另有三请求并发去重探测；预算与并发亦有专项测试。
  [原始 ZIP](evidence/v07/drills/original.zip) SHA256
  `b52e11b9db2eb87aa07b5ebd761ce64db34f6736cce581ecde115a30684ac6ac`，
  符合 [GitHub 工件](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50939212365/artifacts/17497141850)。
  运行 `cd backend; PYTHONPATH=. python tests/check_phase7.py --verify-drills <drills.jsonl> e72111637e59064c1aa74ee37010f8c10b501000`
  可复现 [结构化结果](evidence/v07/drills/verified.json)。保留原长测整项失败结论，两个工件不拼接。
- [ARM64 预览 APK](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50900771166/artifacts/17480314409)
  对应 `a3a37b10e3fc9c2f9617c5e0f5b50ec092d9c178`，[构建日志](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50900771166)。
  APK 内文件 SHA256 `e2fc16cd0bb03c9969d756f90133aeb2878d300f1de1d924978fe1c4168232a1`，31542311 字节。
  对比候选仅变更测试、测试工作流与证据。预览独立包名 `com.btcaipro.app.preview7`、临时签名，
  可与常规应用并存，不是升级或正式发行包；工件有效期至 2026-12-29 06:28 JST。
- 未验证：安卓真机安装、原生后台通知、远程推送、正式签名及升级、生产部署、真实 OpenAI 联网。
  手机要查看完整报告仍需配对可达的项目 HTTPS 后端，预览直连 BingX 不等于已部署后端。
  第六阶段残留真机事项保留。长测无真实有效策略单；策略解释中的正例为隔离测试夹具。
- 实际新增付费服务及 OpenAI 费用均为 0，真实 API 调用 0；使用 GitHub 工作流免费公开仓库资源，
  未购买构建额度。未来真实调用须另获授权、确认模型价格并配置预算。
  不合并 main、不发布正式 APK、不启动第八阶段，等待独立复验。

## PR #10 独立审计修复（待固定提交重验）

[独立复验不通过](https://github.com/HareRai/BTC-AI-PRO/pull/10#pullrequestreview-6453881320)，
原审计提交为 `1b9599e203255933bafc2c15cca1064ae1321f20`，未合并。范围为：

1. 全区间历史胜率误标为样本内，拆分来源及旧报告显示兼容；原回测数据不改写。
2. 六类策略分别显示已评估结果、拒因和上游暂停；不改现有策略决策、参数、阈值或门槛。
3. 安卓前后台、进程及页面变化后的任务恢复，使用只读查找；报告详情失败不改变任务终态；
   重新读取不创建新任务，不重复计费。0010 只增恢复映射；修正部署文档的迁移头。
4. 行情与回测撮合本身不变，报告事实、任务生命周期、持久化和日志验证脚本发生变化。
   **要在修复版重新执行完整 120 分钟公开 BingX 行情与 Mock AI 集成试验，并重建同版 ARM64 预览 APK**。
   旧原始连续段及独立演练原封保留，不可作为修复后的端到端通过凭证。

最终测试提交、回归数量、覆盖率、长测原件、APK 证据及未验证事项在实测后补记。

### 修复版长测数据预检

[首次重跑](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50988210245) 的两次尝试均在进入
计时前发现 1/1000 个 5m OHLC 聚合冲突。原始失败日志分别保留在
[尝试一](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50988210245/artifacts/17518210412)
和[尝试二](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50988210245/artifacts/17519000243)。
两次默认截点都为 12 月 22 日 00:00 UTC，不能算两个独立历史窗口。
测试工作流随后固定一个不与前述 5m 原生覆盖重叠的已收盘截点（12 月 17 日 00:00 UTC）。
不修改任何行情数据，不更改严格聚合规则，不根据策略收益选择归档。预检成功后保留原始归档
与 SHA256，并把同一归档交给实际回测；预检失败不启动计时。仅改测试工作流及文档，不改变
`3b01d794f1dae82ce99d55067870de1ece640485` 的后端业务、Android、迁移或锁文件。
