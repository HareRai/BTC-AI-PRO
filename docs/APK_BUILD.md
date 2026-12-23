# Android APK 云端构建指南

在 apps/mobile 目录执行。当前 EAS preview 配置采用内部安装分发，输出 APK。正式签名和 EAS 账户均由所有者管理。本轮只做配置与构建验证，不部署、不发布。

1. 在授权的云端开发终端执行 npm ci、npm run check、npm test、npx expo install --check、npm run export:android。使用 npx expo prebuild -p android --no-install 可生成本地原生工程。生成的 android/ 已忽略，检查时注意区分原生工程与已编译 APK。
2. 确认应用包名 com.btcaipro.app 和所属账号，检查 Expo 控制台免费构建额度及账单设置。没有免费额度或出现收费提示时停止，等待用户另行授权。
3. 由账号所有者执行 npx eas-cli@28.5.0 login 和 npx eas-cli@28.5.0 init，按提示选择自己的项目。关联后检查生成的项目 ID，不要把令牌放到仓库。EXPO_PUBLIC_API_URL 只允许公开 HTTPS 源站，留空将直连 BingX。
4. 确认可免费执行后，使用 npx eas-cli@28.5.0 build --platform android --profile preview。首包可使用 EAS 管理的签名；如已存在旧包，确保继续使用原签名。通过受保护的位置备份凭据。后续升级须使用相同 applicationId 和签名，并递增 versionCode。
5. 从本人 EAS 构建详情下载 APK，记录版本和 SHA-256。仅允许可信来源安装，测试后关闭临时安装权限。核对六页导航、冷启动、网络切换、过期隐藏、前后台切换、字体放大和覆盖安装。记录设备、系统版本、网络与失败现象。

CI 编译检查使用临时调试签名和 ARM64 架构，调试应用依赖 Metro，不能作为独立安装版交付。CI 不向公开仓库上传签名或应用包。EAS 官方说明见 [APK 构建](https://docs.expo.dev/build-reference/apk/)。

## 第六阶段独立测试包

[phase6-apk.yml](../.github/workflows/phase6-apk.yml) 使用 GitHub Actions 原生 Gradle assembleRelease，内嵌 Hermes JS，独立包名 com.btcaipro.app.preview，仅 ARM64。签名为一次性测试签名，后续不同签名无法覆盖安装，卸载会清除本地配置。与常规 PR 检查分开。登录 GitHub 下载 [测试压缩包](https://github.com/HareRai/BTC-AI-PRO/actions/runs/50765191696/artifacts/17423197655)，解压核对 SHA256SUMS 和提交，参见[验收记录](acceptance/PHASE_06.md)。限期保存，未做真机安装验证。

## v1.0.0 候选与正式签名门槛

- 候选清单：包名 `com.btcaipro.app`，版本 `1.0.0-rc.1`，versionCode 8；先用实际预构建及 APK 清单核对最低 Android 版本和 ARM64，不根据 Expo 导出推定原生构建已通过。
- 七期用户已装的侧载预览是 `com.btcaipro.app.preview7` 且使用临时签名。候选包与它共存不代表搬迁设置，也不可覆盖它。先导出可导出的回测文件、人工记录不含秘密的设置；必要时在正式候选手动配置。无需删除七期预览，也不要在没有备份时卸载。
- **首选**：用户持有正式 app-signing keystore，由用户控制的在线或离线安全环境签名。保留独立加密备份和恢复手册，设唯一证书指纹；项目仅记录允许公开的 SHA256 以及产物校验值。备份恢复使用隔离文件，绝不把密钥、密码或真实 `credentials.json` 贴到聊天或提交。
- **可选**：采用 EAS Build，但仅在用户明确授权其账户/项目、构建费用和托管方式后启用。核对实际套餐及免费构建余额；超出额度即停止。使用候选 APK 内部分发，不发布到商店，不启用 OTA 或正式发布流程。已存在的 preview 配置不等于正式签名。
- 有签名后，先做两份同包名、同签名、递增 versionCode 的内部候选，验证 APK SHA256、证书、ARM64、版本、权限及无真实凭据；用户真机执行保留数据的覆盖安装。正式签名、Android 安装、升级、推送和生产部署分别验收。
