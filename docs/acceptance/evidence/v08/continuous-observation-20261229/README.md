# 前台持续会话内部专项与长测失败归档 · 2026-12-29

基准：`b5430bedb0e4ee7a12eb80bc7f001a354cba285f`。旧真机 v16 的历史和单次实时准入采集结论不变。此增量协议尚未接入实际页面、完整发布事务或签名候选；不得称为可使用的持续策略版本。

## 真实网络长测（未通过）

- 基准的 [核心 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52504540959) 与 [AI 安全 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52504541009) 均已完成成功。
- [120 分钟真实 BingX 采集](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52504533852) 失败。原始 [Actions 归档](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52504533852/artifacts/18137267828) ZIP SHA256 `f82f95202f001cbaa85088210b98c7c6782fff1133bf326074200da7cd2ea2d2`，与服务端摘要一致。解包的唯一原始 JSONL 原样保存为 [soak-b5430be.jsonl](soak-b5430be.jsonl)，13194 字节，SHA256 `2f972019c5e90b1c07c952129309cfd83a280aa9d2b78c12e5c1c4a7299319ac`。
- 有效起点后 121 秒发生非预期重连（第 1 代进入第 2 代 recovering），原持续性断言失败。9/9 频道、8/8 周期曾通过，六类策略均调度（各三次），失败时暂停，正式策略单为 0。未完成 7200 秒、独立后置断线演练或最终验收。无该异常原始 WS 帧，不足以断定根因。本次独立主机采样不等同手机或生产验证，不与其他长测拼接。

## 新增离线专项

- Python 3、当地 Pydantic 2.13.4，生成原仓库纯策略与风险子集（23 个精确 blob 校验），`PYTHONPATH="$tmp/pure:tools/runtime-risk-proof" python tools/runtime-risk-proof/check_continuous_observation.py --strategy`：62/62；[原始结果](python-results.json)。全是明确标记的合成边界夹具，策略影子测试复用原六类逻辑，不是实际交易信号。
- Java 21 独立运行 RollingFrameBufferCheck：26/26；[原始结果](native-results.log)。不是 Android 原生编译或手机实测。
- JS worker 语法检查、使用 Python stub 的 VM 协议检查通过。真实 Node/Pyodide 联动测试已经纳入 Android 验证脚本，当前机器无完整 WASM/Android 工具链，不声称运行完成。
- 初次严格核验仍限制 95 秒，19 次顺序 REST 与双时钟证据；不把冻结结果标为当前。通过后同个连接的连续帧序号、25 秒 checkpoint 上限、2 秒交接、原时效、严格收盘双读及旧历史重叠一致性、原风险有效期继续约束；协议异常关闭并清空，正常收盘/风险过期则阻断直至重新验证。Java 原采集路径没有切换到持续模式。Worker 内置模式只能返回不发布的状态与影子家族数量，不返回/写入策略单、行情或私有设置。
- 剩余：可信原生调度/窗口续读和恢复、页面/生命周期、独立发布与持久事务、AI 解释、完整回归与 120 分钟真实长测、实际 APK 同签名覆盖升级与真机、四项生产保留条件。不得以本轮专项代替这些验收。
