# 第四阶段 v0.4.0 独立验收修复报告

2026-12-20 UTC · [PR #7](https://github.com/HareRai/BTC-AI-PRO/pull/7) · `feat/phase4-strategy-risk` · 等待再次独立验收。未合并，未启动第五阶段。

## 验收范围与版本

两项缺陷均已复现并修复。自动化检查、修复后真实行情连续运行及计时外断线恢复已通过。**本次真实行情未生成候选或正式策略。** 真实运行验证了采集、分析、风险拦截和恢复。有效计划的生成、确认、失效和安卓移除由离线测试覆盖，不能据此推断收益、胜率或真机行为。

| 记录 | 提交或证据 |
| --- | --- |
| 已合并的 PR #6 基线 | `141cc23432b25137d9544ce50339624b2287d935` |
| 修复前 | [5596bb25a29b34ee7213596e01ecca4f62075c07](https://github.com/HareRai/BTC-AI-PRO/commit/5596bb25a29b34ee7213596e01ecca4f62075c07)。其[旧报告](https://github.com/HareRai/BTC-AI-PRO/blob/5596bb25a29b34ee7213596e01ecca4f62075c07/docs/acceptance/PHASE_04.md)和旧长测仅作历史记录 |
| 规则、校验及专项测试 | [05cd855](https://github.com/HareRai/BTC-AI-PRO/commit/05cd85520edae724ac79fb7721b5ea3ee24cd5ce) 与 [65f3919](https://github.com/HareRai/BTC-AI-PRO/commit/65f3919a887dc049c9ae25086a66622e4ca99ff0)。首次 CI 提示复现脚本导入顺序，已修正 |
| 最终运行源码 | [504cabf0ed73d7b76869a78f5b75246affb18050](https://github.com/HareRai/BTC-AI-PRO/commit/504cabf0ed73d7b76869a78f5b75246affb18050)。规则指纹 `42bb4e111f0a336b5524`。[42 个文件 SHA256](evidence/v04-final/source-sha256.json) 包含后端 app、迁移、运行依赖锁和长测脚本 |
| 完整检查 | [运行提交 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50634700178) · [步骤与输出摘录](evidence/v04-final/ci.json) · [PR 最新检查](https://github.com/HareRai/BTC-AI-PRO/pull/7/checks) |
| 真实行情 | [Actions 原始运行](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50634695861) · [原始 JSONL](evidence/v04-final/phase4.jsonl) · [独立核验](evidence/v04-final/summary.json) |

## 两项缺陷及复现

[同一脚本](../../backend/tests/check_phase4_guards.py) 用合成八周期输入执行真实信号识别、构造、独立校验、SQLite 追加事件与调度器监控。分别验证做多和做空方向。脚本单独调用监控以隔离行情反转，全链路测试另用真实迁移库和调度器跨越 1h、4h 收盘，间隔 6 秒，历史修订水位保持 [0, 0]。两个场景关键周期均无内部冲突。

| 操作 | [修复前输出](evidence/v04-final/before.jsonl) | [修复后输出](evidence/v04-final/after.jsonl) |
| --- | --- | --- |
| 4h 和 1h 一起由多转空或由空转多 | 两个方向均为已进入区间，每例仍有 1 张有效计划 | 均追加已失效事件，有效数各为 0，原始快照不变 |
| 单独改编号、锚点、最低量能、总分、警告、输入摘要或证据 | 两方向共 14 次均被放行 | 14 次均拒绝，合法对照样本通过 |

修复前输出来自本地隔离复现，直接加载原测试数据构造函数并使用内存 SQLite，未启动网络或 HTTP 服务。修复后结果与 GitHub 作业输出一致。可在完整开发依赖环境中从仓库根目录复跑，两份工作副本都使用新复现脚本。

```bash
set -eu
tmp="$(mktemp -d)"
for rev in 5596bb25a29b34ee7213596e01ecca4f62075c07 504cabf0ed73d7b76869a78f5b75246affb18050
do
  mkdir "$tmp/$rev"
  git archive "$rev" backend | tar -x -C "$tmp/$rev"
  git show 504cabf0ed73d7b76869a78f5b75246affb18050:backend/tests/check_phase4_guards.py > "$tmp/$rev/backend/tests/check_phase4_guards.py"
  (cd "$tmp/$rev/backend" && PYTHONPATH=. python tests/check_phase4_guards.py)
done
```

[策略引擎与风控](../STRATEGY_ENGINE.md) 定义六种版本化持续规则和独立对账算法。[接口文档](../API.md) 说明拒绝码及历史记录。失效时取消待入场计划，已确认过条件的计划保留观察事件并停止跟踪。系统不推断用户实际成交或平仓。

## 自动化、跨端和安全

GitHub Actions，Ubuntu，Python 3.12、Node 24.24.0、Java 21。命令和运行顺序见 [CI 定义](../../.github/workflows/phase1.yml)。[54 项新增测试](evidence/v04-final/new-tests.log) 包含在全量测试中。[策略和分析复跑明细](evidence/v04-final/regressions.log) 列出 156 项，不重复计入总数。

| 检查 | 结果 |
| --- | --- |
| 后端全量 | 225 项通过，另有 12 个子测试，0 失败。Starlette TestClient 使用 httpx 的弃用警告 1 条 |
| 覆盖率 | 后端 94.74% ≥ 90%，分析 98.24% ≥ 90%，策略风控 98.09% ≥ 95%。持续规则模块 100% |
| 生命周期 | 六类策略多空两侧，原始触发不再出现但核心条件仍成立时保留，关键条件破坏后移除。量能低于阈值不得确认，达到阈值后可确认，后续失效保留事件 |
| 独立校验 | 正常快照对照、35 个单字段变异、嵌套评分和证据、候选与快照同步改写、结构化拦截、独立资金与成本对账、满分仍拦截 |
| 原有回归 | 防未来数据、时间边界、PR #6 重复刷新与等值小数、争议独立复核、混合页、数据库迁移至 0006、不可变快照与并发发布均通过 |
| 跨端 | 12 份实际后端生成的合成多空快照通过安卓解析、复制及图层校验，切为失效状态后拒绝展示、画线与复制 |
| 安卓 | 20 项通过，0 失败，0 跳过。类型检查、Expo 检查和导出、ARM64 调试编译均通过，运行提交的编译耗时 10 分 13 秒。未发布 APK |
| 安全 | Ruff、格式、mypy、pip check、pip-audit、npm audit 和敏感路径及内容扫描通过。未发现已知依赖漏洞。未接入账户、交易密钥或资金权限 |

## 修复后真实 BingX 行情

使用全新临时数据库、公开 BTC-USDT 永续接口和脚本中的非个人风险参数。未使用旧长测、模拟行情、自动下单或放宽门槛。八周期就绪且首次评估完成后开始计时。UTC 2026-12-20 14:02:40.108 至 16:02:41.109，单调时钟 **7201.003 秒**。全日志 132 行，计时段为初始加 120 次分钟采样。增量不含预热和受控演练。

| 观察项 | 结果 |
| --- | --- |
| 会话 1 | 9 项订阅确认，0 次断线，1440 次心跳，56187 条成交更新，八周期每分钟都有更新 |
| K 线消息增量 | 1m 17144、5m 16273、15m 16941、30m 17086、1h 17159、4h 17195、1d 17209、1w 17216。消息量不等于收盘根数 |
| 调度 | 3583 次新增循环，六类各新增 120 次评估，0 调度异常。计时末累计修订 31 条 |
| 采集与风险阻断 | 120 个 live 和 1 个 gap 采样。限流计数增加 18，调度有 75 次 limited、139 次 gap 暂停。采样状态不代表逐秒可用率 |
| 观望 | 15m 极端波动 95 个样本、5m 23 个、1m 2 个、行情暂停 1 个。121 个样本发布均未就绪，候选、正式快照、状态事件和最终校验拒绝均为 0。上游已阻断，未观察到真实发布校验路径 |
| 资源 | 进程峰值 RSS 从 102768 增至 121012 KiB，恢复后 121780 KiB。单次运行不足以判断长期趋势 |

UTC 16:00:41.109 的 5m 数据暂不可用，1 项争议、行情暂停，评估计数仍为 118。16:01:41.108 已恢复 live、争议归零，评估计数升至 120。该次暂停没有造成 WebSocket 会话更换。

**独立受控断线** 在计时结束后才开始。UTC 16:02:41.111 主动关闭连接，16:02:41.163 记录重连中，八周期待核对，发布不可用。16:03:14.178 会话 2 已恢复 live，耗时 33.067 秒。9 项订阅确认，重查计数 8 → 16，评估计数 121 → 122，未完成核对和争议均为 0。行情恢复后仍受 15m 极端波动限制，未开放发布。

## 证据复核与限制

[GitHub 原始工件](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50634695861/artifacts/17375120288) 保留 14 天。下载的 ZIP 摘要与 GitHub 元数据相同，解压后 JSONL 与作业控制台提取行逐字节一致。日志首行包含提交和运行源码清单。仓库保留完整 JSONL，未上传数据库、私人配置或密钥。

- ZIP SHA256 `2a7684916ac34998c951dab71972cd295ed60e8ab222e0253cbf9fb210bfc52c`
- JSONL SHA256 `bf2a218a5a027abb3fb70f71fada18333be50137d75bc2408fd37e45a75d91d5`

从仓库根目录执行以下命令复核。

```bash
sha256sum docs/acceptance/evidence/v04-final/phase4.jsonl
cd backend
python tests/verify_phase4.py ../docs/acceptance/evidence/v04-final/phase4.jsonl 504cabf0ed73d7b76869a78f5b75246affb18050
python -m unittest discover -s tests -p 'test_phase4_evidence.py' -v
```

真机安装、切网、前后台、SecureStore、私有 HTTPS 部署、持仓量单位、完整历史覆盖和真实发布后的生命周期仍待验证。未开通付费服务，未核对平台账单。停止新增功能，保留 PR 正式待审状态。
