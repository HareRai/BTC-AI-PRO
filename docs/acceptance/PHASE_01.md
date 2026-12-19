# v0.1.0 第一阶段验收记录

2026-12-19 · [PR #3](https://github.com/HareRai/BTC-AI-PRO/pull/3) · 等待用户验收，不代表已发布。

## 本次任务

初始化 Android 与 Python 工程，实测 BingX BTC-USDT 公开接口和断线恢复，建立构建配置、CI 与可核查的文档。基于已批准的 main 规划，未实施第二阶段行情图表和缓存功能。

## 已完成功能

| 任务 | 交付及验证 |
| --- | --- |
| P1-01 至 04 | 已读取三份规范及 README。独立分支、锁文件、忽略规则、环境示例和最小日志；PROJECT_SPEC、ROADMAP 只同步审批和进度状态。 |
| P1-05 至 09 | 8 类非 K 线 GET、8 个 K 线周期、公共 WS、限流退避、时间/数值/空值/跨页校验。见 [接口矩阵](../BINGX_API.md)。 |
| P1-10 至 11 | SQLite WAL，Alembic 首次迁移、临时库降级与重新升级，FastAPI 健康、就绪、报价与异常状态。 |
| P1-12 至 14 | 六页导航与双路径实时报价基础。客户端以 5 秒间隔轮询，未开放入口有明确说明。真机画面和交互待核验。 |
| P1-15 至 16 | GitHub Actions、Android 类型及构建检查、EAS preview 配置。无付费构建、无公开发行物。 |
| P1-17 至 18 | 真实联网和离线测试分开，提交证据、文档和验收候选 PR，等待审查。 |

## 修改文件

见 [完整变更](https://github.com/HareRai/BTC-AI-PRO/pull/3/files)。包括 backend、apps/mobile、.github/workflows/phase1.yml、根目录说明和 docs。AGENTS.md 未修改。

## 实现原理

架构、调试路径和限制见 [架构](../ARCHITECTURE.md)、[API](../API.md)、[构建指南](../APK_BUILD.md)。WebSocket 为独立探测进程，不作为手机推送服务。本阶段不保存历史行情或生成策略。

## 测试结果

开发环境使用 Python 3.12.16、Node.js 24.24.0、npm 11.21.3。可复现命令见 [README](../../README.md)。下列数据源均为本次运行。

| 检查 | 结果及证据 |
| --- | --- |
| 离线测试 | pytest 37 通过、0 失败，app 行覆盖 348/396，即 87.88%。含超时、限流、业务错误、无效价格、时间越界、空值、缺口与冲突、重复、未收盘、失效隐藏、心跳、重连和迁移。Ruff 格式/静态检查、mypy、依赖一致性通过。 |
| REST 真实请求 | 最终 136 个响应，8 个周期分别核验最近两页、排序、重叠、去重及离散历史边界。另 8 次大页请求。见 [请求记录](evidence/rest.jsonl) 与 [大页记录](evidence/page-size.jsonl)。业务码 0 可能伴随空数组。 |
| 连续连接 | [连续测试](evidence/ws-soak.jsonl) 1806.34 秒，4.84 秒收到确认，确认后约 1801.50 秒至结束。一次订阅、360 次 Ping 并回复 Pong、12066 个成交消息帧、0 异常。长测启动后另加了帧类型、重复确认与退出判断，以下两组重连测试使用加强后的版本。 |
| 正常关闭 | [测试 66.36 秒](evidence/ws-drills.jsonl)，主动关闭 3 次，获 4 次订阅确认、8 次心跳、275 个成交消息帧，0 非预期异常。 |
| 异常断线 | [另一次测试 61.27 秒](evidence/ws-interrupt.jsonl)，人为中断测试进程自己的 socket，记录 1 次预期 ConnectionClosedError，约 7.9 秒后再次订阅确认。总计 2 次确认、9 次心跳、302 个成交消息帧。 |
| 端到端数据契约 | 本地 Uvicorn 首次未就绪返回 503，后续 /health、/ready 与 ticker 正常。用 Node 执行安卓端同一解析器，分别成功读取本地后端及 BingX 成交价，见 [时间及报价](evidence/ticker.jsonl)。两次采样时间不同。 |
| 安卓工具链 | Node 测试 4/4、npm ci、TypeScript、Expo 依赖检查、Expo Doctor 20/20、Android prebuild 和 export 通过。早期在线依赖检查曾断开，随后在线重试通过。未将 Node 测试等同真机安装。 |
| 云端 | [首次 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50461914115) 双任务通过。[增加原生检查后的 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50462079818) 双任务通过，Gradle ARM64 assembleDebug 成功，验证 APK 非空。各次结果只对应各自提交，最新提交以 PR Checks 为准。 |
| EAS | @expo/eas-json 28.5.0 成功读取并解析 Android preview，internal、apk、remote 凭据。未登录 EAS、未创建云构建或签名。 |

## 发现的问题

- 早期请求过密导致 100410，历史探测耗尽重试。一次中间运行把空数组误报为字段缺失。延长请求间隔并修正分类后重新完整测试。详见 [限流记录](evidence/initial-limits.jsonl)。
- 持仓量单位仍待独立确认，原始值未用于显示或计算。历史边界是窗口抽查，不能推断整个区间连续。
- FastAPI TestClient 触发 Starlette 关于现有 HTTPX 适配器的弃用警告，需在未来升级前复查。未关闭警告。Node 直接加载 TypeScript 测试模块存在模块类型提示。
- React DOM 与 React 补丁版本曾冲突，现锁为一致版本。根据 Expo 检查对齐 React Native 0.88.2；补齐暗色系统界面依赖。早期 Actions 提示 Node 20 弃用，后续改为固定新版动作提交。

## 尚未完成的功能

未接入付费服务，未实际运行 EAS 构建或真机安装。待有设备时记录机型、版本、六页切换、大字体、断网恢复、前后台和价格隐藏。公开 API 在正式部署地区的持续可用性仍需复核。正式部署、签名备份和覆盖安装属于后续交付，不能由调试编译代替。

## 安全及风险检查

仅公开 GET 和行情订阅，无交易凭据。npm audit 初轮发现 3 条中危关联项，覆盖受影响传递依赖后复测为 0。pip-audit 扫描已锁定 Python 开发依赖，未报告已知漏洞。检查提交范围和敏感文件。后端仅受控开发环境使用。参见 [安全边界](../../SECURITY.md)。

## 是否产生额外费用

未开通付费服务，未使用付费 AI 或 EAS 构建。使用公开仓库标准执行器，未查询个人账户账单。

## Git 提交记录

基线 4fd8c94，初始工程 88e4b0f，原生验证及健康状态 89ded1d。后续测试、文档和核验记录见 [PR 提交历史](https://github.com/HareRai/BTC-AI-PRO/pull/3/commits)。

## 下一步建议

用户审查上述证据及未验证项后决定是否验收。未获明确授权，不合并、不打版本标签、不启动第二阶段。

## 最终验收补测 · 2026-12-19 UTC

**最新代码长测通过，等待用户最终验收。** 本节取代上表旧版连续连接结果作为本次验收依据。首轮记录保留。测试时 PR #3 的代码提交为 [47dd80ebca5d2e0742d4010316f9709fb25dc2f4](https://github.com/HareRai/BTC-AI-PRO/commit/47dd80ebca5d2e0742d4010316f9709fb25dc2f4)，工作区无代码差异。仅追加报告与日志，不改代码或工作流。

在 backend 使用 Python 3.12、websockets 16.0，订阅 BingX 公共 BTC-USDT@trade。以下进程分别建立连接，未把重连前后的时长拼接。JSONL 为原始探测器事件及累计计数，不逐笔存储成交。订阅事件打印在 ack 计数递增前。

| 检查及原始日志 | 命令 | 结果 |
| --- | --- | --- |
| [连续运行](evidence/47dd80e-final.jsonl) | python -m app.stream 1830 | 09:19:13.512677 确认，09:49:39.473818 结束。进程 1831.56 秒，扣除 5.60 秒后约 1825.96 秒。确认 1 次，364 次 Ping 回复 Pong，10754 个成交帧，0 错误、0 重连，退出 0。30 个分钟检查点及末次记录均有心跳与成交增量。 |
| [三次主动关闭](evidence/47dd80e-close.jsonl) | python -m app.stream 65 3 | 66.38 秒，4 次确认、8 次心跳、254 个成交帧、0 错误。 |
| [异常中断](evidence/47dd80e-cut.jsonl) | PYTHONPATH=. python tests/check_interruption.py | 61.29 秒，预期的 ConnectionClosedError 1 次，约 4.86 秒后重新确认。总计 2 次确认、10 次心跳、296 个成交帧。 |

成交计数仅在现有解码器通过频道、非空数据、品种、有限正价格及整数时间戳窗口校验后增加。消息帧数不等于成交笔数，也不能证明无漏单。未另行验证每笔数量或成交 ID 连续性。

离线执行 pytest -q -k 'stream or bad_frames'，2 项通过、35 项未选、1 项已知弃用警告。另向原解码器输入 [12 组明确标记的合成异常](evidence/47dd80e-negative.jsonl)，含错误品种、负价、零价、NaN、布尔价格、过期和未来时间、错误频道、空数组、业务错误、损坏 JSON 和截断 gzip，均被拒绝。未向交易所发送异常载荷。

仍未验证持仓量单位、独立 APK 真机安装和正式部署环境的可用性。未使用付费服务、未接入交易、未启动第二阶段。提交记录与 CI 见 [PR #3](https://github.com/HareRai/BTC-AI-PRO/pull/3)，验收决定由用户作出。
