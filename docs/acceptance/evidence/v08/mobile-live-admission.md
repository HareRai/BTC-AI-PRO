# 手机策略实时准入：隔离验证（未接入 APK）

2026-12-24 JST，基准预览提交 874185845f2246afd85023f339fa8bbee8c078ee。
用户在 04:55:27 的真机截图中确认修订版八周期读取一次成功：
7 个周期各 499 根，1w 342 根，合计 3835；原生实时跳价此前已确认。
该截图为用户反馈，不是自动化日志。收盘条件观察显示关键周期冲突，
真实策略单发布仍关闭。

本次在 `tools/runtime-risk-proof` 新建隔离验证，不更改应用或后端运行时代码、
策略公式、风险阈值、依赖锁或原生报价显示链路。由原版 Collector 的
accept/publish/item/status/age、原版 stream.decode 与既有双次 REST 收盘核验
构造实时准入适配实验，输出只允许行情证据，不允许策略单。
调用方须串行提交真实网络事件并负责连接生命周期、限流及退避；该实验未接入 Android。
它不接收外部传入的 readiness 标志。未验证 APK 中的传输及可靠设备时钟。

- 同一会话必须收到逐笔成交和八周期 WS 订阅 ACK、心跳、实时未收盘 WS 更新，
  并逐周期双次独立核对、确认最新收盘历史。
- 采用原策略 freshness（10 秒，未来报价拒绝）；原行情端显示的 15 秒保护不变。
- 断开、限流、非法消息、过期心跳、旧会话回调不能将旧观察伪装为当前有效行情。
- 交易对限定 BTC-USDT；仍不包含完整生产快照、合约/资金费核验、真实风险配置、
  原数据库发布和生命周期持久化；因此不能开启真实策略发布。

## 本次证据

完整确定性模拟传输检查：CPython 与固定 Pyodide 314.0.8 / Node
运行同一组 42 个场景，结果完全一致：正确准入及快照深拷贝 2 个、
错误或缺失证据拒绝 40 个。逐条结果见相邻 `mobile-live-admission-host.json`。
这些是模拟输入，不是交易所行情、手机真机或真实策略单。

初版原型一次云端真实公开网络探测：已接到 530 个 WS 帧，4 次 REST 读取，
2 周期成功双次核验；随后 REST 业务码非零，安全停止（未保存具体业务码数值），
没有完整实时准入。未自动重试、未声称真实链路通过。
随后补充了消息大小、压缩截断、心跳及 ACK 截止的确定性检查。
因此初版探测不能替代最新版真实集成；不要求用户重新测试已通过的报价与收盘观察。

命令（根目录，准备源文件后）：
```bash
python tools/android-runtime-lab/pack.py backend /tmp/risk-subset.json
python tools/runtime-risk-proof/prepare_live.py backend /tmp/risk-subset.json /tmp/live-sources.json
# 将 live-sources.json 的 path → source 字典写入新的隔离目录。
PYTHONPATH=/tmp/live-observation-check python tools/runtime-risk-proof/live_check.py
# Node 的独立实验目录安装锁定 pyodide@314.0.8，
# 复制 run_live.mjs 与 live_check.py，再传入源文件和上述 host 结果 JSON。
node run_live.mjs /tmp/live-sources.json host.json
# 真实探测仅一次，需现有后端 websockets 依赖，隔离执行，无密钥。
PYTHONPATH=/tmp/live-observation-check python tools/runtime-risk-proof/live_public_probe.py
```

新增费用 ¥0；真实 OpenAI 调用 0；没有下单或生产部署。
