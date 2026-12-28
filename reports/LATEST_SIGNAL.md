# Gold (XAUUSD H4) — SELL

- **Bar time (UTC):** `2026-12-28T08:00:00+00:00`
- **Source:** `yfinance` (`GC=F`)
- **Price:** `$3611.00`
- **Signal:** **SELL** (Grade `A` | Score `-0.5451` | Confidence `76.3%`)
- **Regime:** `ranging` (ADX `24.7`, ER `0.12`, ATR `$26.50`)
- **Session:** London
- **ML P(up in horizon):** 54.6%

## Illustrative Trade Plan
- Entry: `$3611.00` | SL: `$3646.77` (`$35.77` risk) | TP1: `$3539.46` (2.0R) | TP2: `$3503.69` (3.0R)
- Management tip (`partial_1r`): book 50% at 1R (`$3575.23`), move SL to breakeven, let runner target TP2 (3R)
- Suggested Lots (`0.80%` of `$10,000`): `0.02`
- Invalidation: Close above 3646.77 invalidates bearish setup

## Ensemble Breakdown
| Component | Score | Weight | Notes |
|---|---:|---:|---|
| `trend` | `-0.81` | `40%` | EMA12/26/50 bearish stack (close 3611.00 vs EMA50 3656.69) |
| `momentum` | `-0.31` | `20%` | RSI 42.5, MACD hist +0.55, +DI/-DI 13.5/24.5 |
| `structure_liquidity` | `-0.35` | `25%` | Bearish LH/LL structure (3663.40 -> 3581.60) |
| `orb_breakout` | `+0.00` | `0%` | ORB range building / N/A |
| `mean_reversion` | `+0.00` | `0%` | Mid-range (BB %B=0.33, RSI=42.5) |
| `macro_dxy_yield` | `-0.47` | `15%` | DXY +0.13% rising (bearish gold); US10Y +0.36% rising |
| `ml_probability` | `+0.09` | `0%` | Causal logistic P(up in 6 bars) = 54.6% |

## Risk Warnings
- Yahoo GC=F futures proxy: ~15 min delayed and excludes broker spread
- Check USD economic calendar before trading (avoid 30m before / 60m after CPI, NFP, FOMC)

## Walk-Forward Out-of-Sample Backtest
- Bars evaluated: `1279` (`2026-03-03` → `2026-12-28`)
- Trades: `82` (Win rate `53.7%`, Profit Factor `1.29`, Avg `+0.13R`)
- Strategy Return: `+8.76%` vs Buy & Hold: `-32.39%`
- Max Drawdown: `7.53%` | Directional Hit Rate: `52.1%`

---
*Probabilistic research and educational output only — not financial advice. No engine can guarantee market direction.*
