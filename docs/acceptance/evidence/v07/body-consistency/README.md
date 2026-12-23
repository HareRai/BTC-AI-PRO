# 第四次专项修复开发证据

- before-regression.txt：固定 dcd9eb4，12 项通过、3 项因正文错误未被拒而失败。
- body-regression.txt：修复后原 312 项、新增正文及整份报告变异、独立确定性账本逐项输出。合成数据非真实订单或收益。
- archived-revalidation.txt：Git 绑定、原始 ZIP、校验清单、新版复核及隔离错文拒绝结果。
- backend.txt / android.txt：本轮实际回归记录。本地 Expo 在线版本查询因代理超时，Doctor、离线依赖矩阵及其余测试通过；在线检查以未修改的最终 GitHub CI 为补证。
- 原始 v3 ZIP 保持在 metric-completeness 原目录，未重新打包。变异副本不冒充原始资料。[正文校验设计](../../../PHASE_07_BODY_VERIFICATION.md)。
