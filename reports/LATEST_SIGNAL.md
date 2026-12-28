# Gold (XAUUSD H1) — NEUTRAL

- **Bar time (UTC):** `2026-12-28T10:00:00+00:00`
- **Source:** `yfinance` (`GC=F`)
- **Price:** `$3610.90`
- **Signal:** **NEUTRAL** (Grade `NO_TRADE` | Score `-0.1514` | Confidence `34.9%`)
- **Regime:** `volatile` (ADX `13.4`, ER `0.09`, ATR `$15.53`)
- **Session:** London
- **ML P(up in horizon):** 59.3%

## Illustrative Trade Plan
- No active setup — stay flat until score crosses action threshold

## Ensemble Breakdown
| Component | Score | Weight | Notes |
|---|---:|---:|---|
| `trend` | `-0.76` | `16%` | EMA12/26/50 bearish stack (close 3610.90 vs EMA50 3626.29) |
| `momentum` | `-0.25` | `12%` | RSI 44.3, MACD hist -2.95, +DI/-DI 16.1/22.4 |
| `structure_liquidity` | `+0.00` | `26%` | No active BOS/sweep signal |
| `orb_breakout` | `+0.00` | `6%` | Inside ORB range (3597.50 - 3657.20) |
| `mean_reversion` | `+0.14` | `10%` | Mid-range (BB %B=0.22, RSI=44.3) |
| `macro_dxy_yield` | `-0.16` | `20%` | DXY +0.05% rising (bearish gold); US10Y +0.00% flat |
| `ml_probability` | `+0.19` | `10%` | Causal logistic P(up in 6 bars) = 59.3% |

## Risk Warnings
- Elevated gold volatility (ATR=15.53, 0.43% of price): widen SL or reduce size
- Yahoo GC=F futures proxy: ~15 min delayed and excludes broker spread
- Check USD economic calendar before trading (avoid 30m before / 60m after CPI, NFP, FOMC)

## Walk-Forward Out-of-Sample Backtest
- Bars evaluated: `479` (`2026-11-24` → `2026-12-28`)
- Trades: `30` (Win rate `26.7%`, Profit Factor `0.66`, Avg `-0.24R`)
- Strategy Return: `-5.29%` vs Buy & Hold: `-0.67%`
- Max Drawdown: `8.95%` | Directional Hit Rate: `38.6%`

---
*Probabilistic research and educational output only — not financial advice. No engine can guarantee market direction.*
