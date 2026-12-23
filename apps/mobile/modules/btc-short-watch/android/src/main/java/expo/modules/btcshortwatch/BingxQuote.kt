package expo.modules.btcshortwatch

import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.URL
import javax.net.ssl.HttpsURLConnection

internal data class BingxQuote(val price: String, val time: Long)

internal object BingxPublicFeed {
  const val ENDPOINT = "https://open-api.bingx.com/openApi/swap/v2/quote/price?symbol=BTC-USDT"

  fun get(): BingxQuote? {
    val connection = URL(ENDPOINT).openConnection() as HttpsURLConnection
    return try {
      connection.instanceFollowRedirects = false
      connection.useCaches = false
      connection.connectTimeout = 5_000
      connection.readTimeout = 5_000
      connection.setRequestProperty("Accept", "application/json")
      if (connection.responseCode != 200) return null
      val payload = connection.inputStream.use { input ->
        val output = ByteArrayOutputStream()
        val buffer = ByteArray(1024)
        while (true) {
          val count = input.read(buffer)
          if (count == -1) break
          if (output.size() + count > 16_384) throw IOException("Response exceeds limit")
          output.write(buffer, 0, count)
        }
        output.toString(Charsets.UTF_8.name())
      }
      parse(payload)
    } finally {
      connection.disconnect()
    }
  }

  fun parse(payload: String): BingxQuote? {
    val body = JSONObject(payload)
    val code = body.opt("code")
    if (code !is Number || code.toDouble() != 0.0) return null
    val data = body.optJSONObject("data") ?: return null
    if (data.opt("symbol") != "BTC-USDT") return null
    val time = when (val field = data.opt("time")) {
      is Int -> field.toLong()
      is Long -> field
      else -> return null
    }
    val price = when (val field = data.opt("price")) {
      is String, is Number -> field.toString()
      else -> return null
    }
    if (WatchRule.price(price) == null) return null
    return BingxQuote(price, time)
  }
}
