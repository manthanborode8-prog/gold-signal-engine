# Gold (XAUUSD H1) — NEUTRAL

> **Notice:** Generated from **synthetic demo data**. Configure `--source auto` (default in GitHub Actions) for live Yahoo Finance `GC=F` / MT5 data.

- **Bar time (UTC):** `2026-10-16T23:00:00+00:00`
- **Source:** `csv` (`sample_xauusd_h1.csv`)
- **Price:** `$3050.83`
- **Signal:** **NEUTRAL** (Grade `NO_TRADE` | Score `+0.1933` | Confidence `30.7%`)
- **Regime:** `volatile` (ADX `19.5`, ER `0.03`, ATR `$17.18`)
- **Session:** Asian
- **ML P(up in horizon):** 68.9%

## Illustrative Trade Plan
- No active setup — stay flat until score crosses action threshold

## Ensemble Breakdown
| Component | Score | Weight | Notes |
|---|---:|---:|---|
| `trend` | `+0.75` | `16%` | EMA12/26/50 bullish stack (close 3050.83 vs EMA50 3026.96) |
| `momentum` | `+0.04` | `12%` | RSI 52.4, MACD hist -3.07, +DI/-DI 26.8/23.5 |
| `structure_liquidity` | `+0.15` | `26%` | Bullish HH/HL structure (3017.08 -> 3104.30) |
| `orb_breakout` | `+0.65` | `6%` | Bullish ORB breakout above 3047.55 |
| `mean_reversion` | `+0.00` | `10%` | Mid-range (BB %B=0.50, RSI=52.4) |
| `macro_dxy_yield` | `-0.23` | `20%` | DXY +0.37% rising (bearish gold); US10Y +0.50% rising |
| `ml_probability` | `+0.38` | `10%` | Causal logistic P(up in 6 bars) = 68.9% |

## Risk Warnings
- Asian session: lower liquidity outside London/NY hours
- Elevated gold volatility (ATR=17.18, 0.56% of price): widen SL or reduce size
- Check USD economic calendar before trading (avoid 30m before / 60m after CPI, NFP, FOMC)

## Walk-Forward Out-of-Sample Backtest
- Bars evaluated: `479` (`2026-09-21` → `2026-10-16`)
- Trades: `32` (Win rate `50.0%`, Profit Factor `1.45`, Avg `+0.23R`)
- Strategy Return: `+7.97%` vs Buy & Hold: `-8.14%`
- Max Drawdown: `5.85%` | Directional Hit Rate: `62.2%`

---
*Probabilistic research and educational output only — not financial advice. No engine can guarantee market direction.*
