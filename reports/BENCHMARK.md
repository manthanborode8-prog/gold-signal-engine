# Gold (XAUUSD) Multi-Timeframe & Filter Benchmark

- **Round-trip spread/slippage cost:** `$0.40/oz`
- **Forward horizon:** `6 bars`
- **Evaluation:** strict walk-forward out-of-sample, next-bar-open fill, SL-before-TP intrabar order

## Datasets
| TF | Source | Bars | Range | DXY Bars | US10Y Bars | Warmup |
|---|---|---:|---|---:|---:|---:|
| `H1` | `yfinance` | 2400 | `2026-07-29` → `2026-12-28` | 2400 | 2400 | 220 |
| `H4` | `yfinance` | 1400 | `2026-01-28` → `2026-12-28` | 1400 | 1196 | 220 |
| `D1` | `yfinance` | 900 | `2023-06-01` → `2026-12-28` | 900 | 900 | 180 |

## Out-of-Sample Results
| TF | Preset | Trades | Win% | PF | Avg R | Return% | B&H% | MaxDD% | Hit% | Sharpe |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `H1` | `baseline` | 125 | 35.2% | 0.83 | -0.105 | -8.64% | -18.81% | 12.52% | 47.0% | -0.95 |
| `H1` | `no_volatile` | 120 | 35.8% | 0.90 | -0.061 | -4.24% | -18.81% | 10.38% | 47.3% | -0.40 |
| `H1` | `active_sessions` | 98 | 33.7% | 0.76 | -0.150 | -11.29% | -18.81% | 12.11% | 49.8% | -1.70 |
| `H1` | `htf_aligned` | 86 | 39.5% | 1.09 | +0.049 | +6.22% | -18.81% | 6.93% | 50.8% | 1.02 |
| `H1` | `strict_ab` | 43 | 37.2% | 0.92 | -0.047 | -1.87% | -18.81% | 4.97% | 53.2% | -0.33 |
| `H1` | `trending_only` | 52 | 50.0% | 1.43 | +0.206 | +10.85% | -18.81% | 4.83% | 52.8% | 1.93 |
| `H1` | `trend_macro_ablation` | 128 | 44.5% | 1.41 | +0.213 | +25.36% | -18.81% | 6.65% | 52.4% | 2.51 |
| `H4` | `baseline` | 74 | 48.6% | 1.23 | +0.110 | +2.79% | -19.73% | 5.45% | 47.3% | 0.64 |
| `H4` | `no_volatile` | 74 | 48.6% | 1.22 | +0.111 | +4.16% | -19.73% | 5.63% | 47.0% | 0.87 |
| `H4` | `active_sessions` | 69 | 46.4% | 1.02 | +0.012 | -3.98% | -19.73% | 8.23% | 49.0% | -0.84 |
| `H4` | `htf_aligned` | 57 | 50.9% | 1.47 | +0.210 | +8.51% | -19.73% | 5.10% | 49.3% | 2.11 |
| `H4` | `strict_ab` | 40 | 45.0% | 1.15 | +0.075 | +1.86% | -19.73% | 4.35% | 49.7% | 0.63 |
| `H4` | `trending_only` | 39 | 43.6% | 1.12 | +0.062 | +2.14% | -19.73% | 4.84% | 45.5% | 0.70 |
| `H4` | `trend_macro_ablation` | 87 | 47.1% | 1.33 | +0.166 | +11.65% | -19.73% | 5.21% | 51.8% | 1.92 |
| `D1` | `baseline` | 64 | 50.0% | 1.57 | +0.260 | +13.08% | +78.58% | 5.99% | 56.1% | 2.78 |
| `D1` | `no_volatile` | 64 | 50.0% | 1.54 | +0.252 | +13.59% | +78.58% | 5.06% | 54.7% | 2.80 |
| `D1` | `active_sessions` | 64 | 50.0% | 1.57 | +0.260 | +13.08% | +78.58% | 5.99% | 56.1% | 2.78 |
| `D1` | `htf_aligned` | 58 | 46.6% | 1.39 | +0.187 | +8.03% | +78.58% | 5.99% | 56.4% | 1.94 |
| `D1` | `strict_ab` | 43 | 55.8% | 2.11 | +0.454 | +18.75% | +78.58% | 3.85% | 54.1% | 5.04 |
| `D1` | `trending_only` | 36 | 50.0% | 1.65 | +0.302 | +11.10% | +78.58% | 4.73% | 51.9% | 3.53 |
| `D1` | `trend_macro_ablation` | 67 | 47.8% | 1.83 | +0.353 | +21.23% | +78.58% | 6.73% | 59.6% | 3.98 |

## Preset Definitions
- `baseline`: original untuned ensemble across all regimes & sessions
- `no_volatile`: skip trades when regime is `volatile`
- `active_sessions`: skip Asian & rollover hours (intraday only)
- `htf_aligned`: require price & EMA50 aligned with EMA200
- `strict_ab`: `no_volatile` + `active_sessions` + `htf_aligned` + no strong DXY/US10Y conflict + Grade A/B only
- `trending_only`: only `trending_up` / `trending_down` regimes with HTF EMA200 alignment
- `trend_macro_ablation`: Trend + Momentum + Structure + Macro only (mean-reversion/ORB/ML disabled)

---
*Note: Small trade counts can look misleadingly good or bad due to variance. Treat positive rows as hypotheses to validate forward on paper trading before risking capital.*
