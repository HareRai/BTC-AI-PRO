# 第七阶段：报告正文与可信事实一致性

## 故障与边界

第四次独立复验发现旧 phase7_metric_verify.py:159–185 只匹配部分旧正文格式；check_phase7.py:271–285 对比另存的解析字段，不是实际最终正文。旧版准确复现交易笔数、零交易胜率和统计起止时间三项错放行。原始 GitHub 工件未改、未被证明含错。此次无运行时、依赖、移动端、策略、风控或缓存变化。

## 两层验证

1. **完整回测正文。** phase7_body_oracle.py 从独立取自 SQLite 已完成回测的数值投影和分段范围重建 template-4 句序，按类型绑定金额、比率、整数、UTC 毫秒、收益警示、窗口状态，逐句消费正文。结构化明细另核对范围、列、数值、单位、缺失及身份。范围和统计来源必须一致；不得由报告倒推。额外、重复、遗漏和矛盾均拒绝。仅允许句界普通空白及同值十进制格式；严格 Decimal 比对，不扩大容差。分段百分数仍半入至两位；backtest 模板时间固定为 UTC 毫秒，其他自由时间格式不属于该版本。Android 时区展示单独验证。
2. **整份 API 报告。** phase7_report_body.py 独立查询 SQLite 不可变快照并重算摘要，以现有确定性模板重建全部标题和段落（行情及来源、八周期、策略、风险、限制、结论），核对报告身份、时间、有效期、版本、来源列表和状态。Local 用规范顺序，Mock 只允许框架/策略各自组内按合法顺序重排。针对共用渲染器，另有实际端点和固定风险/策略/时间预期，以及独立回测正文重建和人工账本预期；不只比较两个报告是否一样。
3. **证据边界。** 旧 v3 原件仅记录回测段、SQLite 投影及预解析范围，并不含所有报告正文或原始 SQLite。新版严格验证它已捕获的回测可见正文，其他段落由新独立 SQLite/API 专项覆盖，不冒充为旧长测实测。未来同一长测工具在运行时核验整份正文，公开日志保留身份及摘要，并绑定实际记录的 backtest 段；不公开私有快照。不从摘要推断缺失的旧报告内容。原缓存、历史版本和阶段五回测详情兼容保留；例如基准曲线不新增到 AI。

## 复现

在 backend 目录安装锁定测试依赖，执行：

    pytest -vv -s tests/test_phase7_audit4_regression.py tests/test_phase7_backtest_body.py tests/test_phase7_report_body.py
    unzip -t ../docs/acceptance/evidence/v07/metric-completeness/continuous-v3-original.zip
    unzip -p ../docs/acceptance/evidence/v07/metric-completeness/continuous-v3-original.zip soak.jsonl >/tmp/phase7-v3-original.jsonl
    PYTHONPATH=. python tests/check_phase7.py --verify-archived /tmp/phase7-v3-original.jsonl f3a76b63c9c6c2dba0bcb9d24108f91988282df7

真实归档模式需要原提交 Git 对象；从 Git 重建原 harness 摘要并检查当前后端、迁移、Python 依赖及其它既有采集来源一致。不得用日志的 manifest 当预期。浅克隆 CI 固定原 ZIP SHA-256 后只隔离 Git 读取，仍测试完整正文；真正的 Git 溯源另外执行上述 CLI。

| 组别 | 正向 | 负向 |
| --- | --- | --- |
| 原 312 | 四组人工账本、未变原件 | 305 个明细/来源/范围/身份及 7 个完整 CLI；旧 309 拒绝、3 放行，新 312 拒绝 |
| 新回测正文 | 原件、合法空白和数值格式 | 28 例（额外事实、重复、缺失、否定、时间、UTC、错区间、假胜率、单位和精度） |
| 整份报告 | 正确实际返回、合法组内排列和空白 | 76 例改动标题/正文/元信息/风险/状态/来源及 4 例持久化完整性错误 |
| 数值边界 | 正、负、有成交净额零、无成交、新增全赢/单赢/单亏 | Local、Mock 与独立账本计算一致，覆盖正确的 0%、100% 和不可用 |

[原始执行日志与逐项结果](evidence/v07/body-consistency/README.md)。拒绝率仅适用于已执行的有效变异，不表示没有未知缺陷。
