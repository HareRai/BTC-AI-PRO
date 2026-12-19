# v0.1.0 开发接口

仅 GET。应用路由不需要也不接受交易凭据。FastAPI 的 /docs 与 /openapi.json 仅供开发。所有业务响应禁用缓存。时间字段是 Unix UTC 毫秒。

| 路径 | 成功结果 | 失败行为 |
| --- | --- | --- |
| /health | status 为 up，version 为 0.1.0 | 只表示进程可响应 |
| /ready | status 为 live，time 为最新有效交易所时间 | 503，含 detail |
| /api/v1/market/ticker | symbol 固定 BTC-USDT，source 固定 BingX，price 为最新成交价十进制字符串（USDT/BTC），time 为交易所时间，received 为服务端收到并校验数据的时间 | 503，不附过期报价 |

detail 为 starting（尚无首次结果）、unavailable（上游异常或校验未通过）、storage（数据库写入异常）、stale（旧快照超过 15 秒或时钟偏差超过容忍值）。客户端应隐藏价格并显示原因。未来时间最多容忍 5 秒，需同步设备时钟。最新成交价不代表标记价、指数价或可成交报价。

本地检查使用 curl -i http://127.0.0.1:8000/health ，再检查 /ready 和 /api/v1/market/ticker。Android 真机访问自有后端须使用受控 HTTPS 源站；手机上的 localhost 指向手机自身。
