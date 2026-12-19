# BTC AI Pro v0.2.0 第二阶段验收报告

**待用户独立验收。未合并 main，第三阶段未启动。** 仅公开 BTC-USDT 永续行情，未开通付费服务器、EAS、AI，未使用交易密钥。新增已知费用 0。无部署、无实盘、无信号。

## 环境与可复现版本

2026-12-19 UTC，Linux x86_64 云端临时开发环境，Python 3.12.16、SQLite、Node 24.24.0、Expo 58、Chromium Headless 158.0.8127.0。无 Android SDK、adb、设备或模拟器。联网上游和离线夹具分开，不将测试文件接入产品。

- 基线 19c11f4 后快进到分支已有 b3076df。采集与归档实现、长测脚本来自 98be92634e37948cd5e28c85f2577959d9a8e73d。联网日志第一行记录运行时全部 app 模块 SHA-256。
- 542a296 加入安卓界面、本地图表及对账脚本，e0d1c57a5b4f02182ae94b884dc727486b05fb5b 增加近期修订检测和恢复检查。此后只提交文档和证据。可用 git diff 98be926 HEAD -- backend/app backend/migrations backend/tests/check_phase2.py 验证采集代码未变。
- 最终 CI 请在 [Actions](https://github.com/HareRai/BTC-AI-PRO/actions) 按 PR 最新提交检查 backend 和 android 两项，包括 ARM64 assembleDebug。沿用第一阶段工作流名称。本文入库发生在该次 CI 之前，不预填结果。CI 不上传签名包或 APK。

## 真实联网测试

1. [REST](evidence/v02/rest.jsonl) 12:40:52–12:46:32。8 个非 K 线接口完成字段检查，8 个周期的相邻页和边界探测均完成，最终失败 0。138 次请求中一次业务码 100410 经重试恢复。持仓量独立探测初版脚本误把 v3 列表当对象，修正后按 BTC-USDT 筛选重跑。v2/v3 都没有单位，仍不可用。
2. [独立对账](evidence/v02/archive.jsonl) 12:47:15–12:48:05。单独归档 586 根，1m 为 502 根跨页，其他七档各 12 根。每档读取本地 API 两页、独立调取官方 12 根比较时间与 OHLCV，96/96 相符。重复执行无重复入库。只覆盖所列窗口。
3. [故障演练](evidence/v02/reconnect.jsonl) 独立连接执行正常 close 和底层 socket shutdown，重连 2/2，三次会话合计 27 个确认和 24 次周期核对。记录两次限流。重建 Collector 后八周期重新检查，无尾部断档。同实例及同库第二实例重复启动均拒绝。不声称找回逐笔成交。
4. [恢复复测](evidence/v02/restart.jsonl) 12:51:04–12:51:53。SQLite backup 恢复并校对 3839 行 K 线及另外五张表。新 FastAPI 实例启动，健康、价格、概要、费率、持仓量禁用、盘口、成交接口成功，八周期最新已收盘线与当前线相接。出现两次限流和四次无效帧计数，未留逐帧原因，不能认定为某一类异常。[真实修订](evidence/v02/revisions.jsonl) 中 5m 与 15m 在同一收盘边界发生价格和量修订，记录冲突和复查后版本。收盘后首次 REST 值仍可能被交易所改写。
5. [连续运行](evidence/v02/soak.jsonl) 见下表及记录。以 9 个订阅、心跳及 8 个初始窗口全部就绪为计时起点，每分钟检查同一会话和各通道计数增长。连接连续不等于全程数据可用。

计时从 12:42:13.800 到 13:12:14.800 UTC，1801 秒，单会话，断线 0。扣除预热后新增 11761 笔成交和 360 次心跳。每次采样八个周期均有新帧。30 个分钟采样中 live 28 次，第 541 秒 limited、第 1081 秒 gap，均在下一采样恢复。REST 共计 7 次限流观察，不能据此推算可用率。最终归档 3875 根，八个周期库内缺口为 0。[长测冲突与修订](evidence/v02/soak-revisions.jsonl) 各 6 条，结束时 disputed 为空。日志首行哈希逐项与 e0d1c57 工作树中的 app 文件匹配。

### 数据覆盖（UTC，右端不含）

[理论查询窗口与最早命中样本](../BINGX_API.md) 和下表的实得连续区间分别报告。限于本次库，无全历史连续性结论。没有聚合或插值。

| 周期 | 独立归档实得连续区间 | 长测实得连续区间 | 长测根数 | 两库内部缺口 |
| --- | --- | --- | ---: | ---: |
| 1m | 2026-12-19 04:24 至 2026-12-19 12:46 | 2026-12-19 04:22 至 2026-12-19 13:12 | 530 | 0 |
| 5m | 2026-12-19 11:40 至 2026-12-19 12:40 | 2026-12-17 19:05 至 2026-12-19 13:10 | 505 | 0 |
| 15m | 2026-12-19 09:30 至 2026-12-19 12:30 | 2026-12-14 07:45 至 2026-12-19 13:00 | 501 | 0 |
| 30m | 2026-12-19 06:00 至 2026-12-19 12:00 | 2026-12-09 03:00 至 2026-12-19 13:00 | 500 | 0 |
| 1h | 2026-12-18 23:00 至 2026-12-19 11:00 | 2026-11-28 17:00 至 2026-12-19 13:00 | 500 | 0 |
| 4h | 2026-12-17 08:00 至 2026-12-19 08:00 | 2026-09-27 08:00 至 2026-12-19 12:00 | 499 | 0 |
| 1d | 2026-12-06 00:00 至 2026-12-18 00:00 | 2025-08-07 00:00 至 2026-12-19 00:00 | 499 | 0 |
| 1w | 2026-09-14 00:00 至 2026-12-07 00:00 | 2020-06-01 00:00 至 2026-12-14 00:00 | 341 | 0 |

## 离线和构建检查

- Linux 后端 60 通过、0 失败，app 覆盖率 87.94%，Ruff 检查与格式、mypy 均通过。一条 Starlette TestClient 依赖弃用告警。首次断点测试发现起始边界多报零长度缺口，修复后重跑通过。包含新库与升级、批量写、重叠、缺口、恢复、事务失败、冲突、过期、损坏压缩数据、无效品种、价格、时间、超时及限流。
- 安卓客户端 TypeScript 和 Node 7 通过、0 失败。Expo doctor 20/20，依赖匹配检查、prebuild 和 Android 导出通过。曾发生联网代理超时，重跑成功。pip-audit 与 npm audit 未报已知漏洞，敏感路径检查无命中。detect-secrets 报告两份日志首行共 22 个高熵字符串，已逐一确认为 11 个公开源码文件的 SHA-256，两份一致。无真实密钥。
- [离线 Chromium 回放](evidence/v02/chart.jsonl) 12:46:24–13:06:29。直接加载应用打包 HTML，使用断线演练库真实数据。320、412、640 像素宽及两种字号下八档顺序切换、历史前插、尾部更新、十字光标、拖动、滚轮缩放通过，未观察到脚本错误或外部请求。1m 回放 1202 秒共 533 轮，18 次抽样的 JS 堆约 8.5–32.7 MB，不能作为无内存泄漏或安卓性能证明。
- **未验证** Android 真机安装、手势与双指缩放、快速切换的真实网络竞争、弱网和系统断网、前后台、电池及长时内存。未验证部署地区、正式 HTTPS 服务和真实云成本。断线演练不等于整机断网。服务端 REST 调度按实例限流，多个独立探测共享出口仍可能受限。本轮独立探测有时间交叠，复测建议顺序执行。归档与同库实时采集互斥。

## 复测命令

先按 README 安装依赖。在线检查使用独立空库，恢复目标文件必须不存在。仅手动执行，先确认出口允许访问。

```bash
cd backend
source .venv/bin/activate
ruff check app tests migrations && ruff format --check app tests migrations
mypy app
pytest -q --cov=app --cov-report=term-missing --cov-fail-under=80
uvx pip-audit --disable-pip --no-deps -r requirements-dev.txt
export PYTHONPATH=.
python -m app.audit
export BTC_DB=archive-run.db
alembic upgrade head && python tests/check_archive.py
export BTC_DB=drill-run.db
alembic upgrade head && python tests/check_phase2.py drill
BTC_DB=restore-run.db python tests/check_service.py drill-run.db
export BTC_DB=soak-run.db
alembic upgrade head && python tests/check_phase2.py
cd ../apps/mobile
npm ci && npm run check && npm test && npm audit --audit-level=moderate
npx expo install --check && npx expo-doctor
npx expo prebuild -p android --no-install
npm run export:android -- --max-workers 2
# 独立安装 Playwright 与 Chromium，或用 CHROME_PATH 指定已安装 Chromium
python scripts/chart_check.py ../../backend/drill-run.db 1200
```
