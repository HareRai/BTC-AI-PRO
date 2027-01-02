# BTC AI Pro · v0.6.0 第六阶段开发分支

个人 Android 应用，只读 BingX BTC-USDT USDT 本位永续公开行情。直连模式显示最新成交价，配置个人 HTTPS 后端后可用综合行情、八周期蜡烛图、历史归档及已确认行情分析；经专用 HTTPS 后端授权并完成风险配置后，可生成供手动参考的策略单。**不接交易账户，不下单。** 应用不要求 BingX 密钥。完整产品需求见 [PROJECT_SPEC.md](PROJECT_SPEC.md)，阶段安排见 [ROADMAP.md](ROADMAP.md)，开发前先读 [AGENTS.md](AGENTS.md)。

## 开始监控

1. 按[个人部署](docs/DEPLOYMENT.md)在持久卷上备份、升级到当前迁移头 0010，启动专用单实例。没有内置公共后端。
2. 安卓设置中填入本人控制的 HTTPS 源地址，完全退出再打开。配置设备授权与风险参数。默认直连仅显示价格，不要输入交易所密钥。
3. 首页进入监控中心，创建提醒、检查未读消息、调整通知偏好或暂停。策略中心按状态和时间筛选，展开有效单核验后复制。归档会停止跟踪。重启服务后须重新确认风险配置。
4. 前台本地通知需主动打开并授权。后台不轮询，关闭应用后不会收到新的远程推送。触及价格不代表成交。无合格计划时长期观望是允许的结果。

[运行机制](docs/MONITORING.md) · [告警](docs/ALERTS.md) · [消息](docs/NOTIFICATIONS.md) · [策略事件](docs/STRATEGY_LIFECYCLE.md) · [后台限制](docs/ANDROID_BACKGROUND.md)

## 从手机查看结果

