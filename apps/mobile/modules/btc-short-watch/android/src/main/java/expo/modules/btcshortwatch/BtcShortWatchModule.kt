package expo.modules.btcshortwatch

import android.content.Intent
import android.os.Build
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

class BtcShortWatchModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("BtcShortWatch")

    Function("status") { ShortWatchService.status() }

    Function("start") { target: String, direction: String, minutes: Int ->
      val activity = appContext.currentActivity
        ?: return@Function "请打开 App 再开始"
      if (!activity.hasWindowFocus()) return@Function "请在当前页面手动开始"
      if (!ShortWatchService.prepareNotifications(activity)) {
        return@Function "请先允许通知，并打开短时盯盘和价格提醒的通知类别"
      }
      if (WatchRule.price(target) == null || direction !in setOf("above", "below")
        || minutes !in WatchRule.durations) return@Function "价位、方向或时长无效"
      if (ShortWatchService.active()) return@Function "已有一轮盯盘，请先停止"

      val intent = Intent(activity, ShortWatchService::class.java).apply {
        action = ShortWatchService.START
        putExtra("target", target)
        putExtra("direction", direction)
        putExtra("minutes", minutes)
      }
      try {
        if (Build.VERSION.SDK_INT >= 26) activity.startForegroundService(intent)
        else activity.startService(intent)
        null
      } catch (_: IllegalStateException) {
        "系统暂不允许启动，请回到 App 再试"
      } catch (_: SecurityException) {
        "系统拒绝启动，请检查通知权限"
      }
    }

    Function("stop") {
      val activity = appContext.currentActivity ?: return@Function false
      activity.stopService(Intent(activity, ShortWatchService::class.java))
    }
  }
}
