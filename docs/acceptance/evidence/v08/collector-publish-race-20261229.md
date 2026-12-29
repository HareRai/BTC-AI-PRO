# 后端报价写入竞态专项 · 2026-12-29 JST

基线 `3553605192170bbf0d52e67a1579d98dc48d07f1`，前台直连修复与 v16 真机历史、单次实时采集证据已独立记录。以下为**合成并发测试**，不是实时行情。

## 缺陷

`Collector.publish` 的缓存时间判断和赋值分开执行。WS 接收和 REST 调度是两个独立线程。旧时间报价先通过比较、在生成记录的 `now()` 处切换线程，新时间报价完成写入，旧线程恢复时仍可覆盖新报价，两个方向均复现。

## 修改

- 专用 `cache_lock` 仅保护内存报价比较、记录完整赋值、错误清除、通知更新；不包围网络或 SQLite 操作，保持原比较条件（包含同毫秒行为）、时间/后端业务与策略门槛不变。
- Android 同源重放从 Collector 提取 publish 方法；`Observation` 初始化同一把锁，不修改历史独立准入或实时重放条件。
- 新增 `backend/tests/test_collector_publication.py`：双线程受控事件，REST→WS 与 WS→REST 两个参数场景，验证最新交易所时间、源和值保留并拒绝之后的旧报价。使用模拟引擎，不访问 BingX 或 SQLite。
- 不改变单线程 REST 快照持久化方案。仅证明本缺陷的内存仲裁，不能认为所有共享采集状态、断线恢复或上游累计量异常已修复。

## 实际本机原始输出（提取完整 publish/item 方法，Python 标准库隔离，线程交错合成输入）

修改前：

```
REST->WS: newer completed during old pause=True; final timestamp=99999; data={'price': '100'}; source=BingX REST
FAIL: newer exchange timestamp was lost
WS->REST: newer completed during old pause=True; final timestamp=99999; data={'price': '100'}; source=BingX WS
FAIL: newer exchange timestamp was lost
```

修改后：

```
REST->WS: newer completed during old pause=False; final timestamp=100000; data={'price': '101'}; source=BingX WS
PASS: monotonic timestamp and stale rejection
WS->REST: newer completed during old pause=False; final timestamp=100000; data={'price': '101'}; source=BingX REST
PASS: monotonic timestamp and stale rejection
```

`python -m py_compile` 对 Collector、Observation 和新增测试成功（exit 0）。本地无项目锁定 SQLAlchemy/pytest 依赖及 Android SDK；上述运行使用真实方法 AST，不是完整后端 pytest 或 Pyodide/Android 运行。新增正式集成回归及全量 CI 尚待结果，未产出新同签名 APK，原 v16 真机记录仍仅对应原 APK。未新增服务费用或生产授权。
