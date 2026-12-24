package expo.modules.btcquotecodec

import java.io.ByteArrayOutputStream
import java.util.zip.GZIPOutputStream
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class QuoteCodecTest {
  private fun ByteArray.asInput() = map { it.toInt() and 255 }
  private fun compress(text: String) = ByteArrayOutputStream().also { out ->
    GZIPOutputStream(out).use { it.write(text.toByteArray(Charsets.UTF_8)) }
  }.toByteArray().asInput()

  @Test fun decodesCompressedMessagesAndPlainBinaryHeartbeat() {
    assertEquals("""{"c":"65000.01"}""", QuoteCodec.decode(compress("""{"c":"65000.01"}""")))
    assertEquals("Ping", QuoteCodec.decode("Ping".toByteArray().asInput()))
    assertEquals("Ping", QuoteCodec.decode(compress("Ping")))
  }

  @Test fun rejectsOutOfBoundsAndMalformedFrames() {
    assertNull(QuoteCodec.decode(emptyList()))
    assertNull(QuoteCodec.decode(listOf(256)))
    assertNull(QuoteCodec.decode(listOf(0x1f, 0x8b) + List(10) { 0 }))
    assertNull(QuoteCodec.decode(List(8193) { 65 }))
    assertNull(QuoteCodec.decode(compress("a".repeat(8193))))
    assertNull(QuoteCodec.decode(listOf(0xff, 0xff)))
  }
}
