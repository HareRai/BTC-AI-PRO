# 原生持续实时核验控制器接入（前台、非发布） · 2026-12-30

基准 `e4dc2cc28789910bc2dd99e24d392c5f4d2e3a0d` 的 [核心完整 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52509556816)（含 ARM64 原生调试编译及实际 WASM）和 [AI 安全 CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52509556836) 均已完成成功。该结论不是新提交或新手机验收。

## 接入范围

- 保持原独立历史及单次实时/时钟诊断路径。选定明确本地参考方案后才可启动新版开发分支的“持续实时分析核验（不发布）”入口。原 95 秒、九频道、八周期独立双读和完整 19 次 REST 严格准入不变；只有原独立 Worker 的确切初始回执才能激活同一原生连接的滚动模式。
- 真实原生 WS 的原始帧、有序增量、双时钟、原会话及精确水位核验；每个程序间请求/回执绑定运行号和连续序号，重复或乱序失败。原始 95 秒不延长。Worker 返回固定公开刷新需求及非发布状态，不传任何策略单、风险设置、点位。
- 公共 REST 续读由独立单线程执行，WS checkpoint 不等待 HTTP；从首次 19 次实际请求持续计入 95 秒滚动最多 19 次、双时钟至少 3500ms、上一响应后再读、原 HTTP 响应上限。接近收盘避免开启新对读，跨界/半对失败不重试、不混用；限流、额度、过期、取消直接阻断。Worker 再独立校验真实闭合与原风险数据，需要刷新时暂停决策。额外提前风险刷新只是调度，不改变原 TTL。
- 原策略同会话两阶段内部核验（每个确认分钟），需要新帧、历史及风险一致，最终计算后原生精确 ACK 再核。任何新帧或跨收盘撤销旧水位，未复核不显示候选状态。内容是非发布核验状态，不开放可执行策略或真实发布事务。前台离开、方案变化、主动停止、失效立即关闭连接并清除实时结果；等待旧 HTTP 线程结束才释放全进程采集所有权，不能并发启动新任务。尚未接通自动重连策略、持久事务/生命周期、完整可用策略界面。
- 新增严格线上长测失败摘要，保留原始日志与固定首因类别；不改变既有 7200 秒、单连接、9/9、8/8、六类原策略调度及独立恢复断言。该工作流重新执行后仍须查实际结果，不允许以失败摘要代替验收；无付费资源或交易账户。

## 本地验证

- [原策略与滚动协议 Python](python-results.json) 122/122（实际当地 Python/Pydantic + 从原后端打包的纯源码，合成夹具）；追加刷新需求顺序、提前风险 TTL、跨周期及刷新后状态断言。
- [原生调度及预算](controller-results.log) 14/14（纯 Java 21、实际 RollingFrameBuffer、假的时钟/HTTP/Worker）：初始19次计入、80次滑窗补读、限额、时钟、后台取消、长 HTTP 与持续帧并行、一次确认分钟两次核验、后续帧竞态、错误序号、失败及取消。
- [页面桥接](pane-results.log) 10/10（Node VM + Worker stub，不是实际 Chromium/Android）：一次性回执、序号、名单、错误发布信号、并发、隐私、超时、切换和显式配置。
- [原有原生及恢复回归全文](native-full-results.log) 脚本 exit 0，包含新增 14 检查及旧原生/原独立恢复/历史隔离（合成）。
- Android SDK/adb、完整 Pyodide 资源不在本地执行器；新提交真实 Node/Pyodide、Android 编译仍由 CI 验证。尚无新真实安卓模拟器、手机在线、120 分钟长测通过、正式签名或真正可覆盖 v16 的 APK。用户无需重复 v16 真机历史与单次采集。仍不能宣称持续正式实时策略已恢复。

### Mobile CI follow-up
The first full mobile CI run 52578174477 had 102/105 tests pass. Two assertions
still expected the original one-shot source expressions, and the reference-mode
assertion included the entirety of the newly appended independent rolling bridge.
The updated assertions check the explicit exclusion of rolling from one-shot
recovery and the bounded historical reference handler (which cannot start a rolling
worker), without modifying any admission threshold. In addition, rolling transport
diagnostics can now replace only the generic disconnect reason, not a distinct
REST/rate-limit/quota/worker failure. The entire local-closed-analysis test file
then passed 20/20 on Node 24 (raw log). Full CI is required again.
