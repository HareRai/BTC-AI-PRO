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

## PR #10 独立审计修复（待独立复验）

[独立复验不通过](https://github.com/HareRai/BTC-AI-PRO/pull/10#pullrequestreview-6453881320)，
原审计提交为 `1b9599e203255933bafc2c15cca1064ae1321f20`，未合并。范围为：

1. 全区间历史胜率误标为样本内，拆分来源及旧报告显示兼容；原回测数据不改写。
2. 六类策略分别显示已评估结果、拒因和上游暂停；不改现有策略决策、参数、阈值或门槛。
3. 安卓前后台、进程及页面变化后的任务恢复，使用只读查找；报告详情失败不改变任务终态；
   重新读取不创建新任务，不重复计费。0010 只增恢复映射；修正部署文档的迁移头。
4. 行情与回测撮合本身不变，报告事实、任务生命周期、持久化和日志验证脚本发生变化。
   **要在修复版重新执行完整 120 分钟公开 BingX 行情与 Mock AI 集成试验，并重建同版 ARM64 预览 APK**。
   旧原始连续段及独立演练原封保留，不可作为修复后的端到端通过凭证。

修复前失败证据与修复后实测如下。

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

### 修复版开发验证（2026-12-22 JST）

- 业务修复提交 `3b01d794f1dae82ce99d55067870de1ece640485`；长测及回归候选
  `bd8f509756db4b7296fdeb8f5fd6f9263dc8248e`。二者仅差长测工作流与本报告，业务、移动端和锁文件一致。
  本次归档提交仅增加文档与证据，PR 最终 HEAD 见 [PR #10](https://github.com/HareRai/BTC-AI-PRO/pull/10)。
- [修复前失败和复现说明](evidence/v07/repair/baseline.md)、[修复后原始本地结果](evidence/v07/repair/local-after.txt)。
  与原审计基线相比新增 22 项后端、6 项安卓测试。实际后端 465 项及 12 个子测试通过，安卓 48 项通过，
  0 失败、0 跳过。后端覆盖 95.62%，AI 97.17%，报告 98.00%，回测证据与预算 100%，Provider 98.04%，
  API 文件 94.58%。覆盖快照区间、六类策略、恢复/终态、私有查询、幂等、预算并发与 SQLite 0010 迁移。
  模拟安卓断网/恢复及 App 生命周期不等于真机测试。
- 本地与 GitHub Ubuntu runner（Python 3.12.16 / Node 24）使用仓库锁定依赖。后端运行
  `ruff check app tests migrations`、`ruff format --check app tests migrations`、`mypy app`、
  `alembic upgrade head`、`pytest -q --cov=app --cov-fail-under=90`。
  安卓运行 `npm ci`、`npm run check`、`npm test`、`npm run export:android -- --max-workers 2`。
  [核心回归](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50994741460)与
  [AI 专项](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50994741461)通过。核心首次
  [后端作业](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50994741460/job/157433409435)
  中 `test_analysis.py::test_api` 报 `KeyError: input_hash`；原提交不变，失败作业重跑通过，
  未确认首次失败原因，保留日志。锁定依赖审计及敏感文件检查通过。
- 关键业务位置：`backend/app/ai/backtest_evidence.py` 和 `report.py` 绑定实际分段统计及原策略证据；
  `backend/app/strategy/` 保留六类策略各自的评估及拒因；`backend/app/ai/api.py` 和 0010
  迁移按认证主体及请求标识恢复任务；`apps/mobile/src/AiPanel.tsx` 分离任务终态与报告加载。

### 修复版完整真实行情长测（仅用公开数据）

[长测和六项演练 Actions](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50994736226) 同次运行全部通过。
两次早期预检失败原封保存为 [尝试一](evidence/v07/repair/preflight-failed-1.zip) 与
[尝试二](evidence/v07/repair/preflight-failed-2.zip)，未进入计时。严格校验合格的
[冻结历史归档](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50994736226/artifacts/17520536441)
ZIP SHA256 `9513bd6e61abbb0a37add148b66ccbf142543ec407826a35d86fb990379d868e`；
内归档 SHA256 `b2650a2c341210b27ae578e200640dde4a51e485566baaa10a2b08c960e38f92`；
合格记录与长测内历史清单逐字节一致，七个聚合周期 OHLC 冲突均为 0，实际成交量差异有留痕。
预检原始[日志](evidence/v07/repair/preflight-qualified.txt)和[明细](evidence/v07/repair/preflight-qualified.json)随存。

- [长测原始 ZIP](evidence/v07/repair/soak-original.zip)（含原始 runner 日志及结构化遥测）SHA256
  `d3112fcdeb554e6e35a46042ec53d26735c8546ec8f4eab208ed7f5192b2ca77`，与
  [Actions 工件](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50994736226/artifacts/17528841964)公布摘要一致。
  核验 ZIP、清单及锁定提交源码。检出长测提交后执行
  `cd backend; PYTHONPATH=. python tests/check_phase7.py --verify <soak.jsonl> bd8f509756db4b7296fdeb8f5fd6f9263dc8248e`，
  输出与原 [结构化结果](evidence/v07/repair/soak-verified.json) 逐字节一致。本报告为开发证据，不是独立验收。
- 连续 **7201.105 秒**、121 次状态采样均为 live，八周期均有真实公开行情更新，WebSocket 会话未发生意外更换。
  监控 3581 次成功、0 失败，重复通知 0，采样缺口和未决争议为 0；记录 15 次 REST 限流、15 次 REST 错误
  （不叠加为 30 次独立故障）与 62 次无效行情事件计数。120 次策略评估无有效策略单，未放宽策略或风险门槛。
- 96 个隔离回测任务：48 完成、24 主动取消、24 预热不足的预期失败。24 次回测报告区间一致性探测通过。
  60 次本地及 60 次 Mock 报告探测成功；60 次请求恢复、60 次事实一致性、60/60 缓存重用，
  重复任务 0。总模拟用量 62、真实 API 0。
- 六项计时后受控演练：主动断线恢复 40.067 秒并修复八周期；新后端子进程启动及原任务映射恢复
  35.668 秒（不等于 Android 真机重启）；Mock 超时、非法输出、服务异常、预算耗尽均按预期降级。
  SQLite 完整性和外键核验通过。P50/P95/最大：本地报告接口 80.876/168.743/396.782 ms；
  Mock 端到端 333.837/342.661/373.397 ms。峰值 RSS 243708 KiB；SQLite 由 2359296 增至 47718400 字节，
  结束 WAL 4317792 字节。本地/Mock 计时窗口 CPU 64.143/65.531 秒，监控接口 P95 5.829/5.827 ms；
  行情采样及隔离任务不同，不作严格性能归因。

### 修复版预览 APK、费用和交付边界

[ARM64 预览 APK](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50988210246/artifacts/17517783485)，
[构建日志](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50988210246)。实际构建提交
`3b01d794f1dae82ce99d55067870de1ece640485`，与长测提交的 APK 输入一致。下载并解包确认
`commit.txt`、ZIP SHA256 `78f4c2df0159f3d32f40280b0de186fc2f9939a2e180f3a5435fcc98fcb14950`，
APK SHA256 `51e1bfbbcfe11d297540bff5e33b3552ec6a2fdbdc703972c52c67d369501510`，31576979 字节。
工件到期 2026-12-29 15:27 JST。包名 `com.btcaipro.app.preview7`，临时签名，不保证覆盖此前的预览包。

新增费用 ¥0，未购买构建额度，未接实盘或真实 OpenAI。安卓真机安装及升级、正式签名、原生后台通知、
远程推送、生产部署和真实模型联网未验证；完整报告仍需可达的项目 HTTPS 后端。
修复和开发验证完成，PR 保持正式待审，不自我批准、不合并、不启动第八阶段。

## 第二次专项修复：保留回测分段胜率

基线 `6593d4bbf4f48d5471c280000cfd168b0ae3e089`；[独立复验](https://github.com/HareRai/BTC-AI-PRO/pull/10#pullrequestreview-6457075292)确认，原胜率标签已修正，但实际生产回测汇总丢弃了各段已计算的 `win_rate`。有限的标签探测没能发现该丢失。[原始失败输出](evidence/v07/stat-provenance/before.txt)为确定性的人工账本输入，不是公开行情或真实交易；原始模拟统计经真实 `performance → summarize → enqueue/store → backtest API → AI snapshot → Local/Mock` 路径，训练 50%、验证 66.67%、留出 33.33% 被错误显示为不可用。

修复只传递既有统计，不改策略、分段算法、撮合或底层账本。分段保留 `wins` 与 `win_rate`；滚动窗口增加实际测试账本胜负统计及回撤，合并口径只对测试窗口已平仓交易按交易数加权，不用全区间或滚动训练数据替代。报告继续保留 0–1 的原比例，分段附百分比，十进制按四舍五入保留最多两位，零胜率显示 0%；没有交易或字段缺失时不推断。历史报告、原始数据库和快照不被改写，模板版本避免把旧模型缓存当成新结果。

本修复改变了上一版长测覆盖的生产回测结果和报告数值，因此重新执行 120 分钟真实公开 BingX 行情 + Mock AI 与六项故障演练；上一版 [50994736226](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50994736226) 原始证据不改。新长测用同一期间策略参数和风险门槛，回测报表按同次持久化的原统计逐段做实际数值核对；如果真实行情没有交易，非零/零胜率由分开的人工账本回归验证，不作为真实交易。最终结果和原始工件见下节。

安卓仅新增组件测试，现有预览 [APK](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50988210246/artifacts/17517783485) 原构建仍是 `3b01d79`，Android 运行输入及构建流程不变，需连到修复后的后端才看到新统计。不重建、不称为本提交新产物。真机安装、正式签名与升级、原生后台通知、远程推送、生产部署和真实模型联网仍未验证。无付费模型或实盘操作。

### 第二次专项实测结果（2026-12-22 JST，开发自测）

- 实际测试提交 `682b3cbe2b49352f45a9140302dff999f45c0f71`；最终归档提交只修改文档及证据。
  关键位置：`backend/app/backtest/validation.py` 发布胜场及胜率；`backend/app/ai/backtest_evidence.py`
  绑定对应统计和显示精度；`backend/app/ai/report.py` 更新模板缓存键；`backend/tests/check_phase7.py`
  从实际 SQLite 汇总、Local 和 Mock 分别提取并对照起止、成交数、胜率；负向测试包含双方同错和显示舍入。
- 确定性人工账本端到端验证：训练 1/2＝50%，独立验证 2/3＝66.67%，锁定参数留出 1/3＝33.33%；
  另一个夹具全区间 60%、训练 0%、留出 100%。本地与 Mock 一致，缺失与零交易均不虚构胜率。
  [修复前](evidence/v07/stat-provenance/before.txt)、[修复后专项](evidence/v07/stat-provenance/after.txt)；
  [含专项原始日志的长测 ZIP](evidence/v07/stat-provenance/attempt2-original.zip)。
- 本地在隔离的 Python 3.12 环境运行 `ruff check app tests migrations`、
  `ruff format --check app tests migrations`、`mypy app`、`alembic upgrade head`、
  `pytest -q --cov=app --cov-fail-under=90`：484 项及 12 个子测试通过、0 失败、0 跳过；
  整体 95.63%、AI 97.20%，报告 98.00%、分段及预算 100%。24 项相关专项复跑通过（含既有 5 项，
  新增端到端 9 项及校验器 10 项）。Android 锁定依赖、类型检查、52 项测试及 Expo 导出通过，0 失败/跳过。
  [核心 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51026149754)、
  [AI CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51026149635)通过；Python 依赖无已知漏洞，
  对已检查的原始遥测和日志扫描未见常见高置信凭据签名。
- [完整长测](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51026137049)尝试一在约 58 分钟出现一次
  非预期 WebSocket 重连，未达连续目标，已知 11 批数值对照正确；故障责任方无法从日志确定。
  保留[首轮失败 ZIP](evidence/v07/stat-provenance/attempt1-partial.zip)，摘要
  `27b4c47387e19c575bc9d5336a9b1d64c318485aa80bed7b11ef8f9aaadb7ba0`。
  同一提交从头重跑成功，不拼接；[第二轮原始工件](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51026137049/artifacts/17548619970)
  ZIP SHA256 `96b140dc09bc6e64b78190f2e9c1a267cbc4fb3e3f97bfa1640ba8f38b7d1d33`，
  JSONL SHA256 `a390c75a090d1c9b4d57332b07a5aa905359ee40936ca6605b3eafa406b69e47`。
  [第二轮冻结行情](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51026137049/artifacts/17538629898) ZIP SHA256
  `9ccb5d4ec5bf8e185bfc854d9b00025759ece59cd0312aa74f4b570f127649ce`，内层 gzip
  `9abea3e2d466a920c86985af6eb979fb8aaffb0046f6b0652eb299f0184c8423`。
  [预检清单](evidence/v07/stat-provenance/attempt2-qualified-history.json)与遥测内清单逐字节匹配。
  检出实际测试提交并执行 `cd backend; PYTHONPATH=. python tests/check_phase7.py --verify <soak.jsonl> 682b3cbe2b49352f45a9140302dff999f45c0f71`，
  校验 ZIP、成员和源码摘要，[本地重算摘要](evidence/v07/stat-provenance/attempt2-verified.json)与工件逐字节一致。
- 第二轮连续 **7201.472 秒**，121 个采样、0 意外 WebSocket 断线、监控 3574 成功、0 失败、0 重复通知；
  108 个 live、7 个 limited、6 个 gap 状态采样，峰值争议数 1； REST 限流 18、REST 错误 19，
  两项可能重叠，不以无事件描述。120 次策略评估、0 有效策略单；48 个回测完成，另 24 主动取消和
  24 预期预热不足。24 批三方数值一致，Local、Mock 各 96 次区间对照，**所有区间均零成交**；
  这只证明零交易没有生成胜率，非零胜率由单独的人工账本测试证明。普通 Mock 探测 52/60 成功，
  8 次过期按预期降级，60/60 请求恢复和缓存复用，0 重复任务；共 79 次模拟用量、0 次真实。
- 六项故障演练全部通过：主动断线恢复 31.096 秒、八周期补齐；Mock 超时、非法输出、服务错误及预算耗尽
  按预期降级；后端新进程 41.201 秒完成原请求恢复（不是 Android 真机重启）。SQLite 完整性及外键检查通过。
  峰值 RSS 234292 KiB，SQLite 356352→45490176 字节，结束 WAL 4358992 字节。
- Android 预览原 ZIP 已重新验明 SHA256 `78f4c2df0159f3d32f40280b0de186fc2f9939a2e180f3a5435fcc98fcb14950`，
  内 APK `51e1bfbbcfe11d297540bff5e33b3552ec6a2fdbdc703972c52c67d369501510`、31576979 字节。
  无新增费用，真实 OpenAI 调用 0。开发自测与长测完成，等待新的独立复验；不合并 PR、不启动第八阶段。

## 第三次专项修复（开发核验完成，待独立复验）

基线 `d142f82c468e2f59c79d0d16a2e1a57de1abd5b4`，[第三次独立复验](https://github.com/HareRai/BTC-AI-PRO/pull/10#pullrequestreview-6465829562)。原版回测已产出净收益和平均盈亏比，但投影及渲染遗漏；原校验器明文匹配收益率和最大回撤标签而不比数值，双方同时错也会通过。旧行情证据没有因此被证明数值错误，原件不改。

[指标完整性矩阵](PHASE_07_BACKTEST_MATRIX.md)记录规范分类、生产定义、存储/API/快照/报告和测试。新模板按区间展示已计算的净收益、平均盈亏比、盈利因子、平均 R、胜负场及三项成本；无交易的未定义统计显示不可用，保留有交易的 0%。SQLite 结构、历史快照、报告 API 外层及安卓运行代码不变。

变更涉及长测中的业务报告、快照及审核规则，旧连续段只证明其当时运行的市场采集和系统稳定，不能证明新逻辑通过。需以同运行版本执行完整 120 分钟及故障演练，另做标记清晰的非零账本补测。有限重试仍失败时如实披露；不拼接日志、不放宽预检、不为产生交易调整策略。

- 保留 [第三次复验原失败](evidence/v07/metric-completeness/before.txt)与 [同一旧 ZIP 的 v3 复验](evidence/v07/metric-completeness/legacy-v2-under-v3.txt)。v2 旧原件通过原版本检查，但因没有 v3 所需指标及证据，新校验按预期拒绝；不据此判定原始行情有错。
- 另保留 [本地与 Mock 实际账本结果](evidence/v07/metric-completeness/local-mock-source-values.txt)、[逐项变异及回归输出](evidence/v07/metric-completeness/mutation-and-economics.txt)。四种人工账本均走实际计算、汇总、SQLite、API 和两个报告模式。全区间三组示例分别为净收益 9.4 USDT／平均盈亏比 1.1932153392330382、−2.6 USDT／2.4722598105548035、0 USDT／1；零交易时净额 0、平均盈亏比不可用。未硬编码入业务代码。
- 首次候选自动化暴露 SQLite JSON 键顺序导致同一证据段展示顺序不同。修复固定全区间→训练→验证→留出→滚动的顺序，保留原逐区间断言，另验证两个 Provider 生成的完整段相同；[候选日志](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51136296381)不算本版本长测证据。

### 第三次修复正式候选与证据

- 运行版本 `f3a76b63c9c6c2dba0bcb9d24108f91988282df7`，分支 `feat/phase7-ai-analysis`。后续归档提交仅包含文档及证据。未改撮合、指标统计口径、策略或风控参数。
- 本地同源码 Python 3.12 执行 `ruff check app tests migrations`、`ruff format --check app tests migrations`、`mypy app` 和 `pytest -q --cov=app --cov-fail-under=90`：563 项和 12 子测试全过，无失败、跳过；后端 95.67%、AI 97.11%、指标投影 96.05%、报告 98.02%、预算 100%。103 项专项通过，含 63/63 定向错误变异被拒（100%），正确报告通过。[逐例原始执行输出](evidence/v07/metric-completeness/mutation-and-economics.txt)。
- 安卓 56 项通过，TypeScript、Expo 导出通过。[核心 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51136579471) 首次安卓安装 NDK 收到非 ZIP；保留失败 job 157921148607，未改源码或依赖，同提交重跑 157932795807 通过 ARM64 构建检查。[AI CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51136579457) 通过。
- 新版完整 [BingX 公共行情长测](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51136567779) 同时跑本地与模拟 AI 共 **7201.602606331 秒**、121 个分钟观测点；六项受控演练通过。实际 3575 次监控任务均成功、0 重复消息、0 策略单；披露 4 次限流状态采样、1 次缺口状态采样、11 个 REST 错误计数及 4 次快照过期降级。24 批隔离回测每批两个完成、一个主动取消、一个预期预热失败；有成交区间的批数为 0，不把这些运行当作非零交易统计证明。24 批每种报告分别核对 1344 项数值/状态及 96 个区间，60 次缓存一致性、60 次请求恢复检查；确定性合成账本覆盖有成交、正负零净额等非零样本情形。
- [原样遥测 ZIP](evidence/v07/metric-completeness/continuous-v3-original.zip) SHA256 `d8f5be947baa418ed5aa24f53c78a765c3fa6b4d57b219b86c07047032d9025c` 与 GitHub 一致。[历史冻结输入 ZIP](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51136567779/artifacts/17579553062) SHA256 `ad0c5f3a19ad184da172b9f78e289f4cee3411d541cf988b3a99da4bca4f15d2`。两 ZIP CRC 与成员 SHA256SUMS 均通过，历史资格清单逐字节一致。全新同提交检出核对 76 个运行源码摘要均相符；在后端目录执行 `PYTHONPATH=. python tests/check_phase7.py --verify /path/to/soak.jsonl f3a76b63c9c6c2dba0bcb9d24108f91988282df7`，本地 [重新验证结果](evidence/v07/metric-completeness/continuous-v3-reverified.json) 与工件内部结果逐字节相同。未把旧长测证据拼进新运行。
- 安卓生产源码、依赖与构建配置相对于原构建 `3b01d794f1dae82ce99d55067870de1ece640485` 无变更；只改测试。新指标沿用原 API 类型和通用详情展示，[原 ARM64 预览 APK](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50988210246/artifacts/17517783485) 仍适用，不是本提交重新打包。31,576,979 字节，SHA256 `51e1bfbbcfe11d297540bff5e33b3552ec6a2fdbdc703972c52c67d369501510`。临时签名，安卓真机安装、后台通知、正式签名、生产部署及真实 OpenAI 联网未验证。
- 新增费用 ¥0，真实 OpenAI 请求 0，无实盘。本轮是开发自验，不是第四次独立复验；保持 PR #10 待审，不合并，不启动第八阶段。

### 安卓 Expo 兼容性补丁

归档提交 `1666a620df492b6b09a801b674fa65641d01e916` 的最终 [安卓 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51165934614/job/158023076511) 因 Expo 在线版本矩阵要求更新三个补丁而失败。本轮仅调整安卓 `package.json` 与 `package-lock.json`：`expo` 58.1.4 → 58.1.5、`expo-linking` 58.0.17 → 58.0.18、`expo-router` 58.1.1 → 58.1.2。Expo SDK 仍为 58，React Native 仍为 0.88.2。锁文件中 Expo CLI、config、config-plugins、inline-modules、local-build-cache-provider、metro-config、plist、prebuild-config、babel-preset-expo、modules-autolinking、modules-core 仅发生同系列补丁更新；其他既有包版本保留。锁文件另有 npm 生成的依赖位置变化。不改 CI 工作流、安卓业务源码或后端。

本地 `npm ci`、Expo Doctor 20/20、TypeScript、安卓测试 56/56（0 失败、跳过）、依赖审计（0 漏洞）、Expo 安卓导出和 Android prebuild 已实测通过。Expo 依赖离线检查通过，在线本地调用遇到网络中断，以原样 GitHub CI 在线检查为准，不禁用或绕过。新版独立 ARM64 预览 APK 与最终 CI 状态待归档；先前 APK 不冒充补丁版本。

后端应用和回测/监控/AI 测试工作流未改，`git diff f3a76b6 -- backend` 为空；先前同版本后端的 7201.602606331 秒连续长测与六项故障演练继续适用于后端，不覆盖新安卓原生产物，未重跑。没有付费服务、实盘交易或真实 OpenAI 请求。

### 安卓补丁复验与新版预览包

- 源码与 APK 构建提交：`34b58d34ddbd4d50a5368afe8aa672fb3e37b9af`。该提交的 [核心 CI（安卓及后端）](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51188041406) 与 [AI CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51188041407) 全部通过，原有在线 Expo 兼容性检查通过。核心 CI 的 ARM64 debug 编译不是此处的预览 APK。
- 在隔离云电脑以同提交、Java 21、Gradle 9.4.1、官方 Android SDK/Build Tools 37.0.0 和 NDK 27.1.12297006 按现有预览流程构建 `assembleRelease`，仅打包 `arm64-v8a`。无 CI 配置修改。首次本地尝试的网络、只读目录和 SDK 安装许可问题在构建环境内解决；未改变项目依赖、业务逻辑或验证步骤。[核验记录](evidence/v07/metric-completeness/android-expo-preview.txt)。
- 产物 `BTC-AI-Pro-0.7.0-arm64.apk`：包名 `com.btcaipro.app.preview7`，版本 `0.7.0`（versionCode 7），大小 **31,578,283 字节**，文件 SHA-256 `fb9c1ba0374efd6c962fc0879b4e888985a298eef6b5c9fd2be5d834ed424ec1`。临时自签 RSA-3072，已验证 APK Signature Scheme v2；证书 SHA-256 `916d551adad67af05786a8717c13db4e1a358f338653eec4f727e276a0d1dd86`。APK ABI、JS bundle 与敏感文件扫描通过。
- 旧预览同包名，签名证书不同，已安装旧预览时不能直接覆盖；不建议为测试而卸载。此次为私下交付的预览包，不是正式发布，也未做真机安装及后台通知验证。
- 后端与工作流相对长测源码无变动；继续沿用原始 7201.602606331 秒与六项演练，只覆盖后端既有范围，不宣称是新 APK 真机证据。此归档仅更改文档和核验证据，不重建 APK，不重跑长测。新增费用 ¥0，真实 OpenAI 调用 0。PR #10 不合并，等待第四次独立复验。

## 第四次专项缺陷修复（开发自验，待独立复验）

基线 dcd9eb488b85aebd53cec58db459f0e391acbca6。[第四次独立复验](https://github.com/HareRai/BTC-AI-PRO/pull/10#pullrequestreview-6470825277) 的三项漏检（0 笔→99 笔、零交易→90%、错误日期）已重现，并由新校验拒绝。根因是以前比对另存的摘要而没有完全对实际正文对账。见[完整设计](PHASE_07_BODY_VERIFICATION.md)及[逐项证据](evidence/v07/body-consistency/README.md)。没有证据说明原始真实行情长测报告有错。此次仅改校验工具、测试及验收文档/证据，不改运行时、依赖、移动端或策略风控。

- 原 312 项从 309 拒绝 / 3 错放行修为 312/312；另新增 108 项不同负例全部拒绝，正确样本、现有合法差异和独立账本均通过。该拒绝率仅覆盖有效已测试样本。
- [原始长测](https://github.com/HareRai/BTC-AI-PRO/actions/runs/51136567779) SHA-256、ZIP、成员、76 项来源均核验；新版严格重核所记录的回测正文通过，验证 JSON 与原结果逐字节一致。7201.602606331 秒、六次演练、24 批零成交。后端及原锁定依赖未变，无需重跑，原件未改未拼接。旧日志未收集完整其它段落，用独立 SQLite/API 专项覆盖新增验真。新增费用 ¥0，真实 OpenAI 调用 0。
- ARM64 继续沿用 34b58d34 原构建（SHA-256 fb9c1ba0374efd6c962fc0879b4e888985a298eef6b5c9fd2be5d834ed424ec1），未重建。本轮依据用户已报告的基础真机反馈：安装启动、导航、BingX 直连、日本时区、过期价清除、重连和锁屏返回正常。未测自动重连时间、后台持续时长、完整 HTTPS 后端业务、后台通知、正式签名及覆盖升级、生产部署。
- PR #10 保持待审、未合并。开发自测不等于独立验收；最终检查以 PR 最新提交触发的 GitHub CI 为准。

开发全量结果：后端 694 项和 12 子测试均通过，0 失败/跳过，整体 95.67%，AI 97.11%（预算 100%、Provider 98.04%）；ruff、格式、mypy、锁定依赖检查通过。安卓 56 项全部通过，TypeScript、Expo Doctor 20/20、离线兼容清单及 Android 导出通过，npm audit 无已知漏洞；单独在线兼容查询遇代理超时，由原样 GitHub CI 补证。[实际回归日志](evidence/v07/body-consistency/README.md)。
