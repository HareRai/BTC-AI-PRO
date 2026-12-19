# BingX 公开行情核验 · 2026-12-19 UTC

本阶段只读取 USDT 本位 BTC-USDT。查阅 [官方 REST 参考](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-market/api-reference.md)、[WebSocket 参考](https://github.com/BingX-API/api-ai-skills/blob/main/skills/references/websocket.md) 和 [限流 FAQ](https://bingx.com/en/support/articles/18616973128975)。接口可用性以测试时间和出口为边界。本环境没有使用交易凭据。未在 Railway 或安卓设备实测。

## 公开 GET 矩阵

固定前缀 https://open-api.bingx.com/openApi/swap/ ，统一追加 symbol=BTC-USDT。查看 [请求时间、字段、样本、业务码、耗时](acceptance/evidence/rest.jsonl)。时间戳为 UTC 毫秒，数量和价格保留原始字符串。depth、trades 和 fundingRate 使用 limit=5。无 symbol 的返回按固定请求上下文核对。应用只消费 price，其他接口仅作连通性和字段验证。

| 路径 | 核验内容 | 本轮观察 |
| --- | --- | --- |
| v2/quote/contracts | asset、currency、status、pricePrecision、quantityPrecision、tradeMinQuantity、tradeMinUSDT | BTC、USDT、状态 1，价格 1 位、数量 4 位；最小数量 0.0001 BTC，最小金额 2 USDT，仅本次样本 |
| v2/quote/price | price、time | 最新成交价 USDT/BTC；价格必须为正且时效合法 |
| v2/quote/ticker | lastPrice、highPrice、lowPrice、priceChangePercent、volume、quoteVolume | 价格范围、百分比、基础资产量和 USDT 成交额分开 |
| v2/quote/premiumIndex | markPrice、indexPrice、lastFundingRate、nextFundingTime、fundingIntervalHours | 价格分别校验，费率为比例；周期为响应样本，不固定为 8 小时 |
| v2/quote/fundingRate | fundingTime、fundingRate、symbol | 历史结算时间及费率，不等同预测费率 |
| v2/quote/openInterest | openInterest、time | 字段可取，数量单位存疑，见下 |
| v2/quote/depth | T、bids、asks | 逐档价格、正数量、买降卖升、最优买低于最优卖 |
| v2/quote/trades | price、qty、time、fillId | 最近成交，查询时核验价格、数量与时间 |
| v3/quote/klines | time、open、high、low、close、volume | 八周期均完成跨页检查，时间为开盘时间 |

官方表把 openInterest 描述为基础资产。实测 07:48:43 UTC 原始值为 1125260768.5；另一时点 v2/v3 返回的数量级一致，但均无独立单位字段。不能凭数量级认定是 BTC、张数或 USDT，也不擅自除以价格。后续须同一时点核对官方界面或取得明确的合约单位定义再启用。当前不展示、不换算、不用于策略。订单簿和持仓历史完整序列未验证。

## 历史抽样方法与结果

按 UTC 周一对齐周线，其他周期按 Unix 时间对齐。最近两页保留一根相同已收盘样本，按时间升序去重并验证相邻间隔、正价格、OHLC 关系、非负成交量。相同时间而内容不同直接报错。按开盘时间加周期与当前 UTC 比较，标记是否收盘；这是时间推断，不代表交易所最终修订确认。最新页和历史页阈值不同。

| 周期 | 两页去重后根数 | [单页请求 / 实得](acceptance/evidence/page-size.jsonl) | 已收盘 | 二分探测最早命中时间 UTC |
| --- | ---: | ---: | ---: | --- |
| 1m | 13 | 1440 / 1440 | 1439 | 2025-12-10 16:00 |
| 5m | 13 | 1000 / 1000 | 999 | 2026-11-04 07:50 |
| 15m | 13 | 1000 / 1000 | 999 | 2026-09-10 08:00 |
| 30m | 13 | 1000 / 1000 | 999 | 2025-03-29 08:00 |
| 1h | 13 | 1000 / 1000 | 999 | 2024-04-27 10:00 |
| 4h | 13 | 1000 / 1000 | 999 | 2022-11-10 08:00 |
| 1d | 13 | 1000 / 1000 | 999 | 2021-05-14 00:00 |
| 1w | 215 | 1000 / 342 | 341 | 2020-06-01 00:00 |

单页取样均含一根未收盘线。二分探测查询两个周期宽的窗口，以 2018 年初为搜索下界，依赖可用性大致单调的假设。表中时间只代表本轮命中样本，不能替代逐页归档、最早上市时间或连续历史证明。空数组收窄探测范围；空值、缺字段、限流和时间越界一律失败。各周期历史长度不同，后续回测必须按实际公共数据和预热长度裁剪。

## 限流与失败记录

初轮触发 11 次 100410，1h 历史探测重试耗尽，见 [初轮摘录](acceptance/evidence/initial-limits.jsonl)。调慢后曾将空数组与缺字段归到同一错误，导致边界探测中止，现已区分并加入测试。最终一轮间隔至少 2.5 秒，136 次 REST 请求均返回 HTTP 200、业务码 0，包含边界探测的正常空数组。另一次大页测试独立执行。单进程锁只限制本客户端，不能保证共享 IP 总额。超时、429、100410 与上游服务错误采用有上限的指数退避和抖动；读取秒数形式 Retry-After，418 触发长冷却。禁止为验证限流而攻击性压测。

## 独立探测命令

在 backend 激活环境后按需依次执行。只写标准输出，保存证据前检查隐私，不在普通 PR 自动运行。WS 地址 wss://open-api-swap.bingx.com/swap-market ，仅订阅 BTC-USDT@trade。每个 trade 计一次消息帧，同一帧可含多笔成交。gzip 解压后遇 Ping 回复 Pong。subscribed 日志先于本次 ack 加一，累计值以 end 为准。

```bash
python -m app.audit
PYTHONPATH=. python tests/check_large_pages.py
python -m app.stream 1805
python -m app.stream 65 3
PYTHONPATH=. python tests/check_interruption.py
```

最后两项分别为三次正常关闭后重订阅及人为中断本测试 socket 一次。后者预期出现一条连接异常，随后必须重新收到有效消息。所有探测均独立于 UI 和后端价格轮询。服务中断期间不推测成交或恢复历史状态。
