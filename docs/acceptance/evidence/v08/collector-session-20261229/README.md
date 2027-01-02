# 后端采集会话失效与并发专项 · 2026-12-29 JST

基线 `f9df83270ba0e9bdadddbd81588b553b6809e194`；同提交的[核心 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52501656201)和[AI 安全 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52501656253)成功。v16 真机独立历史与单次实时采集证据已分开记录，不属于本次运行代码。

## 独立发现（合成故障，不指称真机的原始故障原因）

1. socket_loop 捕获 ValueError/KeyError 等异常仅增加统计，连接仍可保持 connected；同根累计成交量回退、未来开盘时间、非法消息之后仍可能沿用此前有效状态。即便 recv 断线，原外层异常处理要等 transport context 的关闭握手之后才清除已就绪状态。
2. REST reconcile 先按 WS 形成中 K 线年龄选择补充、再写入，两者之间 WS 可写入更新帧，旧 REST 随后覆盖；旧连接发出的 REST 请求在新连接打开之后也可能补充新会话形成中数据。
3. 不是策略参数或历史核验问题。真实交易所异常的频率、持续稳定性与恢复时长仍需在线长测。

## 修改边界

- 收到本来就会拒绝的异常帧后退出当前连接；在 transport 关闭前标记 reconnecting，重置八周期 pending，再使用原有重连退避。明确不忽略异常。
- 同一既有 cache_lock 保护 forming 比对与赋值、会话 generation/reset、恢复 pending 与状态快照。REST 与 WS 网络读取、数据库保存与读取均不在此锁内。仅当 REST 请求的 generation 未发生变化才可写形成中的补充行，保留原 WS 年龄判断；独立已收盘历史正常持久化。新会话必须重新核对八周期。
- 没有延长任何超时、改变数据源或放宽资金/策略门槛。同一毫秒报价语义与上次修复保持原样。手机 WASM 源码提取 accept/status，已使用上一轮 Observation 的同名锁；不开放真实策略发布。
- 新实际 pytest 文件 `backend/tests/test_collector_session.py` 四个参数化传输故障和两项代际/线程竞争回归。错误帧可能导致更多安全重连；不以持续在线率为由忽略错误。

## 实际本机测试

本机缺少项目锁定 SQLAlchemy/pytest 包和 Android SDK。使用真实 Collector 类及原版解析函数，替换数据库、连接和测试依赖为明确的合成替身，执行新测试函数（非完整 pytest/真机），如下原始标准输出：

```
=== baseline ===
fault/volume: FAIL
fault/future: FAIL
fault/shape: FAIL
fault/disconnect: FAIL
forming/WS-REST: FAIL
forming/old-generation: FAIL
=== fixed ===
fault/volume: PASS
fault/future: PASS
fault/shape: PASS
fault/disconnect: PASS
forming/WS-REST: PASS
forming/old-generation: PASS
=== original recovery ===
fresh recovery 61 61
```

同源提取的原测试实际运行成功，所有输入为合成，不接触交易所、真实资金或用户数据：

- [独立异常恢复 61/61](fresh-recovery.json)，`check_fresh_recovery.py`
- [原准入 42/42](observation.json)，`live_check.check()`
- [原完整原始记录重放 133/133](recording.json)，`live_replay_check.check()`
- Python 编译检查通过，源文件来自按 Git blob SHA 独立核对的原分支代码，新增变更已保存。

完整 pytest、Pyodide/原生 Android 和本次 CI 另验；真实连续 120 分钟、实际生产稳定性、签名覆盖和完整真机业务均未关项。没有生产部署、交易账户、实盘下单、付费 OpenAI 或新增费用。PR 保持草稿。
