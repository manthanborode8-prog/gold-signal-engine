# Gold (XAUUSD) Strict MT5 Signal Engine

A **MetaTrader 5 (MT5)-first**, leak-free gold (`XAUUSD`) `BUY / SELL / NEUTRAL` calculation engine designed for a **Windows PC** connected to your own broker's MT5 terminal (demo account is enough).

> **Disclaimer:** Price can be exact from your broker's MT5; `BUY / SELL` is strictly a probabilistic calculation — **not** a guarantee and **not** financial advice.

## Key Safeguards Built In

1. **Strict MT5-only default (`--source mt5`)** — NO silent fallback to Yahoo `GC=F` futures. If MT5 is closed, logged out, or the symbol isn't in Market Watch, the engine stops with a clear error. (`--source yfinance` exists only as an explicit flag for cloud research.)
2. **Closed candles only** — reads MT5 via `copy_rates_from_pos(..., start_pos=1, ...)` and filters trailing unclosed UTC candles so forming candles never trigger premature signals.
3. **Broker server time → UTC fix** — MT5 returns bar/tick epochs in broker server time (commonly UTC+2 / UTC+3). The engine converts timestamps to true UTC using either `--server-utc-offset <HOURS>` or auto-detection against UTC rounded to 15 min.
4. **Single price source on the dashboard** — `gold-api.com` is removed. Local mode (`gold-engine serve`) serves `docs/` and streams **only your MT5 Bid/Ask/Spread tick** via `/api/live`.
5. **Live `STALE` warnings** — flags old closed bars, stale ticks (>120s), disconnected MT5, and weekend market closures in both `LATEST_SIGNAL.md` and a prominent red dashboard banner.
6. **Test data strictly separated** — no `data/` sample CSVs or demo modes exist in production code. Test math fixtures live exclusively inside `tests/fixtures.py`, and `_append_history()` refuses `csv`/test rows.
7. **Transparent macro labelling** — checks broker MT5 first for DXY/US10Y; if missing in MT5, loads them from Yahoo Finance and labels them **`delayed Yahoo`** everywhere.

## Requirements

- **Windows PC** (MT5 Python API runs on Windows only — **cannot** run on GitHub Actions)
- **Broker MetaTrader 5 terminal** installed and logged in (demo account is fine)
- **Python 3.10+**

## Quick Start (One-Click on Windows)

1. Open your broker's **MetaTrader 5** terminal and log in.
2. Enable your gold symbol in **Market Watch** (e.g. `XAUUSD`, `XAUUSDm`, `GOLD`).
3. Double-click **`RUN_LOCAL.bat`** (creates `.venv`, installs dependencies + `MetaTrader5`, runs strict MT5 on closed `H4` candles, and launches the live dashboard at `http://127.0.0.1:8765/`).

## Manual CLI Usage

```powershell
pip install -r requirements.txt
pip install MetaTrader5
pip install --no-deps -e .

# Strict MT5 run on closed H4 candles
python -m gold_engine.cli run `
  --source mt5 `
  --mt5-symbol XAUUSDm `
  --server-utc-offset 2 `
  --timeframe H4 `
  --bars 1400 `
  --preset trend_macro_ablation `
  --exit-mode partial_1r `
  --with-backtest --write-reports --build-docs

# Serve dashboard locally with live MT5 /api/live ticks (Bid/Ask/Spread)
python -m gold_engine.cli serve --docs-dir docs --mt5-symbol XAUUSDm --server-utc-offset 2

# Run test suite
pytest -v
```
*(Omit `--server-utc-offset` to auto-detect from a fresh MT5 tick, or set it explicitly when running on weekends / closed market.)*