1. 打开 [Pull Requests](https://github.com/HareRai/BTC-AI-PRO/pulls)，进入 v0.6.0 的 Checks。backend 检查 Python 服务、迁移、覆盖率及依赖，android 检查类型、测试、Expo 导出和 ARM64 调试编译。
2. 查看 [本阶段验收记录](docs/acceptance/PHASE_06.md) 和 [BingX 取数说明](docs/BINGX_API.md)。公开样本只用于核查，应用不会读取它们。
3. [独立测试 APK](docs/APK_BUILD.md#第六阶段独立测试包) 使用一次性测试签名。如需正式独立安装的 APK，请按 [安卓构建指南](docs/APK_BUILD.md) 使用本人 Expo 账户的免费额度。CI 的调试编译只验证原生工程，不上传包或签名。真机验证请记录安卓版本、机型、测试时间、网络情况及步骤。

## 后端本地启动

建议 Python 3.12，以下命令从仓库根目录运行。可在允许连接 BingX 公开行情的开发环境执行。初始化无需云服务器或交易所账户。

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

生产所需 Python 包单独锁在 requirements.txt。默认 SQLite 文件为 backend/btc.db，使用 BTC_DB 环境变量可替换路径。使用 Linux 单实例单 worker 启动。一个 WS 接收成交与八周期更新，REST 补偿与核对已收盘记录。刚启动时 /ready 可暂时返回 503。进程使用单 worker。见 [接口和调试](docs/API.md)、[架构](docs/ARCHITECTURE.md)。

## 安卓开发

在「设置 → 外观」选择跟随系统、浅色或深色。默认跟随安卓系统，手动选择会保存；切换外观不需要重启，也不会改变行情或策略计算。

「分析 → 打开离线演示（模拟）」可在没有后端时查看示例策略单、条件不足及行情过期三种场景。先显示策略单或观望原因，下方再展示八周期样例。演示点位由合成测试数据归一化，不是实时价格，不能执行或写入策略历史。退出后回到真实分析入口。

Node 24.24.0、npm 11、Expo SDK 58。应用默认直接访问 BingX 官方 HTTPS 价格接口，便于独立验证。接入已部署的个人后端时，在 apps/mobile/.env 设置 EXPO_PUBLIC_API_URL 为 HTTPS 源站，重新启动打包器或重新构建。后端模式出错时不切换来源。

```bash
cd apps/mobile
npm ci
npm run check
npm test
npx expo install --check
npm run export:android
npm start
```

首页与行情页展示同一份最新成交价、数据时间、距今秒数及请求耗时。设置页显示连接方式和设备时区。分析页需后端。策略页还需专用私有服务、设备凭据与风险设置；回测页需要私有服务和独立历史快照，详见[回测操作](docs/BACKTESTING.md)。正常行情约每 5 秒请求一次；故障时退避，切到后台取消请求。请开启系统自动时间。

## 验证

进入 backend 并激活虚拟环境后执行以下离线测试。测试数据只存在于 tests，CI 不依赖 BingX 的稳定性。

```bash
ruff check app tests migrations
ruff format --check app tests migrations
mypy app
pytest -q --cov=app --cov-report=term-missing --cov-fail-under=90 --cov-precision=2
coverage report --include="app/analysis/*" --precision=2 --fail-under=90
coverage report --include="app/strategy/*" --precision=2 --fail-under=95
# Node 24；用 12 份合成快照验证后端到安卓解析契约
PYTHONPATH=. python tests/check_device_contract.py
```

手动真实探测见 [BingX 接口矩阵](docs/BINGX_API.md)。请勿在多个进程并发补数。部署与密钥边界见 [安全说明](SECURITY.md)。本版未部署服务器，站内信与前台本地通知需配置个人后端。未启用远程推送或付费 AI。


## 第二阶段操作

- 从审核版 742a8da 升级前先停服务并备份，执行 alembic upgrade head。0004 将缺少请求时间证据的原记录保留为待核验或争议，旧断点不能作为确认依据。启动后重新采集近期窗口，较早历史需按[归档说明](docs/ARCHIVE.md)复核。同一版本的客户端会拒绝旧接口缺失时间证据的已收盘记录。
- 后端启动后等待首批数据。价格就绪见 /ready，八周期实时状态另查 /api/v1/market/quality。服务器重启后，磁盘缓存需重新核验。
- 安卓首页查看成交价与合约数据。行情页选周期，长按查看 OHLC，横向拖动或双指缩放，点“更早历史”读取服务器上已经归档的数据。图表时间为 UTC，其余界面用设备时区。安卓手势实际表现仍需设备验证。
- [行情结构和有效性](docs/MARKET_DATA.md) · [迁移、备份与恢复](docs/DATABASE.md) · [历史下载与覆盖检查](docs/ARCHIVE.md)
- npm ci 运行 postinstall 将本地 Lightweight Charts 脚本和授权文本打包，无需 CDN。若改动 scripts/chart.html，执行 node scripts/chart.cjs 后重新打包。

## 第三阶段

升级前停止采集并使用 SQLite backup 备份，运行上面的迁移。分析页读取同一后端的八周期报告，行情页可选均线、布林带、Supertrend、滚动近似 VWAP、当前区域、结构和背离。副图默认成交量。缺数据、过期或断线时停止展示受影响分析。首次观察前的历史不能复现。综合分描述指标方向与强度，不表示胜率。

- [分析接口](docs/API.md) · [数据准入](docs/DATA_QUALITY.md) · [计算引擎](docs/ANALYSIS_ENGINE.md)
- [公式](docs/INDICATORS.md) · [参数](docs/ANALYSIS_CONFIG.md) · [结构](docs/MARKET_STRUCTURE.md) · [多周期](docs/MULTI_TIMEFRAME.md)
- [第三阶段测试和限制](docs/acceptance/PHASE_03.md)

## 第四阶段（PR #7，已合并）

[真实行情长测与恢复报告](docs/acceptance/PHASE_04.md) 已收录原始证据。修复后以 `504cabf` 重新运行 7201 秒，计时内单会话零断线，独立断线演练约 33 秒恢复。期间有限流、行情核对暂停和极端波动，真实候选和发布均为 0。六类持续条件、独立发布校验及失效移除已通过离线多空回归。

- 先停服并备份，执行 `alembic upgrade head` 至 0006；使用专用单所有者 SQLite 卷。不要上传策略库、账户参考资金、私有配置或设备凭据。
- 后端按确认行情生成六类候选，并在公开合约参数、实时 WS 报价、入场条件、独立成本对账和用户风险预算均有效时发布不可变快照。默认没有风险配置，不发布策略。
- 安卓设置页输入自己的设备凭据和风险参数（不是 BingX 凭据）；后端必须配置对应 `BTC_PRIVATE_OWNER_SHA256`，通过受控 HTTPS 访问。策略页在复制前重验状态。失效、过期、暂停或顺序不明的记录不代表可执行策略。
- 价格触及、观察入区和入场条件满足均不是成交，不形成实际盈亏；实时策略不执行交易。独立回测不改变实时状态。
- [策略引擎与风控](docs/STRATEGY_ENGINE.md) · [私有接口](docs/API.md#第四阶段策略接口) · [第四阶段验收证据及限制](docs/acceptance/PHASE_04.md)

## 第五阶段 · 历史模拟

在手机“回测”页选择策略、区间和资金约束，查看任务与研究结果。必须先按[部署与重现步骤](docs/BACKTESTING.md)在专用后端冻结历史快照。应用不内置公共研究服务器。单独运行的模拟进程没有交易所账户或下单接口。真实历史也可能没有任何成交，或缺少部分结算资料。

[事件顺序](docs/BACKTEST_ENGINE.md) · [成交与成本](docs/EXECUTION_MODEL.md) · [绩效口径](docs/PERFORMANCE_METRICS.md) · [验证设计](docs/STRATEGY_VALIDATION.md) · [已知限制](docs/BACKTEST_LIMITATIONS.md)

### 第七阶段本地智能报告

迁移至 0010，配置已存在的设备私有凭据；安卓“分析”页刷新报告。“设置”显示当前 Provider 与预算。本地规则默认，真实 AI、自动请求及预算均关闭；不会请求交易所密钥。见 [AI 架构](docs/AI_ARCHITECTURE.md)、[配置](docs/AI_PROVIDER.md)和[第七阶段证据](docs/acceptance/PHASE_07.md)。任何地域的生产部署可用性不由开发环境证据推断。

## 第八阶段候选

[交付状态与验收矩阵](docs/acceptance/PHASE_08.md) · [部署选择与费用](docs/PHASE_08_HOSTING.md) · [安卓中文教程](docs/ANDROID_GUIDE.md)。当前未发布 v1.0.0 正式版。
