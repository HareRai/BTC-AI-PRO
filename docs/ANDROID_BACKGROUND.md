# Android 通知边界

前台每 5 秒同步，近期消息最多取 32 条，30 秒内按 ID 提醒，SecureStore 保留有限去重记录。通知用中性内容，点击后重新核对访问与目标。断网显示缓存状态，页面缓存只在内存中，重启重新获取。Android 13+ 先建渠道再请求权限，拒绝或撤销仍能查看站内信。系统渠道设置可能覆盖声音与振动。

退后台停止轮询。Doze、App Standby、厂商省电、进程终止和重启都会限制运行，不申请常驻或唤醒锁。关闭后无法靠此版本接收新的远程提醒。后端独立运行时保留站内信，后端停机时没有监控。真机需复测权限撤销、锁屏、断网切换、点击跳转、冷启动、重启和电耗。

参考 [Expo Notifications](https://docs.expo.dev/versions/latest/sdk/notifications/) 与 [Android 省电限制](https://developer.android.com/training/monitoring-device-state/doze-standby)。
