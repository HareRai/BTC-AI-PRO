# 手机策略链路：原引擎影子计算（模拟，未接入 APK）

2026-12-24 JST。复用前两轮传输准入及合约/资金费输入验证，从双次确认的八周期
合成 OHLCV 记录进入原版 Engine 的正式分支，而非事后把历史观察改标正式。
原指标、六类策略检测和独立 publication 校验实现均未修改。
正确模拟输入运行八周期完整分析，结果缺少有效结构或市场条件（0 候选），
明确观望；不因演示强行生成信号。市场参与度未接通的字段明确不可用。
即便未来影子计算产生候选，也只输出门控结果，不输出方向、价格、仓位或可执行单。

CPython 与 Pyodide 314.0.8 精确比较 9 个确定性用例：
完整数据的观望结论、未配置风险、报价过期、断线、合约缺失、
计算期间连接变化、报价过期、配置被撤销、K线版本突变。
最后四项均拒绝计算结果继续流转。
本次是隔离原算法端到端模拟输入测试，非真实行情验收、非真机或生产部署。
原始结果 `mobile-shadow-chain-host.json`。
影子计算的临时 capture 适配仅用于隔离单调用测试，不能加入后端调度器或并发使用。
未验证真实 Android 网络和并行处理、完整市场字段、SQLite 实际发布唯一性、
累计风险和恢复生命周期，也没有用户实际配置，因此仍不允许真实策略单。

复现：按 mobile-risk-inputs.md 生成包含 shadow_eval 的 risk-input-sources.json，
然后在隔离 Python 环境执行：
```bash
PYTHONPATH=/tmp/risk-input-check python tools/runtime-risk-proof/shadow_check.py > host.json
# Node 独立 Pyodide 测试目录复制 run_shadow.mjs、shadow_check.py、input_check.py、live_check.py。
node run_shadow.mjs /tmp/risk-input-sources.json host.json
```

费用 ¥0，真实 OpenAI 0，无实盘账户、交易、部署。原预览 APK 不变。
