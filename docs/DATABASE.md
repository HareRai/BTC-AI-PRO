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

## 0008 · 单所有者监控

在 0007 的停止写入副本上先执行本页 backup 示例，再执行 `alembic upgrade head` 和 `alembic current`。确认 0008，运行完整性和外键检查。旧策略、历史行情与回测表不改写。新触发器只捕获升级后的策略事件。降级会丢失监控表，回退使用完整备份。

| 表 | 约束与用途 |
| --- | --- |
| monitor_config、monitor_run | 按名称存参数及样本。运行时间索引，成功、跳过与失败分列 |
| monitor_signal、monitor_event | 唯一决策摘要，不可更新或替换。后者以原事件序号为外键，消费成功后移除 |
| monitor_risk | 同一全局代码或同票据同代码只允许一个未结束事件 |
| price_rule、price_point、price_hit | 版本校验、采样来源和时刻复合键、触发按规则和样本时刻唯一 |
| delivery、delivery_attempt | identity 唯一，按状态、到期调度、主题和收件箱检索。尝试记录引用消息 |

新事务启用外键和 2 秒忙等待，写事务用 BEGIN IMMEDIATE。UTC 毫秒，金额按十进制字符串。采样保留约 24 小时加两分钟，运行日志默认不清理，启用 retention_days 后每分钟最多清理 1000 条。业务事件、策略、消息和历史研究不随运行日志清理。定期检查磁盘及 WAL，耗尽前备份并停服维护。没有远程设备令牌表。内存中的风险参数不恢复。

## v1.0.0 候选 · 在线备份、独立恢复及回滚

以下是单所有者 Linux 服务的**私有运维命令**。始终使用项目同一 Python 环境。从生产机器检查 `python -c 'import sqlite3; print(sqlite3.sqlite_version)'`，不能用系统 `sqlite3` 命令的版本代替 Python 实际加载的库。生产 WAL 使用已修复 [SQLite WAL-reset 问题](https://sqlite.org/wal.html#the_wal_reset_bug) 的版本（上游 3.51.3+ 或 3.50.7、3.44.6）。数据库和写入者必须在同一主机的持久本地磁盘，不通过网络文件系统共用 WAL。

从 `backend/` 运行。示例路径需替换为**仓库外**、只有运维账户可访问的本地目录；备份及恢复目标必须是从未使用的新文件名。备份通过 [SQLite Online Backup API](https://www.sqlite.org/backup.html) 捕获已提交的数据库快照，包括尚未 checkpoint 的 WAL 内容。不能只复制活动数据库主文件。命令会先在目标目录内暂存并验证完整性、外键和 Alembic 版本，再以仅所有者可读写权限、不覆盖地发布文件。复制默认超时 120 秒；完整性检查及摘要计算另需磁盘 IO 时间。

```bash
# 仅示例：目录预先创建、权限 0700、预留足够的独立空间
umask 077
archive="/private/btc-backups/btc-$(date -u +%Y%m%dT%H%M%SZ).db"
python -m app.backup create "$BTC_DB" "$archive" > "$archive.json"
# 将该文件中记录的原始 SHA256 保存到另一处受控备份位置；不要现算可疑文件作为“预期摘要”
python -m app.backup verify "$archive" --sha256 "$SAVED_SHA256"
python -m app.backup restore "$archive" /private/btc-recovery/validated-new.db --sha256 "$SAVED_SHA256"
```

1. **频率与留存**：建议每天一次，且每次迁移或版本切换前额外执行一次停写备份。至少保留最近 7 份每日备份和上一版最后一份已验证备份；空间不足先报警，不删除唯一可恢复版本。每次校验后，把备份、SHA256、UTC 时间、应用源码提交、配置版本、历史数据文件 SHA256 和迁移版本另外保存在受控位置。数据库与备份都可能含私有配置及报告，至少留一份独立故障域内的加密副本，禁止推到 GitHub。服务密钥单独保管、不要复制到说明文档；持久化数据库不包含环境配置、独立历史数据文件或安卓本地设置。
2. **恢复演练**：先用上述命令恢复到新路径。命令不替换原运行库，也不启动任何任务。校验旧库留档中的 `alembic_version` 与恢复库行数和关键记录，包括行情覆盖、策略快照/生命周期、已知交付 ID 及尝试状态、监控设置、回测研究及 AI 请求和报告关系。保存不含私人明细的比对记录。恢复文件是独立的 SQLite 数据库；对准备启用的**副本**执行 `BTC_DB=/private/btc-recovery/validated-new.db alembic upgrade head`，该命令会重启 WAL，随后查询 `alembic current` 并验证健康/就绪与业务查询。只有旧进程完全停下、授权切换后，才修改服务环境文件的 `BTC_DB` 并启动新进程。不要把生产冒烟检查当真实通知验收。
3. **任务和去重**：快照保留备份时已经写入的通知 identity、投递状态与尝试记录、AI 请求 ID 及已持久化监控设置。旧快照**不能**包含备份后产生的事件；若恢复点落后于最近一次实际投递，在放行投递前核对设备记录、尚待投递及恢复时间缺口。应用仍按其正常重启规则处理未完成任务，并须重新验证行情新鲜度；不声称恢复缺失期间的事件或保证备份后的通知不会被重复发现。
4. **回滚**：升级前先停 API/监控，保留上一版源码、配置和已校验备份。迁移失败时不要在可能已部分变更的文件上执行 `downgrade` 试图找回旧数据。保留失败副本排查，验证并恢复升级前备份到新路径，用与之匹配的旧版本服务启动，重新检查 SQLite、API、行情和监控。避免两套实例同时运行，不以停机时间充作连续监控记录。
