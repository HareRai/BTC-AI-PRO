package expo.modules.btcshortwatch

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class WatchRuleTest {
  @Test fun rejectsBadPrices() {
    for (x in listOf("", "-1", "0", "0.000", "NaN", "Infinity", "1e4", " 23 ", "8654321000000"))
      assertNull(x, WatchRule.price(x))
  }

  @Test fun inclusiveBoundariesUseExactDecimal() {
    val target = requireNotNull(WatchRule.price("65123.123456789012"))
    val below = requireNotNull(WatchRule.price("65123.123456789011"))
    val above = requireNotNull(WatchRule.price("65123.123456789013"))
    assertTrue(WatchRule.matches("above", target, target))
    assertTrue(WatchRule.matches("below", target, target))
    assertFalse(WatchRule.matches("above", below, target))
    assertFalse(WatchRule.matches("below", above, target))
    assertFalse(WatchRule.matches("invalid", above, target))
  }

  @Test fun staleAndFutureQuotesFailClosed() {
    val now = 1_800_000_000_000L
    assertTrue(WatchRule.usable(now - 15_000, now))
    assertFalse(WatchRule.usable(now - 15_001, now))
    assertTrue(WatchRule.usable(now + 5_000, now))
    assertFalse(WatchRule.usable(now + 5_001, now))
    assertFalse(WatchRule.usable(123, now))
  }

  @Test fun boundedLocalPollingAndSessionDuration() {
    assertEquals(setOf(30, 60, 120), WatchRule.durations)
    assertEquals(listOf(5_000L, 10_000L, 20_000L, 40_000L, 60_000L, 60_000L),
      (0..5).map(WatchRule::delay))
  }
}
