# v0.2.0 只读接口

服务只提供公共 BTC-USDT 永续行情。手机用 HTTPS，服务端禁用 HTTP 响应缓存。时间均为 UTC Unix 毫秒。以下为 GET，未开放写入，不需要交易所身份信息。交互文档位于 /docs。

| 路径 | 含义 |
| --- | --- |
| /health | status=up、version=0.2.0，只检查进程 |
| /ready | 最新成交有效时返回 status=live、time，未就绪或过期返回 HTTP 503 |
| /api/v1/market/ticker | 兼容一期 symbol、source=BingX、price 正十进制字符串、time 成交时间、received 接收时间。超过 15 秒或未来超 5 秒拒绝返回 |

其余路径统一加前缀 /api/v1/market。周期 interval 必填，可取 1m、5m、15m、30m、1h、4h、1d、1w。

| 路径 | 内容 |
| --- | --- |
| /overview | symbol、quality、price、ticker（24h）、premiumIndex（标记价、指数价和费率）、interest |
| /quality | state、valid、connection、asOf、lastPing、session、subscriptions、pending、disputedIntervals（重启后仍从数据库读取）、errors、stats。成交可用不代表八周期已核验 |
| /klines?interval=1m&limit=120 | history 升序、forming、gaps、next、quality。limit 为 1–500，默认 120。下页传 before=上一页 next，排除该开盘时间，范围 1500000000000–9000000000000。按物理页翻页，next=null 时结束，即使 history 为空也应检查 next。历史页不带当前线 |
| /latest?interval=1h | 最近两个物理位置中可用的 closed、当前 forming 或 null、quality |
| /coverage?interval=1w | 本地归档 count、continuous、gaps 半开区间。无记录返回空数组，不能证明交易所无数据 |
| /funding?limit=10 | current 同 premiumIndex，history 最近已下载结算记录按时间倒序，limit 为 1–100，historical=true。未回填全部历史 |
| /open-interest | data 和 unit 为 null，state=unavailable 并有中文 reason |
| /depth | 当前 REST 档位快照，最多请求 10 档，不维护逐笔增量 |
| /trades | 最近 REST 成交列表，最多请求 10 条，不作逐笔历史 |

### 归档确认与争议

- /coverage 的顶层 count、continuous、gaps 只计入有确认依据且无争议的数据。physical 含物理库存的同名三字段。disputed、pending 各列出对应开盘毫秒。usable 仅对有有效行且无缺口的所查范围为 true。
- /klines 和 /latest 的 window 包含当前物理页的上述报告，并在顶层同步给出 disputed。history 和 closed 均只含正常行。若整页被隔离，可能返回 200、空历史、非空 disputed 和 usable=false。请求更早历史需使用 next，不能用有效行数推断。
- 新增 requested 为发起毫秒，updated 为接收毫秒。已确认行必须满足 end ≤ requested ≤ updated。不要将旧缓存拼入争议窗口。详见 [质量规则](MARKET_DATA.md)。

有值的快照包含 name、source、time、received、state、cached、data、reason。价格的 WS 与 REST 来源见 overview。缺失时 data=null 并给出原因。业务异常采用 HTTP 状态和 detail，参数错误返回 422，服务未就绪返回 503。可降级的单项故障保留 200 及状态字段，不能仅凭 HTTP 200 认定有效。详见 [字段说明](MARKET_DATA.md)。

本机示例

```bash
curl -i http://127.0.0.1:8000/ready
curl 'http://127.0.0.1:8000/api/v1/market/klines?interval=15m&limit=50'
```
