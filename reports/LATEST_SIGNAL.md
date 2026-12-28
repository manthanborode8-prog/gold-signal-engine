# Gold (XAUUSD H4) — SELL

- **Bar time (UTC):** `2026-12-28T08:00:00+00:00`
- **Source:** `yfinance` (`GC=F`)
- **Price:** `$3612.20`
- **Signal:** **SELL** (Grade `A` | Score `-0.5252` | Confidence `74.7%`)
- **Regime:** `ranging` (ADX `24.7`, ER `0.11`, ATR `$26.50`)
- **Session:** London
- **ML P(up in horizon):** 52.7%

## Illustrative Trade Plan
- Entry: `$3612.20` | SL: `$3647.97` (`$35.77` risk) | TP1: `$3540.66` (2.0R) | TP2: `$3504.89` (3.0R)
- Suggested Lots (`0.80%` of `$10,000`): `0.02`
- Invalidation: Close above 3647.97 invalidates bearish setup

## Ensemble Breakdown
| Component | Score | Weight | Notes |
|---|---:|---:|---|
| `trend` | `-0.81` | `40%` | EMA12/26/50 bearish stack (close 3612.20 vs EMA50 3656.74) |
| `momentum` | `-0.29` | `20%` | RSI 42.8, MACD hist +0.63, +DI/-DI 13.5/24.5 |
| `structure_liquidity` | `-0.35` | `25%` | Bearish LH/LL structure (3663.40 -> 3581.60) |
| `orb_breakout` | `+0.00` | `0%` | ORB range building / N/A |
| `mean_reversion` | `+0.00` | `0%` | Mid-range (BB %B=0.35, RSI=42.8) |
| `macro_dxy_yield` | `-0.37` | `15%` | DXY +0.07% rising (bearish gold); US10Y +0.36% rising |
| `ml_probability` | `+0.05` | `0%` | Causal logistic P(up in 6 bars) = 52.7% |

## Risk Warnings
- Yahoo GC=F futures proxy: ~15 min delayed and excludes broker spread
- Check USD economic calendar before trading (avoid 30m before / 60m after CPI, NFP, FOMC)

## Walk-Forward Out-of-Sample Backtest
- Bars evaluated: `1279` (`2026-03-03` → `2026-12-28`)
- Trades: `88` (Win rate `44.3%`, Profit Factor `1.31`, Avg `+0.17R`)
- Strategy Return: `+13.71%` vs Buy & Hold: `-32.36%`
- Max Drawdown: `9.82%` | Directional Hit Rate: `52.1%`

---
*Probabilistic research and educational output only — not financial advice. No engine can guarantee market direction.*
