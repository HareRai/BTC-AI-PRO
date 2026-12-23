package expo.modules.btcshortwatch

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.SystemClock
import java.math.BigDecimal
import java.util.concurrent.Executors

class ShortWatchService : Service() {
  companion object {
    internal const val START = "btcshortwatch.start"
    private const val STOP = "btcshortwatch.stop"
    private const val RUN_CHANNEL = "btc-short-watch-running-v1"
    private const val HIT_CHANNEL = "btc-short-watch-price-v1"
    private const val RUN_ID = 7018
    private const val HIT_ID = 7019

    @Volatile private var state: Map<String, Any?> = mapOf("state" to "idle", "message" to "尚未开始")
    internal fun status() = state
    internal fun active() = state["state"] == "running"

    internal fun prepareNotifications(context: Context): Boolean {
      val manager = context.getSystemService(NotificationManager::class.java) ?: return false
      if (Build.VERSION.SDK_INT >= 33 &&
        context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
      ) return false
      if (!manager.areNotificationsEnabled()) return false
      if (Build.VERSION.SDK_INT >= 26) {
        manager.createNotificationChannel(NotificationChannel(RUN_CHANNEL, "短时盯盘状态", NotificationManager.IMPORTANCE_LOW))
        manager.createNotificationChannel(NotificationChannel(HIT_CHANNEL, "本机 BTC 价格提醒", NotificationManager.IMPORTANCE_DEFAULT))
        if (listOf(RUN_CHANNEL, HIT_CHANNEL).any {
            manager.getNotificationChannel(it)?.importance == NotificationManager.IMPORTANCE_NONE
          }) return false
      }
      return true
    }
  }

  private val ui = Handler(Looper.getMainLooper())
  private val worker = Executors.newSingleThreadExecutor()
  private var running = false
  private var failures = 0
  private var expires = 0L
  private var direction = ""
  private var lastQuote = 0L
  private lateinit var target: BigDecimal
  private val notifications by lazy { requireNotNull(getSystemService(NotificationManager::class.java)) }
  private val finishOnTime = Runnable { end("expired", "本轮已到时，盯盘已停止") }
  private val poll = Runnable {
    if (running) {
      if (SystemClock.elapsedRealtime() >= expires) {
        end("expired", "本轮已到时，盯盘已停止")
      } else {
        worker.execute {
          val quote = try { BingxPublicFeed.get() } catch (_: Exception) { null }
          ui.post { consume(quote) }
        }
      }
    }
  }

  override fun onBind(intent: Intent?): IBinder? = null

  override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
    if (intent?.action == STOP) {
      end("stopped", "已停止盯盘")
      return START_NOT_STICKY
    }
    if (running) return START_NOT_STICKY
    if (intent?.action != START) {
      stopSelf()
      return START_NOT_STICKY
    }
    val threshold = WatchRule.price(intent.getStringExtra("target").orEmpty())
    val side = intent.getStringExtra("direction").orEmpty()
    val minutes = intent.getIntExtra("minutes", 0)
    if (threshold == null || side !in setOf("above", "below") || minutes !in WatchRule.durations) {
      end("unavailable", "设置无效，未开始盯盘")
      return START_NOT_STICKY
    }

    try {
      if (!prepareNotifications(this)) {
        end("unavailable", "通知不可用，未开始盯盘")
        return START_NOT_STICKY
      }
      val announcement = notification(RUN_CHANNEL, "BTC 短时盯盘", "正在连接 BingX", true)
      if (Build.VERSION.SDK_INT >= 29) {
        startForeground(RUN_ID, announcement, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
      } else {
        startForeground(RUN_ID, announcement)
      }
    } catch (_: RuntimeException) {
      end("unavailable", "安卓未允许启动盯盘")
      return START_NOT_STICKY
    }
    target = threshold
    direction = side
    lastQuote = 0L
    failures = 0
    running = true
    expires = SystemClock.elapsedRealtime() + minutes * 60_000L
    state = mapOf("state" to "running", "message" to "正在连接 BingX")
    notifications.cancel(HIT_ID)
    ui.postDelayed(finishOnTime, minutes * 60_000L)
    ui.post(poll)
    return START_NOT_STICKY
  }

  private fun consume(quote: BingxQuote?) {
    if (!running) return
    if (SystemClock.elapsedRealtime() >= expires) {
      end("expired", "本轮已到时，盯盘已停止")
      return
    }
    if (!prepareNotifications(this)) {
      end("unavailable", "通知权限或类别已关闭，盯盘已停止")
      return
    }
    var message = "行情不可用，正在重试"
    var sample: BingxQuote? = null
    if (quote != null && WatchRule.usable(quote.time, System.currentTimeMillis()) && quote.time >= lastQuote) {
      val price = WatchRule.price(quote.price)
      if (price != null) {
        if (WatchRule.matches(direction, price, target)) {
          val shown = try {
            notifications.notify(HIT_ID, notification(HIT_CHANNEL, "BTC 已到设定价位", "${quote.price} USDT · BingX", false))
            true
          } catch (_: SecurityException) { false }
          end(if (shown) "hit" else "unavailable", if (shown) "价位已到，本轮结束" else "通知不可用，本轮已停止")
          return
        }
        lastQuote = quote.time
        sample = quote
        message = "正在盯盘 · BingX"
      }
    }
    failures = if (sample == null) (failures + 1).coerceAtMost(4) else 0
    state = mapOf("state" to "running", "message" to message, "price" to sample?.price, "time" to sample?.time)
    try {
      notifications.notify(RUN_ID, notification(RUN_CHANNEL, "BTC 短时盯盘", message, true))
    } catch (_: SecurityException) {
      end("unavailable", "通知不可用，盯盘已停止")
      return
    }
    ui.postDelayed(poll, WatchRule.delay(failures))
  }

  private fun notification(channel: String, title: String, body: String, ongoing: Boolean): Notification {
    @Suppress("DEPRECATION")
    val out = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, channel) else Notification.Builder(this)
    out.setSmallIcon(android.R.drawable.ic_popup_reminder)
      .setContentTitle(title).setContentText(body).setVisibility(Notification.VISIBILITY_PRIVATE)
      .setOnlyAlertOnce(true).setOngoing(ongoing).setAutoCancel(!ongoing)
    packageManager.getLaunchIntentForPackage(packageName)?.let {
      out.setContentIntent(PendingIntent.getActivity(this, 0, it, PendingIntent.FLAG_IMMUTABLE))
    }
    if (ongoing) {
      val stop = Intent(this, ShortWatchService::class.java).setAction(STOP)
      out.addAction(Notification.Action.Builder(null, "停止盯盘",
        PendingIntent.getService(this, 1, stop, PendingIntent.FLAG_IMMUTABLE)).build())
    }
    return out.build()
  }

  private fun end(reason: String, message: String) {
    running = false
    state = mapOf("state" to reason, "message" to message)
    ui.removeCallbacksAndMessages(null)
    stopForeground(STOP_FOREGROUND_REMOVE)
    stopSelf()
  }

  override fun onTimeout(startId: Int, fgsType: Int) {
    end("expired", "已达安卓后台时长限制，盯盘已停止")
  }

  override fun onDestroy() {
    if (running) {
      running = false
      state = mapOf("state" to "stopped", "message" to "盯盘已停止")
    }
    ui.removeCallbacksAndMessages(null)
    worker.shutdownNow()
    stopForeground(STOP_FOREGROUND_REMOVE)
    super.onDestroy()
  }
}
