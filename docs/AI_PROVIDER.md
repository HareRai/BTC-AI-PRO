# Provider 与运行方法

1. 不设置任何 OpenAI 环境变量，按 README 初始化数据库、启动单实例后端并用已有设备凭据授权。打开分析，手动刷新本地报告。
2. LocalRuleProvider 直接渲染可信数据。MockAIProvider 仅由离线测试和明确标记的 CI 注入；不存在客户端或环境开关将它冒充 GPT。
3. OpenAIProvider 是默认关闭的适配器。基于 [OpenAI Responses](https://developers.openai.com/api/reference/resources/responses/methods/create) 和 [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)。固定 `https://api.openai.com/v1/responses`；无工具、无重定向、无外部端点、固定零重试、使用严格 JSON Schema；请求 `store:false` 不等于服务商不留存任何数据。
4. 未来若要开启真实调用，先取得用户对价格、数据范围及上限的单独明确授权。管理员才可在受控后端设置 `AI_ENABLED=1`、`AI_PROVIDER=openai`、`AI_EXTERNAL_AUTHORIZED=1`、专用密钥、官方已验证支持 Structured Outputs 的固定模型快照 ID，及正的每日/月预算、次数、限额与输入/输出价格。仅有密钥不启用。别在 Android、聊天、数据库、日志或仓库保存密钥；在服务端撤回授权或清除密钥后重启。
5. 实际测试是模拟 HTTP，不代表真实模型可达、已计费或供应商处理政策已经验证。不允许无条件重发超时请求，也不允许模型自动升级。默认费用预算 0 USD。

排错：确认健康、设备认证、SQLite 升级及状态 reason；网络/超时、验证、预算和用户取消均与行情监控隔离。外部模型出错时使用标明原因的本地结果。过期报告只当历史阅读。
