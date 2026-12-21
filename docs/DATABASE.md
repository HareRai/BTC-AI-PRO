# SQLite 迁移和恢复

在 backend 使用 Python 3.12，运行 Linux 单进程。BTC_DB 指向持久化本地路径，默认 btc.db。不要跨主机共享文件、提交数据库或把签名材料放进工作区。

| 版本 | 数据结构 |
| --- | --- |
| 0001 | 一期 feed_health，保留原表 |
| 0002 | market_candles 以 exchange、symbol、interval、open_ms 为主键。价格、量为文本，closed 标记时间资格，received_ms 为接收时间 |
| 0003 | 新增 end_ms、quality，旧数据默认 pending。candles 视图只取本合约 confirmed 行。disputed 以周期和时间隔离争议。events 记录类型、时间、JSON 详情及类型时间索引 |
| 0003 | snapshots、collector 按名称覆盖单个 JSON 快照，progress 按下载任务保存下个开盘时刻。funding 按结算时间去重，interest 保留为空，待单位核实 |
| 0004 | market_candles 增加 requested_ms。inventory 视图含物理记录和状态，candles 只发布符合收盘时间证据、无争议的 confirmed 行 |

### 从 0003 更新

升级前备份。旧记录没有实际请求时间，不能用接收时间倒推。保留原 OHLCV，将有争议者标为 disputed，其余标为 pending。原进度记录保留，未含 requested 的断点重跑时会从请求起点重新验证。回退迁移不能恢复已缺失的时间证据，恢复请使用备份。

检测到新旧冲突时先在一个事务中写入所有冲突的旧值、候选值和隔离状态，提交后才进行精确窗口 HTTP 复核。网络失败、复核不一致或后续事务回滚时隔离仍在。复核通过后，确认行、修订或解除事件、逐个清除争议及进度同一事务提交。读接口单条查询同时取得物理页和有效状态。只允许单一采集写入者。

每页批量写入与进度在同一事务提交。WS 活跃线仅在内存，价格快照随 REST 调度落盘，不承诺每笔成交持久化。SQLite WAL 文件不能在运行时只复制主文件。先停止服务，以下在已有库执行，首次空库直接运行 alembic upgrade head。

```bash
export BTC_DB=btc.db
python - <<'PY'
import os, sqlite3
from pathlib import Path
src=Path(os.environ["BTC_DB"]).resolve()
dst=src.with_name(src.name+".backup")
assert src.exists() and not dst.exists()
with sqlite3.connect(src) as db, sqlite3.connect(dst) as out:
    db.backup(out)
    assert out.execute("PRAGMA integrity_check").fetchone()==("ok",)
PY
alembic upgrade head
alembic current
```

恢复演练在独立路径进行，禁止直接覆盖运行库。用 sqlite3.Connection.backup 将备份恢复到新文件，切换 BTC_DB 指向新文件后检查 integrity_check、版本、表行数、各周期覆盖、争议及断点；只在副本上执行升级。确认新实例完成重查后再切换。downgrade 会移除数据或质量字段，不能用作保留历史的恢复手段。离线测试 test_resume 比较源库和恢复库的 K 线、进度、事件。

## 0005 分析观察版本

analysis_versions 按 i,t,seen 索引，并限制每个键只有一个未退役版本。analysis_dirty 保存两次读取之间变动的键。触发器与归档事务同步，首次分析可能产生大量写入。备份使用 SQLite backup 连同版本一起保留。当前未自动清理旧版本，运维需监测容量。降级至0004会丢失本地观察证据，需先备份。详情见[质量说明](DATA_QUALITY.md)。

## 0006 策略私有数据

升级前仍需停服、SQLite backup 和完整性检查，执行迁移后检查 `alembic current` 为 0006。策略数据只允许专用单所有者服务使用，不与公开行情样本共用公开备份。

| 表 | 责任 |
| --- | --- |
| strategy_config | 算法参数版本及规则 JSON |
| strategy_candidate | 去重候选与输入摘要 |
| strategy_ticket | 唯一信号时刻、快照 ID、失效时间及原始策略 JSON |
| strategy_event | 按序追加行情观察状态；关联快照 ID |

原始快照和状态事件有禁止更新、删除及重写触发器。当前风险配置保存在调度器内存，重启后需要设备重新确认；不能将旧策略恢复为实际持仓。策略发布与首次事件同一写事务提交，后续状态只追加。迁移降级会移除策略表，需从私有备份恢复，不可把账面观察当成交历史。

## 0007 · 私有历史研究

新增 backtest_run 与 backtest_row，终态任务确认清理只影响关联研究数据。迁移保留 0006 的策略不可变触发器。[任务结构、迁移和恢复](BACKTEST_DATABASE.md)
