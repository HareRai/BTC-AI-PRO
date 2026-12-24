# 手机实时策略的合约、费用与风险配置隔离验证

2026-12-24 JST。此目录不包含用户资金、账户或风险参数。所有配置测试均为
确定性模拟夹具；不作为实际风险配置的默认值。

在前一轮 42 项实时行情准入检查的基础上，复用原版
`app.strategy.config.contract/Profile` 及 `app.audit.check_fields`，
建立独立输入核验实验。要求同一会话、真实 HTTP 业务成功、合约规则精确匹配、
标记/指数价格有效、资金费率有限、结算时间未过、历史结算不来自未来。
资金费当前指示、过去实结算分别保留，未来费用未知；交易费用和滑点
仍必须由用户明确配置的模拟风险情景提供，不能冒充账户实际费用。
未配置风险参数或配置校验失败，拒绝策略。旧报价、旧会话和过期输入不能放行。
合约全列表只选择唯一 BTC-USDT 项。

CPython（现有开发环境）与 Pyodide 314.0.8 的 Pydantic 2.12.5/core 2.41.5
逐项比对 29 个模拟场景完全一致。3 项正确输入和展示契约，
26 项错误/缺失/过期等阻断。逐项原始结果见
`mobile-risk-inputs-host.json`，未来资金费仍为 null。
这不是用户的风险配置，也不产生策略单。后端原锁不变。

一次真实公开、独立、非同会话的主机探测：contracts、premiumIndex、
fundingRate 均 HTTP 200、业务码 0、原始字段检查通过。
时延分别 2820/1340/1286 ms。原始非敏感结果见
`mobile-risk-inputs-public.json`。这不是完整实时行情同会话验证，也不代表
安卓端已经接通这些接口。

## 复现

从前一轮 mobile-live-admission.md 得到 `/tmp/live-sources.json`。
```bash
python tools/runtime-risk-proof/prepare_inputs.py backend /tmp/live-sources.json /tmp/risk-input-sources.json
# 将 JSON 中的 path→source 写到独立临时目录 /tmp/risk-input-check。
# 使用现有后端 Pydantic 依赖环境：
PYTHONPATH=/tmp/risk-input-check python tools/runtime-risk-proof/input_check.py > host.json
# Node 的同一锁定 Pyodide 实验目录中复制 run_inputs.mjs、input_check.py、live_check.py。
node run_inputs.mjs /tmp/risk-input-sources.json host.json
# 可选真实公开单次探测，遇失败停止，不自动重试：
PYTHONPATH=/tmp/risk-input-check python tools/runtime-risk-proof/public_inputs_probe.py
```
未改安卓、后端运行时代码或策略/风控规则；未改依赖锁。
仍需正式手机传输、全市场快照和策略原始发布/累计风险/持久化/重启恢复验证。
真实 OpenAI 请求 0，新增费用 ¥0，无交易、无生产部署。
