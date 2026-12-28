# Gold (XAUUSD H4) — SELL

- **Bar time (UTC):** `2026-12-28T08:00:00+00:00`
- **Source:** `yfinance` (`GC=F`)
- **Price:** `$3610.30`
- **Signal:** **SELL** (Grade `A` | Score `-0.5493` | Confidence `76.7%`)
- **Regime:** `ranging` (ADX `24.7`, ER `0.12`, ATR `$26.50`)
- **Session:** London
- **ML P(up in horizon):** 56.1%

## Illustrative Trade Plan
- Entry: `$3610.30` | SL: `$3646.07` (`$35.77` risk) | TP1: `$3538.76` (2.0R) | TP2: `$3502.99` (3.0R)
- Management tip (`partial_1r`): book 50% at 1R (`$3574.53`), move SL to breakeven, let runner target TP2 (3R)
- Suggested Lots (`0.80%` of `$10,000`): `0.02`
- Invalidation: Close above 3646.07 invalidates bearish setup

## Ensemble Breakdown
| Component | Score | Weight | Notes |
|---|---:|---:|---|
| `trend` | `-0.82` | `40%` | EMA12/26/50 bearish stack (close 3610.30 vs EMA50 3656.68) |
| `momentum` | `-0.32` | `20%` | RSI 42.3, MACD hist +0.50, +DI/-DI 13.5/24.5 |
| `structure_liquidity` | `-0.35` | `25%` | Bearish LH/LL structure (3663.40 -> 3581.60) |
| `orb_breakout` | `+0.00` | `0%` | ORB range building / N/A |
| `mean_reversion` | `+0.00` | `0%` | Mid-range (BB %B=0.32, RSI=42.3) |
| `macro_dxy_yield` | `-0.48` | `15%` | DXY +0.13% rising (bearish gold); US10Y +0.44% rising |
| `ml_probability` | `+0.12` | `0%` | Causal logistic P(up in 6 bars) = 56.1% |

## Risk Warnings
- Yahoo GC=F futures proxy: ~15 min delayed and excludes broker spread
- Check USD economic calendar before trading (avoid 30m before / 60m after CPI, NFP, FOMC)

## Walk-Forward Out-of-Sample Backtest
- Bars evaluated: `1279` (`2026-02-26` → `2026-12-28`)
- Trades: `84` (Win rate `52.4%`, Profit Factor `1.30`, Avg `+0.14R`)
- Strategy Return: `+8.16%` vs Buy & Hold: `-30.60%`
- Max Drawdown: `7.55%` | Directional Hit Rate: `52.5%`

---
*Probabilistic research and educational output only — not financial advice. No engine can guarantee market direction.*
