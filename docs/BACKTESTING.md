# 第五阶段实施计划 · 2026-12-21

PR #7 合并基线 `a43cc6ef4cf7984c3b5730700c14b0e0c54596c0`，[基线检查](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50668844080) 成功。仅开发 feat/phase5-backtesting。沿用单用户私有 HTTPS、SQLite、Alembic 和安卓 Expo。禁止自动执行或连接交易账户。

## 交付顺序

1. 分页低频采集公开 BTC-USDT 永续行情，冻结八周期及结算历史。分别保存请求时间、数据摘要、缺口和原生重叠比对。公开回补是事后修订快照，不能冒充当时已观察的版本。缺预热或关键数据时拒绝。
2. 独立 UTC 时钟按收盘顺序驱动第三阶段指标和结构、第四阶段六类策略、持续条件和风控。资金费、订单、成交、仓位和账户按确定顺序追加。下一可交易时刻才允许成交。同根歧义保守处理。
3. 逐笔对账后计算绩效、分组、基准和比较。训练、验证、样本外按时间隔离。在独立候选上做滚动、敏感性、成本与成交压力和种子重采样。
4. 单独进程运行，任务保存配置、快照版本、进度、启动和结束时间，外键明细保存事件、账本与曲线，完成后原子发布报告。私有 API 与安卓提供配置、历史、取消、重跑、图表和导出。
5. 旧测试全部保留，后端及分析各 ≥90%，策略风控 ≥95%，回测 ≥90%。专项核对时序、财务、隔离、重复结果、迁移、API 和移动端，真实历史测试按实际覆盖报告。120 分钟同时检查在线行情、任务、资源和故障恢复。检查安全、ARM64 调试编译和文档，转交独立验收。

既有限制包括历史版本首次可见时间、5m/15m 公开窗口、持仓量单位、账户费率和强平资料缺失、真机及正式部署未验证。第四阶段长测没有产生正式信号。没有盈利或最低交易数的放行要求。

## 实际部署与复现

使用 Linux、Python 3.12、单 worker 和独立私有目录。先按 README 安装依赖、配置 BTC_DB 和第四阶段设备认证。不要在实时服务运行期间并行补数。以下从 backend 执行，历史文件应为新文件。90 为请求天数，可设 1 到 730。下载会额外请求预热，不能据请求长度推定真实覆盖。

```bash
umask 077
mkdir -p "$HOME/btc-history"
export BTC_HISTORY="$HOME/btc-history/bingx-$(date -u +%Y%m%dT%H%M%S).jsonl.gz"
python -m app.backtest.download "$BTC_HISTORY" 90
export BTC_HISTORY_SHA256="$(sha256sum "$BTC_HISTORY" | cut -d' ' -f1)"
export BTC_GIT_SHA="$(git rev-parse HEAD)"
python - <<'PY'
from app.backtest.jobs import source
from app.backtest.data import Snapshot
path, version, sha = source()
print(sha, Snapshot(path, version).quality)
PY
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --workers 1
```

只从自己的干净检出记录 Git SHA，固定文件摘要后以只读方式交付。保留原 gzip、对应代码和依赖。部署使用私人 HTTPS 网关和专用设备，不能把密钥放进 EXPO_PUBLIC 环境变量。

### 手机操作

1. 配置私有后端 HTTPS 源。在“回测”使用当前同源设备授权，或仅在本次页面输入专用设备凭据。检查历史快照截止，按 30、90、180、365、730 天快捷填充或输入自定义 UTC 日期。
2. 点选一种或多种策略，选择信号决策频率。填写模拟资金、风险比例、名义、手续费和滑点。高级参数控制成交模型、资金费用、保证金、验证、敏感性和重采样。默认设置为测试用研究假设，不能视作个人风险建议。
3. 启动后前台每 4 秒轮询。断网不代表任务已取消。可从历史重新进入、取消或按原配置重跑。完成后查看概览、曲线、分组及按方向和策略筛选的交易。图表可横向拖动、缩放和点选。选择相同条件的历史任务进行对比，按需保存 JSON、Markdown、交易 CSV 或执行事件 CSV 到 Android 选择的文件夹。删除需确认。
4. minute-3 报告将歧义交易、歧义撤单和流动性拒绝分开显示。可分页检查执行事件。仅看交易列表会漏掉未成交的撤单。旧版报告提示未记录，保留原有结果。

### 研究请求示例

将起止时间换成已验证快照内的 UTC 时间。其余字段默认值见 OpenAPI 与 app/backtest/config.py。这里仅为参数示例。

```json
{
  "start": 1795132800000,
  "end": 1797724800000,
  "cadence": "5m",
  "profile": {
    "capital": "10000", "risk": "0.5", "cap": "50", "notional": "5000",
    "leverage": "1", "min_rr": "1", "fee": "0.06", "slip": "0.03",
    "funding": "0.05", "max_rank": "98", "max_active": 1, "minutes": 15,
    "shares": [50, 30, 20],
    "enabled": ["趋势跟随", "趋势回调", "结构突破", "震荡区间", "假突破反转", "多周期共振"]
  },
  "research": true, "parameter": "risk", "grid": [0.5, 1.5, 0.5],
  "train": 14, "test": 7, "stride": 7, "seed": 42, "simulations": 100
}
```

### 结果核对

同一版本、同一文件 SHA256、同配置和随机种子，在相同运行环境重新执行。canonical 对加入代码 SHA 的报告及按明细类型排序、类型内逐条排列的记录计算 SHA256。JSON 按键排序、UTF-8、无额外空白，Decimal 为字符串。墙钟、任务 id 和执行环境在摘要外另存。测试脚本运行示例为 `PYTHONPATH=. python tests/check_history5.py "$BTC_HISTORY" 30 5m "$BTC_GIT_SHA" research-output`。复核指定证据应检出对应运行提交并使用原始快照，新下载的元数据和历史版本会改变校验值。

[引擎](BACKTEST_ENGINE.md) · [数据质量](DATA_QUALITY.md) · [成交与成本](EXECUTION_MODEL.md) · [绩效](PERFORMANCE_METRICS.md) · [验证](STRATEGY_VALIDATION.md) · [数据库](BACKTEST_DATABASE.md) · [限制](BACKTEST_LIMITATIONS.md) · [阶段证据](acceptance/PHASE_05.md)

第七阶段 AI 回测解释仅投影既有已完成结果，不替代本回测详情。区间／单位／规范归属见[指标对照矩阵](acceptance/PHASE_07_BACKTEST_MATRIX.md)。平均盈亏比、盈利因子、R 和净收益金额是不同指标；零交易不推断胜率。
