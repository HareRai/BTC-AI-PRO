# BTC AI Pro API · v0.6.0

外部行情仅取 BingX BTC-USDT 永续公开数据。手机用 HTTPS，服务端禁用 HTTP 响应缓存。时间均为 UTC Unix 毫秒。公共行情与分析均为 GET；另有受保护的个人风险配置、本地历史研究与监控接口。无需交易所身份信息。交互文档位于 /docs。

| 路径 | 含义 |
| --- | --- |
| /health | status=up、version=0.6.0，只检查进程 |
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

## 第三阶段只读分析

统一前缀 /api/v1/analysis。示例 GET /api/v1/analysis/frame?interval=4h。复现时将同一响应的 as_of 以 UTC 毫秒附加到该查询。不得将当前未收盘行情用于校准历史结果。

| GET 路径 | 参数与响应 |
|---|---|
| /config | 算法、配置版本、参数、初始权重 |
| /health | 实时准入、缺失周期、采集质量和缓存指标 |
| /multi | 可选 as_of。frames、各周期结束时间、各组方向、有效权重、冲突、区域重叠、摘要及实时独立参与度 |
| /frame | 必需 interval，可选 as_of。单周期完整分析 |
| /indicators、/structure、/zones、/divergences、/regime | 同上，保留公共元数据和对应主题字段 |
| /chart | 同上，仅有效时带末500根以内逐根指标 series，time 为开盘毫秒 |

interval 仅限 1m、5m、15m、30m、1h、4h、1d、1w。as_of 最多回看30天，不可晚于服务器当前时间。每周期最多读取640根。时点接口以 analysis_time=as_of 表达分析基准，available_at 为窗口内最晚观察时间，latest_confirmed_candle_time 为确认结束边界。freshness 为实时状态或历史标识，preview 固定 false。algorithm_version 和 config_version 供复核。input_hash 用于输入追溯。

HTTP 422 参数无效，503 无采集器，沿用 FastAPI detail（参数验证可为数组）。HTTP 200 仍须检查 analysis_validity。无效响应中的方向不可用于判断，部分数值为 null 时查 unavailable_fields。配置接口不携带行情。历史查询限制见 [质量说明](DATA_QUALITY.md)。

### PR #5 修订

- /multi 新增 raw_score、critical_conflict、conflict_pairs 与 countertrend_periods。关键周期冲突时 trend_score 为空。analysis_validity 仅表示输入合格，不代表方向一致。
- /structure 及 /frame 的 market_structure 下提供 liquidity_references、supply_demand、fibonacci。区域字段、事件及失效规则见 [结构说明](MARKET_STRUCTURE.md)。
- /chart 有效响应中 candles 与 series 等长同序，candles 为 time 及完整 OHLCV。data_version 是当前周期及日、周三个去重窗口中有序状态和原始载荷的 SHA256，包含品种、时间、修订及请求/接收证据。/api/v1/market/latest 与 /api/v1/market/klines 在同一 SQLite 读事务内计算当前版本并返回页面。摘要涵盖图表未显示的预热根，不等于仅对可见 K 线取哈希。历史分析不能和实时页面混用。

## 第四阶段策略接口

前缀 `/api/v1/strategies`。仅公开行情分析，不存在下单或成交回报接口。所有策略响应为 JSON，包含 version、risk_version、time（UTC 毫秒）与 config_version；十进制金额、费率及精确数量以字符串序列化。公共 config/health 不含用户配置。其余路径均需专用 HTTPS 服务的 Authorization Bearer 设备凭据，64 位小写十六进制字符串；服务器只从环境变量验证对应 SHA256 摘要。不是交易所 API key。

| 方法与路径 | 用途 |
| --- | --- |
| GET /config | 策略名称、规则、合约确认状态；execution=false |
| GET /health | 最近观察时间、调度线程、合约是否核查 |
| POST /preflight | 校验风险配置，返回计算预算，不改变当前配置 |
| POST /profile | 确认风险配置，仅服务内存保存当前参数，变更会使旧有效策略失效 |
| POST /sizing | 对当前候选执行纯预估；不创建快照，不视作成交 |
| POST /clear | 停用风险配置并使当前有效策略失效 |
| GET /current | ready、configured、方向、候选、拒绝原因、当前有效快照；未就绪时 active 为空 |
| GET /history?before=…&limit=10 | 历史快照按信号时间倒序。before 排他，limit 1–30，使用响应 cursor 翻页 |
| GET /history/{key} | 64 位十六进制快照 ID 的详情及最近 100 个状态事件 |

