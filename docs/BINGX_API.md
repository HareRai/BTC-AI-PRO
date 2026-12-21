# BingX 公开行情核验 · 2026-12-19 UTC

本阶段只读取 USDT 本位 BTC-USDT。查阅 [官方 REST 参考](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-market/api-reference.md)、[WebSocket 参考](https://github.com/BingX-API/api-ai-skills/blob/main/skills/references/websocket.md) 和 [限流 FAQ](https://bingx.com/en/support/articles/18616973128975)。接口可用性以测试时间和出口为边界。本环境没有使用交易凭据。未在 Railway 或安卓设备实测。

## 第一期公开 GET 矩阵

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

## 第一期历史抽样方法与结果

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

## 第二阶段复核

沿用上表官方域名、公开接口和固定合约。核查时间 2026-12-19 UTC。官方 [USDT 本位参考](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-market/api-reference.md) 列出下表保障窗口。实测能取到更早样本时也不能假设可永久取得。原生周线可用根数受上市时间和实际供应约束。

| 周期 | 文档窗口 | [二分抽样](acceptance/evidence/v02/rest.jsonl) 最早命中 UTC |
| --- | --- | --- |
| 1m | 360 日 | 2025-12-10 16:00 |
| 5m | 30 日 | 2026-11-04 12:45 |
| 15m | 90 日 | 2026-09-10 12:45 |
| 30m | 365 日 | 2025-03-29 13:00 |
| 1h | 730 日 | 2024-04-27 10:00 |
| 4h | 1095 日 | 2022-11-10 16:00 |
| 1d | 上市以来 | 2021-05-14 00:00 |
| 1w | 上市以来 | 2020-06-01 00:00 |

本次 app.audit 共 138 个请求，137 次 code=0（含正常空窗），1 次 100410 后退避恢复。字段检查及八周期分页最终无失败。独立 [v2/v3 对照和数据库复查](acceptance/evidence/v02/archive.jsonl) 中 v2 返回对象，v3 返回列表。两者在约 4 秒内相同，字段只有 symbol、openInterest、time。相同来源的一致数值不证明计量单位，原始样本只作审计。已禁用业务输出。

### 审核修复后的时间证据

复核仍使用 v3/quote/klines。官方 time 字段为开盘 UTC 毫秒，不能等同于收盘确认。requested、updated、end 和 quality 是项目本地字段，端到端证据见 [跨界实测](acceptance/evidence/v02-fix/close.jsonl)。本期不推断交易所永久最终性。

### 常驻采集

沿用一期 WS 地址。按 [官方 WS 说明](https://github.com/BingX-API/api-ai-skills/blob/main/skills/references/websocket.md) 和实际帧，发送 reqType=sub、id 与 dataType 同值，订阅 BTC-USDT@trade 和 BTC-USDT@kline_ 后接八个周期。检查 code=0 与对应 id 后才消费该通道。二进制 GZIP 限制解压为 1 MiB。收到 Ping 回复 Pong，约 25 秒无心跳或约 20 秒未收齐订阅确认则重连。

trade 读取 s、p、q、T、t，按最近 2048 个成交 ID 去重，旧时间不能回滚有效价格。K 线帧以顶层 s 和通道确定合约与周期，data 中 T、o、h、l、c、v 解析为当前线。相同 OHLCV 可更新接收时间，不新增归档行。无推送时通过串行 REST 拉取，轮询和 TTL 见 [行情结构](MARKET_DATA.md)。重连检查 K 线连续性，不承诺恢复每笔成交。仅部署时自行确定地区和共享 IP 预算，无需账户、签名或 API Key。

## 第三阶段分析字段

复核上述官方 REST 参考。V3 K线 volume 为基础资产数量，V2 trades 的 qty 为 BTC，isBuyerMaker 严格布尔，真为卖方主动，假为买方主动。仅对最近成交样本求主动买量减主动卖量，不累积、不用蜡烛颜色推断。方向字段不可用则禁用。depth 两侧数量和 B、A 推导 (B−A)/(B+A)，仅是短期挂单参考。当前 lastFundingRate 与之前最多10个已结算 fundingRate 比较，至少5个且总体标准差非零时算 z。字段非实时或异常跳过，历史分析不使用这些快照。官方 openInterest 文字说明与前期单位疑点仍缺独立一致性证据，持续禁用。

## 第五阶段历史采集

仅从已验证的 swap 公开 klines 和 fundingRate 取 BTC-USDT。下载器采用 UTC 整日截止，按 startTime、endTime 和 limit 逆向取页，K 线页重叠一个时间点检查修订。1m 每页最多 1440 条，资金费最多 500 条，其余最多 1000 条。共用 Market 请求间隔、错误和退避逻辑，1m 每次另等 4.5 秒。外层临时故障追加 30、60、90 秒等待。接口限流或历史窗口可能导致提前结束。保留 unavailable、分页时刻与实收行数。

5m、15m 原生近期窗口用于对照。逐桶以连续完整 1m 合成更早序列。其他高周期同时提供更长的原生预热。K 线价格不是历史标记价格，资金费只取已返回的历史结算，不用最新预测。测试区间、重复和缺失以[实际证据](acceptance/PHASE_05.md)为准。

## 第六阶段复核

2026-12-21 复查 BingX 官方[合约 REST](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-market/api-reference.md) 和 [WS](https://github.com/BingX-API/api-ai-skills/blob/main/skills/references/websocket.md)。仅复用原公开订阅与限速器。K 线仍取 v3，费率用小数，v2 持仓量虽标为基础资产，旧样本的量级与独立单位证据仍未核实，业务路径继续禁用。不用成交价替代指数或标记价。

[两小时记录](acceptance/evidence/v06/verified.json)给出计时段增量。统计 REST 调度、失败尝试和限流分别计数，不能把它们相加作为上游请求总数。断线演练单列。
