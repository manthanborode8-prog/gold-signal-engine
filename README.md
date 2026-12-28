# Gold (XAUUSD) Signal Engine — GitHub Actions Edition

A lightweight, **leak-free**, regime-adaptive **BUY / SELL / NEUTRAL** probabilistic signal engine for **Gold (`XAUUSD` / `GC=F`)** designed to run automatically on **GitHub Actions** and publish a live dashboard via **GitHub Pages**.

> **Disclaimer:** This project is for **research and educational use only**. It outputs probabilistic directional estimates — **not financial advice**. No algorithm or model can guarantee gold prices or profits.

## What It Combines

| Component | Method | Purpose |
|---|---|---|
| **Regime Classifier** | ADX, Kaufman Efficiency Ratio, EMA alignment, causal BB/ATR percentiles | Detects `trending_up`, `trending_down`, `ranging`, `volatile`, or `quiet` and adapts ensemble weights & stop width |
| **Trend & Momentum** | EMA 12/26/50 stack, EMA slope, Wilder RSI, MACD histogram, +DI/-DI | Captures directional persistence |
| **Mean Reversion** | Bollinger `%B` & RSI extremes | Active in `ranging` regimes, dampened in strong trends |
| **Structure & Liquidity (ICT/SMC)** | Strictly confirmed swing highs/lows (no lookahead), BOS, liquidity sweeps, unfilled FVGs | Detects institutional breakouts and stop-hunts |
| **Opening Range Breakout (ORB)** | Asian-session range (00:00–06:59 UTC) breakout | Gold-specific London/NY breakout signal |
| **Macro Context** | Causal inverse `DXY` (`DX-Y.NYB`) & `US10Y` (`^TNX`) momentum | Flags USD/yield tailwinds and decorrelation conflicts |
| **Causal ML Probability** | Pure-NumPy L2-regularized Logistic Regression trained **only** on resolved past labels (`j + horizon <= t`) | Estimates `P(gold higher in N bars)` with zero future leakage |

Plus:
- **Gold-calibrated risk gates:** SL minimum (`max(2.50, 1.0×ATR, 1.5×ATR×regime_mult)`), rollover thin-liquidity warning (21:00–23:00 UTC), Asian quiet-session note, volatility dampener, and DXY conflict warning.
- **Walk-forward out-of-sample backtester:** fills at **next bar open**, deducts round-trip spread/slippage (default `$0.40/oz`), uses conservative SL-before-TP intrabar order, and reports win rate, profit factor, max drawdown, directional hit rate, ML Brier score, and comparison vs Buy & Hold.
- **Standalone GitHub Pages dashboard (`docs/index.html`):** zero-CDN dark/gold HTML report with SVG candlesticks, historical BUY/SELL arrows, equity curve, component breakdown, and recent log.
- **Optional Alerts:** Telegram or Discord webhooks configured through GitHub Repository Secrets.

## Project Structure

```text
gold-signal-engine/
├── .github/workflows/
│   ├── signal.yml          # Scheduled GitHub Actions bot (every 4h Mon-Fri + manual run)
│   └── test.yml            # Automated test suite
├── data/                   # Deterministic synthetic sample CSVs for offline testing
├── docs/index.html         # Generated GitHub Pages dashboard
├── reports/                # latest_signal.json, LATEST_SIGNAL.md, backtest_summary.json, signal_history.csv
├── src/gold_engine/        # Core engine (pure Python + NumPy; yfinance optional for live fetch)
└── tests/                  # Unit tests + explicit anti-lookahead verification
```

## Quick Start (Local)

```bash
pip install -r requirements.txt
pip install --no-deps -e .

# Live data from Yahoo Finance (GC=F + DXY + US10Y; or local MT5 if running)
python -m gold_engine.cli run --timeframe H1 --source auto --with-backtest --write-reports --build-docs

# Offline test using bundled synthetic sample CSVs
python -m gold_engine.cli run --source csv \
  --csv data/sample_xauusd_h1.csv \
  --dxy-csv data/sample_dxy_h1.csv \
  --us10y-csv data/sample_us10y_h1.csv \
  --with-backtest --write-reports --build-docs

# Walk-forward backtest JSON only
python -m gold_engine.cli backtest --timeframe H1 --source auto --spread-slippage 0.40

# Run tests
pytest -v
```

## Deploy on GitHub (Free)

1. **Create a GitHub repository** (e.g., `gold-signal-engine`) and push this folder:
   ```bash
   git init
   git add .
   git commit -m "feat: initial gold signal engine"
   git branch -M main
   git remote add origin https://github.com/<YOUR_USER>/gold-signal-engine.git
   git push -u origin main
   ```
2. **Enable Actions write permissions** (so the workflow can commit updated `reports/` and `docs/index.html`):
   - Repo **Settings → Actions → General → Workflow permissions → Read and write permissions**.
3. **Enable GitHub Pages** (for your live web dashboard):
   - Repo **Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: `main`, Folder: `/docs`**.
4. **Run it once manually:**
   - Go to **Actions → Gold Signal Engine → Run workflow**, choose `timeframe = H1`, `source = auto`.
   - After it finishes, inspect the **Job Summary**, `reports/LATEST_SIGNAL.md`, or your live GitHub Pages URL `https://<YOUR_USER>.github.io/gold-signal-engine/`.
5. **Optional — Telegram / Discord Alerts:**
   - Add Repository Secrets under **Settings → Secrets and variables → Actions**:
     - Telegram: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`
     - Discord: `DISCORD_WEBHOOK_URL`
   - Never commit tokens or webhook URLs to code.

## Data Source Notes

- On GitHub Actions (`--source auto`), the engine uses **Yahoo Finance** (`GC=F` COMEX gold futures proxy, plus `DX-Y.NYB` and `^TNX`). Yahoo futures quotes may be **~15 minutes delayed** and do not include your broker's live spread.
- On a local Windows machine running **MetaTrader 5** with `pip install MetaTrader5`, `--source auto` automatically upgrades to broker-exact `XAUUSD` bars.
- Always double-check red-folder USD events (CPI, NFP, FOMC, Powell) before acting on any signal.