`preflight/profile/sizing` 接受 capital、risk、cap、notional、leverage、min_rr、fee、slip、funding、max_rank（十进制，所有百分比字段为百分数点）、max_active、minutes、shares（三个正整数且合计 100）、enabled（策略名称列表）。不接受交易、仓位实际持有情况或任意策略价格。配置、快照、事件及历史均仅供个人服务。禁止在文档、日志或公开仓库使用真实私人配置。

私有授权失败 403，配置不合法 422（请求体超过 4096 字节为 413），预估时行情未就绪 409，找不到快照 404，限流 429，服务未启动 503。策略接口当前进程共享 120 请求/分钟配额；正式部署还需反向代理访问控制、限流与日志脱敏。

快照中的 price、market_time 记录发布前报价；plan 是数学参考区间、止损及三个目标；risk 包含净成本与分批参考数量；score 是规则质量分而非盈利概率。snapshot 不随事件修改。响应 state/updated/note 表示最新行情观察，并不表示成交。监控中断、多阈值命中或不能确定顺序时禁止把触价解释为盈利。

### 第四阶段持续有效性与拒绝原因

`GET /current` 只在行情水位、分钟窗口、规则、风险设置和连接会话完成同一轮核验后返回可用计划。失效计划从 `active` 移除，历史详情仍能查看原始 `snapshot`、最新状态及追加的事件。快照的 `basis.version` 指明持续规则版本，按策略还可包含原始边界、突破时点或背离引用。安卓有效列表与图层排除终止记录，复制前重新查询当前接口。

`blocks` 中的发布拒绝项带有 `stage`、`code`、`field`、`blocking`，例如编号不一致时返回以下对象。原有 `reasons` 保留，拒绝不会创建正式快照。

```json
{"stage":"publication","code":"field_mismatch","field":"id","blocking":true}
```

## 第五阶段历史研究

前缀 `/api/v1/backtests`，所有操作均要求与策略接口相同的专用设备认证。应用内只连接配置的 HTTPS 源。共享私有接口限流 120 次/分钟，POST 上限 16384 字节。普通响应携带 version=0.5.0 与 UTC 毫秒 time。OpenAPI 位于 /openapi.json。这里只能创建和管理本地模拟任务。

| 方法 | 相对路径 | 作用 |
| --- | --- | --- |
| GET | /capabilities | 周期、策略、状态、队列上限、快照截止及请求天数。configured 只说明配置可读取 |
| POST | 空 | 提交 Study。返回 id，相同待执行或在途配置复用编号 |
| GET | 空 | 近期任务 items。limit 1–100，默认 20，offset 从 0 开始 |
| GET | /{id} 或 /{id}/progress | run 包含版本、配置、状态、时间、进度、错误和结果校验值 |
| POST | /{id}/cancel、/{id}/rerun | 终止未完成任务或按旧配置在当前版本重新排队 |
| POST | /{id}/delete?confirm={id} | 仅允许确认删除终态任务及其明细 |
| GET | /{id}/metrics、costs、validation、report | 返回 id、checksum、data。路径最后一段选内容 |
| GET | /{id}/trades、orders、events、equity、drawdown | 明细按序号排序，drawdown 在权益点内。limit 1–500、offset、desc、name 和 side=1 或 -1。策略及方向筛选用于交易或订单 |
| GET | /{id}/export?format=json | 完整报告 json、可读 md、交易 csv 或执行事件 incidents（CSV）。下载响应带文件名 |
| POST | /compare | ids 为 2–12 个不同已完成任务，sort 支持 max_drawdown、total_return、sharpe、profit_factor、avg_r、trades、holdout、robustness |

Study 必填 start、end、profile。UTC 分钟边界，左含右不含，最多 730 天。profile 结构同第四阶段，单独提交，不读取或修改当前实盘外的策略设置。leverage 限 1–5，百分数按百分数数值输入。cadence 取八周期之一，默认 5m，执行分辨率保持 1m。order 为 auto/market/limit/trigger，slip_model 为 percent/bps/fixed/volatility，slip_size 空时取 profile.slip 的数值。maker、participation、delay、margin、utilization、drawdown、daily、streak、cooldown 分别控制成本和账户约束。funding 取 historical 或 scenario，后者每八小时以 scenario_rate 百分数结算。

