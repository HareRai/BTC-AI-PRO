package expo.modules.btcquotecodec

import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.util.zip.GZIPInputStream

class BtcQuoteCodecModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("BtcQuoteCodec")
    Function("decode") { input: List<Int> -> QuoteCodec.decode(input) }
  }
}

internal object QuoteCodec {
  private const val MAX_INPUT = 8192
  private const val MAX_OUTPUT = 8192

  fun decode(input: List<Int>): String? {
    if (input.isEmpty() || input.size > MAX_INPUT || input.any { it !in 0..255 }) return null
    return try {
      val bytes = ByteArray(input.size) { input[it].toByte() }
      val body = if (input.size >= 2 && input[0] == 0x1f && input[1] == 0x8b) {
        GZIPInputStream(ByteArrayInputStream(bytes)).use { stream ->
          val output = ByteArrayOutputStream()
          val chunk = ByteArray(512)
          while (true) {
            val read = stream.read(chunk)
            if (read == -1) break
            if (output.size() + read > MAX_OUTPUT) return null
            output.write(chunk, 0, read)
          }
          output.toByteArray()
        }
      } else bytes
      Charsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(body)).toString()
    } catch (_: Exception) {
      null
    }
  }
}
