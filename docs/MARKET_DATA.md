# 行情数据与质量

## 时间与价格

固定 BingX BTC-USDT 永续。交易所时间、接收时间和查询时间分别记录。price 是成交，不是可成交盘口。ticker.lastPrice 只用于 24 小时摘要。premiumIndex.markPrice、indexPrice、lastFundingRate 与 nextFundingTime 分列，费率比例乘 100 显示为百分数，priceChangePercent 已是百分数。updateTime 在实测 premiumIndex 中可对应上个结算边界，不能当作最新标记价的逐笔时间。该摘要用本地接收时间衡量轮询年龄，保留原字段。openInterest 在单位确认前既不转换也不提供数值。

| 分量 | 正常更新 | 过期判定 |
| --- | --- | --- |
| 最新成交 | WS trade，失效时 REST 尝试间隔 8 秒 | 成交时间超过 15 秒 |
| 24 小时摘要 | REST 40 秒 | closeTime 超过 120 秒 |
| 溢价和当前资金费率 | REST 50 秒 | 接收超过 150 秒或越过 nextFundingTime |
| 盘口、最近成交 | REST 各 35 秒 | T 或最新成交时间超过 90 秒 |
| 持仓量 | REST 120 秒，仅检查接口 | 240 秒，数值始终隔离 |
| 历史费率 | REST 900 秒，最近 10 条去重 | 采集快照 3600 秒，结算记录始终为历史 |
| 未收盘 K 线 | WS 更新，丢失时 REST 查验 | 更新超过 30 秒或跨入下一个周期 |

超过阈值的 75% 为 delayed。未来偏差大于 5 秒拒绝或标 stale。实际轮询受限流、重试和串行调度影响，不是推送时效保证。断线时允许新鲜 REST 价格，overview 显示来源，连接状态单独告警。

## K 线契约

- symbol、interval、time（开盘毫秒）、end（下一根开盘时间，不含）、open、high、low、close、volume、requested（归档请求发起毫秒）、updated（接收毫秒）、source、closed、quality。归档使用十进制文本，图表显示再转数字。
- 周线按周一 00:00 UTC，其他按 Unix 整周期。WS 当前线为 forming，当前周期结束后不再冒充活跃线。前端可能暂时无当前线，等待 REST。未确认的旧迁移记录为 pending，不向图表发布。
- 归档必须满足 end ≤ requested ≤ updated。请求发起时间在取得锁、等待限流及退避之后，紧邻实际 HTTP 调用采样。重试使用成功那次的时间。实时请求跨收盘边界时记录 crossed_close，整页丢弃并重取一次。连续跨界、时钟倒退、缺少时间证据、页尾或重叠不符时拒绝入库。confirmed 表示已校验的收盘后 REST 观察值，仍可能被交易所修订。记录异常页，拒绝 OHLC 越界、非正价、负量、非有限数、同页冲突、缺根和高低比超过 2 的极端值。极端值需人工核查，禁止自动插值。
- 新旧已归档行情冲突时保留旧版并写入争议及事件，独立查询同一个时间窗，复核一致后才事务更新并记录 revision。复核失败时旧记录仅留存供审计，历史、最新与有效覆盖均排除它，重启也不解除。即使下一页重新出现旧值，仍须单独请求该根并核对成功，记录 resolved。已隔离键仅在复核成功的提交事务中逐个解除。
- 物理库存的开盘时刻可能连续，但窗口内有一个 disputed 或 pending 就会打断有效序列。window.usable 以返回窗口为界，不能代替对目标起止区间的完整覆盖检查。服务级 quality.valid 在存在任何未解决争议时保守阻断，Android 收到当前周期争议状态后清空旧图及十字光标数据。

## 状态与使用限制

连接中 connecting、正常 live、延迟 delayed、受限 limited、重连 reconnecting、补偿 recovering、缺口 gap、过期 stale、不可用 unavailable。quality.valid 只表示核心实时通道和近期窗口校验通过，不能保证所有辅助数据或任意历史段完整。使用方必须同时核实所需分量的 state、来源、区间覆盖、争议及收盘状态。重启缓存明确标记 cached=true 并按 stale 处理。历史断档、辅助项缺失和异常事件分别检查 coverage、errors、events。没有信号发布逻辑。
