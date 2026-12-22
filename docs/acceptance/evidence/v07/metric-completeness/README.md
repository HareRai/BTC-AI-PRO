# 第三次专项：指标完整性证据

- `before.txt`：在原验收提交 `d142f82` 执行原两项缺陷的确定性复现，两个断言按预期失败。
- `legacy-v2-under-v3.txt`：只读用新版入口验证未修改的旧遥测。旧合同不含必需指标，新验真拒绝用作新版证据。
- `candidate-order-regression.txt`：首次候选出现 Local/Mock 顺序不一致，固定语义顺序前的原始摘要。
- `mutation-and-economics.txt`：完整离线专项命令 `pytest -v tests/test_ai_backtest_evidence.py tests/test_ai_backtest_pipeline.py tests/test_ai_metric_verifier.py tests/test_ai_backtest_economics.py tests/test_ai_soak_cohorts.py` 的逐项输出。新验证针对错数、错区间、错单位、错报告版本、NaN／Infinity、错误精度、缺失和共同错误等拒绝，正确夹具必须通过。
- `local-mock-source-values.txt`：明确标记的独立人工账本；绝非真实交易。金额及比率只比较数学上相等的十进制，允许同值文本表示如 `0.0` 与 `0`；不允许有数值误差的舍入。既有人读百分比按两位四舍五入复核。
- 详见 [指标矩阵](../../../PHASE_07_BACKTEST_MATRIX.md)与[验收正文](../../../PHASE_07.md)。
