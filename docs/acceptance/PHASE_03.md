# v0.3.0 第三阶段独立验收材料

> **更新**　本轮修复、CI 双门槛和最终长测见 [第三阶段最终验收修复](PHAS_03.md)。下文为 843a1bd 初审材料。

第三阶段开发分支，未合并。基线 1e53a41。后端 37c10a25db36c942eaf52f171c43f6f7209a047d，移动端与回放 40812935229a70542fe34add97afdc285f5aa558。长测在工作区启动，随后提交相同文件。启动时记录的20个应用文件、迁移0005与长测脚本共22个 SHA256 全部与 4081293 一致。后续增补审计脚本与报告，不改运行路径。最终 Actions 以 PR 最新提交 Checks 为准，不能用基线或旧提交替代。

## 结果

2026-12-20 日本时间，以下证据均为 2026-12-19 UTC。Linux x86_64，AMD EPYC 9V74，nproc 9，约9.7 GiB 内存，Python 3.12.16、Node 24.24.0、SQLite 单实例。本地无安卓 SDK、模拟器或真机。目录 [evidence/v03](evidence/v03/) 不包含账户、数据库或完整历史数据。

| 核查 | 实际结果 | 证据 |
|---|---|---|
| 离线回归 | 82通过，0失败。后端1556/1678=92.73%，分析662/674=98.22%，Ruff 格式、静态检查、mypy 通过。Starlette TestClient 有 httpx 弃用提醒 | [offline.txt](evidence/v03/offline.txt) 本机路径已脱敏 |
| 离线时间及准入专项 | 复跑8项通过，0失败，不重复计入总数。覆盖截断、摆动延迟、背离、修订重放、争议、缺口、缓存与权重。合成测试不代表真实行情 | [测试实现](../../backend/tests/test_analysis.py) |
| 真实行情 | 22:45:20 至23:45:21，3601.19秒，单连接9个订阅，729次心跳、20208条成交。62个分析样本均八周期可用，含首尾复查。限流累计7次，过滤无效消息5条。无法据此推断交易所原因，分钟采样也不能证明秒级无缺口 | [live.jsonl](evidence/v03/live.jsonl) |
| 主动异常断开 | 计时结束后人为 shutdown，8周期全部无效。会话2重新确认9个订阅，REST rechecked 从8到16。复核期间曾隔离15m，23:45:59恢复，重新分析8周期有效 | [live.jsonl](evidence/v03/live.jsonl) |
| 修订审计 | 16次真实冲突、16次复核修订，逐一检验旧值与新值在各自观察时点可读取，终态争议0。两次完整回放逐周期断言摘要的趋势、RSI、ADX、结构确认、区域上下界和输入摘要一致 | [版本](evidence/v03/versions.jsonl) · [首次](evidence/v03/replay.jsonl) · [恢复后](evidence/v03/replay-end.jsonl) |
| 真实数值对账 | 两次全窗口共335278个非空字段比较，含原始时间、收盘和成交量，亦核对所有空值。最大绝对差约4.075e−10，0超差。独立参考为批量公式，未使用外部行情。试跑发现 MFI 平价舍入问题，改为十进制价格和判方向并以 Fraction 复核，修复前时长未计入 | [首次](evidence/v03/parity.jsonl) · [恢复后](evidence/v03/parity-end.jsonl) 每项为数量与最大绝对误差 |
| 性能 | 首次回放冷算395.658 ms，紧接同输入60.484 ms。连续测试首样本后分析中位71.17 ms，命中409次、追加65次、重建22次，命中82.46%，计算异常0。含重连峰值90188 KiB RSS。不是并发生产承诺 | [回放](evidence/v03/replay.jsonl) · [采集](evidence/v03/live.jsonl) |
| 移动端 | 10项通过，0失败，TypeScript、依赖兼容、Expo Doctor 20/20、Android prebuild 与 Android export 通过。无安装证据 | [mobile.txt](evidence/v03/mobile.txt) |
| 离线 Chromium 158 | 本地真实归档及后端序列通过八周期、6副图、图层、确认标记和区域检查。合成错价清层。320/412/640宽拖动、滚轮缩放、十字光标通过。20分钟553轮行情更新，浏览器错误0。长循环期间图层关闭 | [chart.jsonl](evidence/v03/chart.jsonl) |
| 安全 | npm audit、锁定 Python 依赖 pip-audit 未报告已知漏洞。无新增运行依赖。仅公开数据、无实盘、无付费 API、部署或 EAS。未开通付费服务，未产生已知新增服务费用 | PR Checks 另核对安全及构建步骤 |

八周期依次为1m/5m/15m/30m/1h/4h/1d/1w。初始连续根数 500/500/500/499/499/499/499/341，恢复后 560/512/504/501/500/499/499/341。每行 parity 的实际覆盖为 [end−n×周期,end)，各窗口缺口0，不能外推全部历史。对账脚本不加载外部日周锚点，区域计数和哈希只用于该单周期运行。带锚点使用 replay 核验。

## 复核方法

在 backend 目录激活开发环境。新一轮联网运行使用全新专用库；自行替换两个时间参数为新日志中首个和恢复后有效 sample 的 as_of。原始数据库不公开。运行时确保只有一个采集器。

```bash
ruff check app tests migrations
ruff format --check app tests migrations
mypy app
pytest -q --cov=app --cov-report=term-missing --cov-fail-under=85
coverage report --include='app/analysis/*' --fail-under=90
pytest -q tests/test_analysis.py -k 'time_travel or prefix or divergence or cache_and_alignment or admission' -v
uvx pip-audit --disable-pip --no-deps -r requirements-dev.txt
export PYTHONPATH=. BTC_DB=p3-run.db
alembic upgrade head
python tests/check_phase3.py >../.p3run.log
python tests/check_versions.py p3-run.db ../.p3run.log 4081293
python tests/check_parity.py p3-run.db 1797720320206
python tests/check_parity.py p3-run.db 1797723958879
python tests/check_replay.py p3-run.db 1797720320206 /tmp/p3chart.json
python tests/check_replay.py p3-run.db 1797723958879
cd ../apps/mobile
npm ci
npm run check
npm test
npm audit --audit-level=moderate
npx expo install --check
npx --yes expo-doctor
npx expo prebuild -p android --no-install
npm run export:android -- --max-workers 2
CHROME_PATH=/tmp/chromium python scripts/chart_check.py ../../backend/p3-run.db 1200 /tmp/p3chart.json
```

本地复用已安装移动依赖并运行 node scripts/chart.cjs。干净安装由 CI 执行。图表脚本额外需要 Playwright 和可执行 Chromium。回放应在保留同一观察版本的数据库上进行，若图表归档已修订，需使用对应时间备份。

## 尚待核验

- 安卓真机、触控手势、切网和前后台、字体及长时内存未实测。原生编译结果仅以最新 CI 为准。正式 HTTPS 部署、完整历史与持仓量单位仍未确认。
- 见[配置差异](../ANALYSIS_CONFIG.md)。只发布正式分析，不提供未收盘预览。历史可复现性仅限本机已观察版本且参数、算法一致。移动端只开放既有均线周期档，其他参数在服务端调整。窗口移位需重算，版本存储持续增长。
- GitHub 原工作流最低覆盖率80%，本次在本地额外执行85%和90%双门槛。没有启动第四阶段。请独立审查最新提交及实际检查结果。

根目录运行 detect-secrets scan。扫描命中均经逐项比对为证据中的文件、输入、配置或 Git 摘要，未发现凭据。
