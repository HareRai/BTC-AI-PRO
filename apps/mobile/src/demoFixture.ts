// Generated from the existing synthetic backend test_strategy.sample(0, 1) and ticket(0, 1).
// Price-like values are normalized to demonstration points (synthetic quote = 100); never USDT.
export const fixture = {
  "frames": [
    {
      "period": "1m",
      "direction": "偏多",
      "rsi": 35,
      "adx": 32
    },
    {
      "period": "5m",
      "direction": "偏多",
      "rsi": 35,
      "adx": 32
    },
    {
      "period": "15m",
      "direction": "偏多",
      "rsi": 35,
      "adx": 32
    },
    {
      "period": "30m",
      "direction": "偏多",
      "rsi": 35,
      "adx": 32
    },
    {
      "period": "1h",
      "direction": "偏多",
      "rsi": 35,
      "adx": 32
    },
    {
      "period": "4h",
      "direction": "偏多",
      "rsi": 35,
      "adx": 32
    },
    {
      "period": "1d",
      "direction": "偏多",
      "rsi": 35,
      "adx": 32
    },
    {
      "period": "1w",
      "direction": "偏多",
      "rsi": 35,
      "adx": 32
    }
  ],
  "plan": {
    "name": "趋势跟随",
    "direction": "做多",
    "entry": [
      99.9,
      100.1
    ],
    "stop": 99.0,
    "targets": [
      101.75,
      102.58,
      103.4
    ],
    "r": 1.66,
    "validFor": 14
  }
} as const;