research 默认启用独立账户和验证。split 可给两个 UTC 切分点，train/test/stride 以天为单位，expanding 控制扩展窗。parameter 与 grid 控制单轴试验，seed、simulations 控制重采样。完整示例见 [部署与重现](BACKTESTING.md)。

403 认证失败，404 编号不存在，409 未配置、未完成、状态不符、提交队列满或比较范围不一致，413 过大，422 参数错误，429 限流，503 依赖服务不可用。异步历史缺口、超时、版本变化等通过 run.state 及 error 返回。失败、取消和中断不提供部分报告。

### minute-3 执行证据

报告 incidents 按 seq 保留歧义、无流动性拒绝和持仓延后事件。可通过 key 对照订单与交易 ID，at 是核验时点。/{id}/export?format=incidents 导出同一集合，含未产生成交的撤单竞争。旧版报告没有这一字段，单独导出事件返回 409。订单可含 estimated_qty、entry_phase、checked_at、last_rejection 和 ambiguity。交易详情及 CSV 增加 entry_minute、entry_phase、ambiguities（CSV 内为 JSON）和 deferred_exits。字段语义见[成交模型](EXECUTION_MODEL.md)。

## 第六阶段私有监控

前缀 `/api/v1/monitor`。所有 GET 和 POST 复用策略设备 Bearer 验证。与既有私有接口共享每进程 120 次/分钟，POST JSON ≤ 4096 字节，路由等待上限 8 秒。超时应先读取结果，不能假定写事务已取消。成功响应含 version=0.6.0、time、source、observed 和 freshness，均指查询时服务状态。历史条目以各自的 at、sent、expires 或 close 为准。原策略与回测协议仍分别为 0.4.0 和 0.5.0。

| GET | 参数、结果 |
| --- | --- |
| /status | 两项任务、配置、通知偏好、最近分析和计划、最新信号、风险及最新预警、未读数、队列积压、近 30 秒至多 32 条未读消息 |
| /metrics | 运行汇总、策略计数、采集器及行情样本、队列、CPU 时间和 RSS 峰值 |
| /runs、/signals、/risks | 最新在前。limit=1 获取最新。signals 可按 ticket 过滤，risks 支持 active=true |
| /rules、/hits | 未删除提醒、历史触发。hits 可按 rule 过滤 |
| /messages、/queue、/attempts | 站内信、任务与发送记录。messages 可按 category 过滤，带已读和投递明细 |
| /tickets/list | 与策略历史结构兼容。side=1 或 -1、state、grade、active、since 含起点、before 排除终点，按信号毫秒倒序，limit 1–30。详情和事件仍用 /api/v1/strategies/history/{key} |

除 status、metrics 和 tickets/list 外，使用 items、cursor、limit（默认 20，1–50）和 before（传上页 cursor，排他）。id 按数字游标定位单条，包括 signals 的 seq 和 rules 的 rowid。业务信号和提醒仍有单独的不可变字符串 id。所有时间均为 UTC 毫秒。错误包括 403 未授权、404 不存在、413 过长、422 类型或版本不符、429 限流、503 存储或超时。

| POST | JSON 请求 |
| --- | --- |
| /start、/resume、/pause、/read-all | 空对象 |
| /config | 更新 running、seconds 2–8、timeout 2–10、retention_days 0–3650、signal_cooldown 0–86400 的子集 |
| /preferences | [通知偏好](NOTIFICATIONS.md)子集，未传字段保留 |
| /archive | id 为 64 位小写十六进制策略编号 |
| /create、/edit | 32 位小写十六进制 id 和 rule，编辑另带当前 revision。相同创建请求幂等 |
| /toggle、/remove | 前者传 id、revision 和布尔 enabled，后者只传 id，触发历史保留 |
| /read、/test | 前者传数值消息 id，后者传新 32 位小写十六进制请求 id。测试仅排入固定站内消息 |

示例为提醒配置，发到 /create。rule 中的数值阈值用十进制字符串。详见[提醒规则](ALERTS.md)。

