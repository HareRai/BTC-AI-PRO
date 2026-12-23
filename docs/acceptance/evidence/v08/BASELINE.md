# 第八阶段原始基线

- 提交 `351ce51c5ab967eafd2083f17f65715e313c7858`，干净独立检出。应用测试使用测试创建的独立数据库；未复用开发/生产数据。Python 3.12.16、链接 SQLite 3.55.0、Node v24.24.0、npm 11.21.3。
- 后端 `python -m pip check`、`ruff check app tests migrations`、`ruff format --check app tests migrations`、`mypy app` 均通过；`pytest -q --cov=app --cov-fail-under=90 --cov-precision=2` 实测 694 项和 12 个子测试通过，0 失败、0 跳过，整体 95.63%，AI 97.11%。分析 99.05%，策略/风控 97.53%，历史回测 95.06%，监控 97.99%。TestClient 发出上游弃用警告。
- Android `npm ci --no-fund`、`npm run check`、`npm test`、`npx expo install --check`、`npx --yes expo-doctor` 通过，56 项通过，0 失败、0 跳过，Doctor 20/20。首次导出因沙盒无法创建默认用户目录内的 .expo 中止，使用可写 HOME 后，同提交 `npm run export:android -- --max-workers 2` 成功。未据此宣称完成 Gradle 构建、真机测试或生产部署。
