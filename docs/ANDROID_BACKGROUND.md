# Android 通知边界

前台每 5 秒同步，近期消息最多取 32 条，30 秒内按 ID 提醒，SecureStore 保留有限去重记录。通知用中性内容，点击后重新核对访问与目标。断网显示缓存状态，页面缓存只在内存中，重启重新获取。Android 13+ 先建渠道再请求权限，拒绝或撤销仍能查看站内信。系统渠道设置可能覆盖声音与振动。

退后台停止轮询。Doze、App Standby、厂商省电、进程终止和重启都会限制运行，不申请常驻或唤醒锁。关闭后无法靠此版本接收新的远程提醒。后端独立运行时保留站内信，后端停机时没有监控。真机需复测权限撤销、锁屏、断网切换、点击跳转、冷启动、重启和电耗。

参考 [Expo Notifications](https://docs.expo.dev/versions/latest/sdk/notifications/) 与 [Android 省电限制](https://developer.android.com/training/monitoring-device-state/doze-standby)。

## 第八阶段远程推送设计（未启用）

- 服务端监控、站内信、系统已调度本地通知和远程通知是四条独立证据链。现有代码能由后端记录站内消息；App 在后台停前台轮询。不能依靠锁屏期间的定时轮询模拟远程推送，也不能承诺系统强制停止后必达。
- 推荐获得用户授权后，在**用户控制的独立 Firebase 项目**使用原生 FCM token 和 FCM HTTP v1，保留 Expo Notifications 处理权限、频道与跳转。Firebase 官方把 FCM 列为无需付费的产品；不启用 Blaze，不关联 Cloud Billing，云后端和构建仍单独核算。[费用规则](https://firebase.google.com/docs/projects/billing/firebase-pricing-plans) · [FCM 直接发送](https://docs.expo.dev/push-notifications/sending-notifications-custom/) · [系统 Doze](https://developer.android.com/training/monitoring-device-state/doze-standby)。
- Expo Push 可替代直接 FCM，Android 仍需要用户控制的 Firebase 配置及相应服务端权限；还依赖 Expo 项目与额外中转。预算为零且无额外授权时维持关闭。[Expo 设置指南](https://docs.expo.dev/push-notifications/push-notifications-setup/)。
- 原生注册和发布必须绑定已确定的候选包名；不得把 Firebase 私密服务账号或本应用认证密钥放进 APK 或公共 CI。设备注册/撤销使用现有后端所有者认证，推送 token 私存，日志和公开证据遮蔽。通知载荷只用中性提示和事件 ID，详情必须经私有 API 重新读取。服务器根据静默、风险分类和消息+设备身份去重；收件回执不等同于设备展示，超时不无限重试。设计未实现或实测的部分不得标记通过。
- 单独验收：人工发一条明确标记的测试消息，先核服务端事件和站内信，再验证 Android 前台、后台、锁屏、权限拒绝和恢复、静默、点击后详情、断网/重启、失效 token 和注销；没有实际远程传输就记未验证。申请或配置 Firebase 项目、通知凭据以及设备接入均待用户单独授权。

## 手机短时盯盘（旧预览，已撤回）

用户确认到价提醒交给交易所。本节保留作旧预览记录；下一个候选构建移除此入口、服务和前台服务权限，不属于交付范围。

安卓候选版在「设置 → 手机短时盯盘」里可以选“达到或高于／达到或低于”、输入 USDT 数值、选择 30／60／120 分钟，再手动点开始。允许“短时盯盘状态”和“本机 BTC 价格提醒”通知后，通知栏可一键停止。若开始时新鲜报价已满足条件，会立即提醒一次并结束；正常达价也只提醒一次。行情过期、未来报价、错误品种、异常返回、断网均不触发，失败时退避重试。

它只读取 BingX BTC-USDT 永续的公开最新成交价，不改策略、不需要交易所帐号、后台服务器或其它凭据。它不替代八周期分析、后端全天监控或远程推送。用户强制停止、从最近任务划掉、重启或系统限制可结束本轮；不在后台自动重启，不要求关闭省电保护。到期或通知权限关闭也会结束。Android 15+ 的 [数据同步前台服务配额](https://developer.android.com/develop/background-work/services/fgs/timeout)仍适用。

真机清单（尚待验证）：手机通知允许/拒绝/关闭类别，锁屏后通知栏可见及可停止，断网后无误报；不同电池策略、划掉任务和强制停止后不开机自启。到价可设一个已满足的价位来验证本机通知，不涉及交易或向第三方发送通知。

## 前台实时行情（无需后端）

直连模式仅在 App 位于前台时订阅 BingX BTC-USDT 永续最新成交价。官方目标约 300ms，不承诺逐笔或和交易所 App 同一毫秒同步。已有好报价时不用每 5 秒额外轮询；推送静默、断开或格式校验失败时，使用原有经校验的 REST 刷新与退避，界面标明状态。过期报价隐藏。切后台、锁屏时关闭连接，不恢复到价提醒。完整分析与策略单仍遵守收盘、时间对齐及风控，不使用正在跳动的价格代替策略输入。
