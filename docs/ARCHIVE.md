# BingX 历史行情采集

先进入 backend、激活虚拟环境并设置 BTC_DB。下载使用同一数据库采集锁，先停该库实时服务。不要在同一出口并发大批探测。按周期指定 UTC 毫秒时间范围 [start,end)，必须对齐周期边界，end 不得晚于当前周期开始。省略 end 时增量追到最新已收盘窗口。

```bash
export BTC_DB=btc.db
alembic upgrade head
python -m app.archive 1m --start 1797654240000 --end 1797684360000
python -m app.archive 1m
```

示例是本次实际归档窗口，交易所滚动保留期改变后需换成仍可用区间。其他周期将 1m 替换为 5m、15m、30m、1h、4h、1d、1w。以相同周期和 start 重跑可续传，扩大 end 追加。每页最多 500 根，后续页重叠一根做校验。请求起始间隔至少 2.5 秒，瞬态故障有界退避，最多三次。未完整返回时停止并记 download_error，先查原始边界、服务区域和限制，禁止反复高速重试。

无 start 输出当前库的有效 count、continuous 和 gaps，另有 physical 对应物理库存。disputed 和 pending 为开盘毫秒数组。物理连续不等于可以使用，目标窗口应检查 usable 和完整边界。迁移前的旧进度缺乏确认依据，后续版本检测到已覆盖范围内存在无效区间时会从首个缺口重新验证。各范围均为 UTC 半开区间。全库查询只能识别首尾实得数据之间的缺口，指定范围报告还会检查两端。旧争议不在实时窗口时，停服后以该根 time 和 end 为 start、end 执行定向下载，复核失败会保持隔离。禁止手工删除 disputed 或改写质量字段。列出质量事件和争议可在数据库副本执行

```sql
SELECT kind, count(*), max(at) FROM events GROUP BY kind;
SELECT i,t FROM disputed ORDER BY i,t;
SELECT job,body FROM progress;
```

官方保障窗口、抽样命中、实得区间、连续范围和缺失情况见 [二期验收](acceptance/PHASE_02.md)。仅使用官方原生周期。未采用低周期聚合，没有补造数据。市场数据文件不进 Git，保留小型校验日志。
