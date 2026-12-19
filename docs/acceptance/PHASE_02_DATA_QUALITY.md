# 第二阶段数据质量验收

2026-12-19，修复提交 7a90e05，待用户复核。验收暂缓项分别是收盘后才可确认、争议历史必须隔离。详细测试环境及原始记录见 [PHASE_02.md](PHASE_02.md)。预审清单见 [PHASE_02_PRECHECK.md](PHASE_02_PRECHECK.md)。

## 判定与证据

| 编号 | 输入与要求 | 实际状态 |
| --- | --- | --- |
| Q01 | 收盘资格不能只看响应时间 | 合成跨界重取成功及重取失败均通过。真实请求也跨界，重取后入库 499 根，违规 0，见 [请求时间](evidence/v02-fix/close.jsonl) |
| Q02 | 覆盖报告包括首尾及内部缺口 | 离线 test_bounded_edges、test_resume、test_quarantine_survives_restart_and_is_scoped 通过。物理连续且存在争议时有效覆盖断开 |
| Q03 | 冲突先隔离再独立复核 | 离线模拟不一致、网络失败、旧值再次出现、重启、分页、复核成功和事务回滚通过。真实修订单独统计，不将合成失败计入交易所事件 |
| Q04 | 心跳正常但价格过期时阻断 | 离线 test_stale_and_clock 通过，连接和行情时效分开判断 |
| Q05 | 事务失败不可发布 | test_snapshot_transaction、test_multi_conflict_review_rollback、test_no_partial_page_or_progress 通过。隔离先持久化，后续失败不发布新值、不推进断点、不提前解除争议 |
| Q06 | 重连补偿完成前不恢复就绪 | 合成 recovering 状态测试与独立真实断线演练分别记录。检查每次重订阅的确认数和重叠窗口重查计数，见 [演练](evidence/v02-fix/drill.jsonl) |

## 数据使用约束

1. UTC 时间以毫秒计。WS 只提供当前线。收盘后 REST 的有效依据为 end ≤ requested ≤ updated，且同一页时间递增、边界及上次归档重叠校验通过。返回跨界或再次校验失败时，原页不写入确认序列。该依据不能保证交易所不再更正。
2. 旧库没有 requested 的记录保留原值，不推测其请求时间。经复查前为 pending 或 disputed。需要较早历史时先核验指定时间段。
3. 库内一根争议 K 线可占一个物理位置，但不会出现在 candles 视图、history 或 closed。API 返回 disputed 开盘时间与物理、有效两种连续区间。查询结果不足、存在 gap 或未解决争议时不得将该窗口作为有效分析输入。
4. 全局质量状态与指定历史窗口各有用途。没有未解决争议也不能证明所有时段完整。服务端和图表使用保守阻断，系统尚无交易信号逻辑。
