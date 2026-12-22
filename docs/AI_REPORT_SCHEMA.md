# 快照与报告结构

`ai-snapshot-1` 服务端快照保存 SHA256 内容标识、交易所和品种、来源/来源时间/接收时间、分析版本/配置、数据品质、八周期确认数据和预热状态、现有策略与生命周期、风险及可选历史模拟摘要。快照不可更新，按留存策略清理。不同来源价格独立，不填补缺失值；未核实的持仓量始终不用。分析和数据采样时间是 UTC 毫秒。

`ai-report-1` 输出：report_id、snapshot_id、schema_version、prompt_version、provider、model、generated_at、data_as_of、expires_at、sections[{id,title,text}]、source_references、validation_status、fallback_reason。按段组织市场、趋势、八周期、有利因素、策略、风险、观察条件、质量与结论。引用为相同快照中的段 ID；策略原始 ID 与价格由程序读取已有策略快照，不来自模型。对同一快照，本地段落顺序和内容确定。近 1 秒相同保护状态可复用本地快照；展示有效期最长 10 秒并受原策略期限收窄。

修复版模板 `btc-report-template-2` 与 Provider 契约版本分开，并进入报告及任务的缓存标识。
历史模拟的全区间、训练、验证、留出与滚动测试分别引用各自统计；没有对应样本或原产物没有
该字段时标明不可用，不用全区间统计补位。读取历史报告时只更正已知的全区间胜率标签，
不覆盖存档、不改报告 ID；旧快照未记录的策略诊断不能补造。六类策略新报告的判定语义见
[策略评估归因](AI_STRATEGY_ATTRIBUTION.md)。
