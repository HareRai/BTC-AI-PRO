# 2026-12-29：安卓全量复验与新增依赖安全门

- 运行时修复提交 `d7e813bb2aed027f9e72c07322a6a3aa3ec2e5a8` 的
  [安卓作业 162412343603](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52497979747/job/162412343603)
  已通过 TypeScript 类型检查和完整 npm test：105 项通过，0 失败、0 跳过；
  包含实际 Provider 模拟传输、新增水位与时钟用例。合成测试不证明真机联网、正式构建或实时策略准入。
- 同次 npm audit（moderate 门槛）发现原锁定 `node-forge@1.4.5` 的一组新披露漏洞（1 个 high 聚合依赖）。
  不跳过、不降低 audit 门槛，不将失败误报为完整 CI 通过。
  官方 [GHSA-9qhm-wq3j-j774](https://github.com/advisories/GHSA-9qhm-wq3j-j774)、
  [GHSA-4f24-j528-49r3](https://github.com/advisories/GHSA-4f24-j528-49r3) 和
  [GHSA-q5xr-2c22-5qfr](https://github.com/advisories/GHSA-q5xr-2c22-5qfr) 等通告确认修复版本。
- 在已有 GitHub Actions [只读锁文件复核 52498359958](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52498359958)
  取得官方 npm 元数据，用 Node 24.24.0、npm package-lock-only / ignore-scripts 生成锁文件，
  确认所有 packages 锁条目除 node_modules/node-forge 外完全不变。1.6.0 满足两处原 ^1.4.0 约束。
  固定 override 与正式锁文件对应，未更新任何其他直接或传递依赖。
- 原始独立归档 18135345909 SHA256
  `5669482680bc5a473b39816e1da475ae46eee6d72c973b79a41d5966f230d844`；
  `registry-metadata.json`、完整 package.json、package-lock.json 及 audit.txt 保留于归档。
  官方 tarball：`https://registry.npmjs.org/node-forge/-/node-forge-1.6.0.tgz`，
  integrity `sha512-MB+160A8MGJsG0/G+C7SGrCWEsgVwEjEREP5IVhzAQjXZjOkxAffAI3PkS7ZzWgwR3goxvSmh+AC7udl/1T0dA==`。
  独立 npm audit --audit-level=moderate 返回 found 0 vulnerabilities。
  提交 blob 与归档精确一致：lock `35c660123ef74a6954644d59ce8ebd9c8b880243`、
  package `7a8a28d726413ae9980e9a39044d1df15a03f377`。
- 当前最终提交仍须常规 CI 全量重跑：类型、Android 105 测试、审计、Expo 安装及导出、
  ARM64 原生编译、后端覆盖和 AI 安全测试。独立 lock refresh 不能替代常规 CI。
  本次不启用生产、不发布 APK、不声明已修复交易所实际上游时间或成交量异常。
- 复核 BingX 官方公开 [swap WebSocket](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-ws-market/api-reference.md)
  与 [REST](https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-market/api-reference.md)；
  lastPrice 的 E 是更新毫秒时标，REST price.time 是撮合时间，保守水位只控制展示仲裁，
  不将二者推断为一个上游逐笔序列；K 线累计量回退和未知时钟仍走原独立严格准入。
