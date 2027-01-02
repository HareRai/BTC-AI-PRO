# 断线价格隔离 · 2026-12-29 JST

基线 `f916ec003faf18a6e9ebde29ecf7ba9dbf7ad669`。追加四种已验证故障的检查：关闭握手开始前健康必须非 live 且旧 WS 价格必须 stale。修改前四项新增断言均失败；同一代码已撤销总体就绪，却仍保留报价接口的旧 live 标记。

修改仅在 Collector 的内存会话失效中，将当前旧 WS 价格完整复制并标为 cached。保留时间/价格原值和原水位，迟到的更旧 REST 不得覆盖；新接收的 WS 帧仍走原发布比较，独立已有 REST 来源不被错误当成 WS 作废。不改变超时、风控、历史或策略算法。

修改后，源代码与合成连接/数据库替身的测试标准输出：

```
fault/volume: PASS
fault/future: PASS
fault/shape: PASS
fault/disconnect: PASS
forming/WS-REST: PASS
forming/old-generation: PASS
```

四个故障场景补充在已模拟完成新会话其他条件的情况下，旧价不得使状态变 live，较旧 REST 不可回写，后续新接收 WS 才可恢复原状态。Python 编译成功；不是完整 pytest、Android 真机或真实网络测试。上一提交的 [后端和 Android CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52504003708) 在本次修改时后端已成功，ARM64 原生编译尚在进行；[AI CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52504003712) 成功。不同代码提交分别核查。

本次还增加一条只读、固定分支、公有仓库标准 CI runner 的 120 分钟隔离工作流。完全复用原既有真实行情长测和独立验证器，使用临时数据库、原公开接口、非个人合成风险配置，关闭 AI 付费调用；不启用任何生产资源。提交后触发一次，检查运行结束及保存的原始日志。失败不得补造或拼接样本。连续时长与真实网络可达性**待证实**。实际手机正式策略链路、正式签名、覆盖升级和生产发布仍未完成。
