# PR #5 第三阶段最终验收修复 · v0.3.0

修复基线为 843a1bd。本文件按验收指令使用 PHAS_03.md，原 [PHASE_03.md](PHASE_03.md) 保留初审历史。本轮结果取代旧报告相应结论。仅请求独立复核，不自动合并。

## 版本与检查

- 83d0e6b 更新 GitHub Actions。backend 必须依次通过全后端85%与分析90%门槛，精度两位，任一步失败则任务失败。未更改仓库管理员的分支保护规则。
- b2b9fde 为实际启动长测的后端。eff946d8ff983c0130e3945eba4f553aa215b3d5 为最终应用源码，包括移动端修复。启动记录中24份后端源码、迁移与长测脚本的 SHA256 与最终应用提交全部匹配。其后只提交文档与测试证据。
- [应用提交 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50563688037) 后端和 Android ARM64 debug 均为 success。[作业与步骤](evidence/v03-fix/ci.json)含两个门槛和原生编译记录。文档提交另查 [PR 最新检查](https://github.com/HareRai/BTC-AI-PRO/pull/5/checks)。

## 修复与离线验证

2026-12-20 UTC，Linux x86_64、Python 3.12.16、Node 24.24.0、SQLite。离线异常与测试信号均为合成样本。归档行情回放中人为变更字段的用例同样属于故障注入。

| 项目 | 结果 |
|---|---|
| 回归 | [后端](evidence/v03-fix/offline.txt) 96通过、0失败，93.02%。分析98.24%。Ruff 检查及格式、mypy 通过。Starlette 的 httpx 弃用提醒仍存在 |
| 时间与准入专项 | 同一套测试中22项单独重跑全部通过，含截断前缀、版本回放、冲突、区域、形态及图表版本。保留前两阶段测试 |
| 多周期冲突 | 原版合成强度均80时，只有周线下跌或只有1m下跌均被输出为强势偏多且冲突为空。修复后两者均报告7对反向周期。前者3对关键冲突，暂停综合分。后者短期组仍偏多，单列1m逆势，76.8降为38.4。详见[评分](../MULTI_TIMEFRAME.md) |
| 区域逐根回放 | 合成6个截断窗口，强度依次10、25、25、0、45、45。验证形成、触及、翻转失效、回踩恢复。末端新增 EMA 与改变 ATR 后合并为新区域，之前的相交仅作参考，前五个窗口不变。另测晚到证据。独立数值样本验证等高低、供给需求影线及回撤价，见[定义](../MARKET_STRUCTURE.md) |
| 行情与图层 | 针对仅改开、高、低、收、量分别核验早于最新两根的修订也会改变摘要。一次成交量用例跨系统分钟失败，复跑通过后将该组合成测试时钟固定到样本窗口内，未移除断言 |
| 移动端 | [13通过、0失败](evidence/v03-fix/mobile.txt)。合成异步响应走真实请求钩子逻辑，模拟快速换周期、版本改变、旧请求无视取消、前后台切换。TypeScript、Expo Doctor 20/20、依赖兼容、Android prebuild 与 export 通过 |
| 图表 | [Chromium 158 离线回放](evidence/v03-fix/chart.jsonl) 八周期、6副图、320/412/640宽通过。分别篡改时间及五个量价字段、替换版本、错配周期均清空。随后无指标长循环1201秒、558轮、浏览器错误0。未在真机执行 |
| 安全 | npm audit 和锁定 Python 依赖 pip-audit 未发现已知漏洞。detect-secrets 命中经摘要比对均来自 Git、配置、输入或文件哈希。未新增依赖、付费服务、账户或交易功能，未产生已知额外服务费用 |

## 真实联网与独立对账

[原始日志](evidence/v03-fix/live.jsonl) 使用 UTC 毫秒。01:10:22 至02:10:24 期间同一 WS 会话连续3601.269秒，9个订阅、728次心跳、21568条成交。限流计数3，无效消息计数40，不对异常来源作推断。62个分析样本含首尾复核，61个全部有效。02:00:23.823 时 15m、30m 和1h 最新收盘未确认，全局 gap 阻断八周期分析，下一样本恢复。采样不能证明每秒都有效。4次采样有周期分歧，无真实关键冲突，关键冲突验证来自合成用例。

计时后主动 shutdown 连接，重连期间八周期全部暂停。02:11:07 会话2恢复，9订阅齐全，REST rechecked 从8到16，八周期再次有效。[修订核验](evidence/v03-fix/versions.jsonl) 记录真实冲突12次、复核修订12次，全部在各自观察时点核对前后值，最终争议0。连续段缓存命中402、增量67、重建19，计算错误0。首样本后中位耗时105.107 ms，含恢复峰值91676 KiB。

独立批量公式与流式指标按全部字段核对，绝对容差1e−8、相对容差1e−9。两轮含原始字段共335232个非空数值，空值位置一致，最大绝对误差约3.93e−10，0超差。按 1m/5m/15m/30m/1h/4h/1d/1w 分列，窗口范围为各行 [end−n×周期,end)，各次对账窗口内无缺口。

- [首次对账](evidence/v03-fix/parity.jsonl) 500/500/499/499/499/499/499/341 根，[首次回放](evidence/v03-fix/replay.jsonl)。
- [恢复后对账](evidence/v03-fix/parity-end.jsonl) 561/512/503/501/500/499/499/341 根，[恢复后回放](evidence/v03-fix/replay-end.jsonl)。

## 可复核命令

先按 README 安装依赖。后端在 backend 激活虚拟环境，网络测试只在单一采集进程和全新专用库运行。下列时间戳对应此次本地数据库，其他运行须改为新日志的首末有效 as_of。未把原始数据库提交公开仓库。

```bash
ruff check app tests migrations
ruff format --check app tests migrations
mypy app
pytest -q --cov=app --cov-report=term-missing --cov-fail-under=85 --cov-precision=2
coverage report --include='app/analysis/*' --precision=2 --fail-under=90
pytest -v tests/test_analysis.py -k 'time_travel or prefix or divergence or cache_and_alignment or admission or pair_conflicts or zone_replay or confirmed_references or chart_versions'
uvx pip-audit --disable-pip --no-deps -r requirements-dev.txt
export PYTHONPATH=. BTC_DB=p3-repair.db
alembic upgrade head
python tests/check_phase3.py >../.repair-live.log
python tests/check_versions.py p3-repair.db ../.repair-live.log eff946d
python tests/check_parity.py p3-repair.db 1797729022195
python tests/check_replay.py p3-repair.db 1797729022195 /tmp/chart-repair.json
python tests/check_parity.py p3-repair.db 1797732667356
python tests/check_replay.py p3-repair.db 1797732667356
cd ../apps/mobile
node scripts/chart.cjs
npm run check
npm test
npm audit --audit-level=moderate
npx expo install --check
npx --yes expo-doctor
npx expo prebuild -p android --no-install
npm run export:android -- --max-workers 2
CHROME_PATH=/tmp/chromium python scripts/chart_check.py ../../backend/p3-repair.db 1200 /tmp/chart-repair.json 1797729022195
cd ../..
uvx --from detect-secrets detect-secrets scan
```

图表脚本需要 Playwright 及本地 Chromium。CI 使用 npm ci 和 Gradle ARM64 assembleDebug，未发布 APK。仍待验证安卓真机触控、安装、切网及长期运行、正式 HTTPS 环境、全历史覆盖和持仓量单位。区域是几何参考，不证明隐藏挂单或机构行为。历史重放局限于已观察版本。未进入第四阶段。