```json
{"id":"00000000000000000000000000000001","rule":{"name":"观察上穿","mode":"up","target":"50000","source":"price","repeat":false,"window":300,"cooldown":300,"expires":null,"enabled":true}}
```

设备推送注册、注销及向外部地址发送均未开放。使用者更换设备时轮换专用凭据，不可多人共用。

## 第七阶段只读分析与可选解释

前缀 `/api/v1/ai`。与策略等私有接口共用设备 Bearer 和限流；POST ≤4096 字节。响应带 `version=0.7.0` 与 UTC 毫秒 `time`。不接受客户端 API Key、模型、URL、正文或风险/策略参数。

安卓发送 `POST /reports` 时可附 `request_id`（64 位小写十六进制、设备生成的不透明标识），发送前先在对应配对设备的安全存储保存。使用相同的请求标识和快照只返回既有任务；请求标识若已绑定另一快照返回 409。配对凭据有效时可调用 `GET /jobs/by-request/{request_id}`，返回 `{job: null}`（尚未接受或绑定不可用）或普通任务对象。该查询始终只读，不触发模型，不会重提任务，也不使已过期的报告重新有效。映射与配对凭据绑定，随任务留存清理。取消、详情与历史仍按现有私有接口访问。旧客户端可以不发 `request_id`，适用原有行为。

| 方法 | 路径 | 响应 |
| --- | --- | --- |
| GET | /status | Provider、模型/可用性、关闭/预算原因、缓存有效期、真实与模拟用量 |
| GET | /local?backtest_id=（可选） | 基于现有行情和可选已完成历史研究的 `report` |
| POST | /reports | `snapshot_id` 与可选 `request_id`，返回 `job`；预算/安全门槛失败返回本地降级结果 |
| GET | /jobs/by-request/{request_id} | 查询受理映射，不调度任何模型 |
| GET | /jobs/{id} | 作业状态、报告 ID（如有）、原因 |
| POST | /jobs/{id}/cancel | 对在途作业取消本地展示；可能已计费的请求不声称免单 |
| GET | /reports | `limit` 1–30；可选排他游标 `before`；返回 `items`、`next` |
| GET | /reports/{id}?current=true（可选） | `report`；对当前阅读重查保护状态，有变化时标记过期 |

403 凭据无效，404 资源不存在，409 数据不可用，413 请求过大，422 输入不符，429 限流，503 存储或本地生成繁忙。普通用户不获得付费授权，也不执行交易。见[报告契约](AI_REPORT_SCHEMA.md)。

#### 回测验证结果的分段统计

`GET /api/v1/backtests/{key}/validation` 的新研究结果中，`table.{train,validation,holdout}` 在原有起止、收益、交易数及回撤之外提供 `wins`、`win_rate`（0–1，零成交为 null）。`walk` 的测试窗口包含对应的 `wins`、`win_rate` 和 `drawdown`，顶层 `walk_wins` 与 `walk_win_rate` 汇总测试窗口成交。旧结果可没有新增字段；不以其他区间补值。AI 报告接口只解释同一持久化快照，旧结果保持不变。

分析报告的历史模拟段继续按既有 `sections[].text` 返回；已选择完成回测时，附区间和逐项单位（USDT、比例、倍数）。`/backtests/{id}/validation` 的新结果按分段保留已计算的 `losses/payoff/fees/slippage/funding` 等。旧结果缺列为不可用，不回填原件。详见[指标矩阵](acceptance/PHASE_07_BACKTEST_MATRIX.md)。

## 第八阶段候选：公开行情流

`WSS /api/v1/market/ws` 仅服务器向客户端发送公开已校验快照，八个并发连接上限；它不是交易接口，不接受客户端业务消息，不需要设备凭据。通过受控 TLS 代理访问，开发隔离环境可用环回 WS。连接成功立即返回当前状态，此后约每两秒更新：

- `{"status":"live","ticker":{…}}`，ticker 与 `GET /api/v1/market/ticker` 同契约。
- `{"status":"unavailable","reason":"not_ready"}` 或 `reason:"stale"`；没有可用报价，不重发旧价。策略及八周期有效性仍需看各自 API。
- 达到连接上限会拒绝新会话；客户端退避，仍可使用 REST；不为每个设备新建 BingX 连接。

`/health` 的版本字段反映发布候选；第七阶段子模块的报告/契约版本各自保留，不应将其当作应用发行版本。
