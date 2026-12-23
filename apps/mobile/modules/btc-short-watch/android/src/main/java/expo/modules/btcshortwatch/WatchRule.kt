package expo.modules.btcshortwatch

import java.math.BigDecimal

internal object WatchRule {
  private val pricePattern = Regex("""\d{1,12}(\.\d{1,12})?""")
  val durations = setOf(30, 60, 120)

  fun price(raw: String): BigDecimal? =
    if (pricePattern.matches(raw)) raw.toBigDecimalOrNull()?.takeIf { it.signum() > 0 } else null

  fun usable(timestamp: Long, now: Long): Boolean =
    timestamp > 1_500_000_000_000L && timestamp in (now - 15_000)..(now + 5_000)

  fun matches(direction: String, price: BigDecimal, target: BigDecimal): Boolean = when (direction) {
    "above" -> price >= target
    "below" -> price <= target
    else -> false
  }

  fun delay(failures: Int): Long = when (failures) {
    0 -> 5_000
    1 -> 10_000
    2 -> 20_000
    3 -> 40_000
    else -> 60_000
  }
}
