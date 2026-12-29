"""Command-line interface and local MT5 live-tick server for the gold signal engine."""

from __future__ import annotations

import argparse
import csv
import functools
import json
import threading
import time
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .backtest import run_walk_forward_backtest
from .benchmark import (
    get_preset_config,
    render_benchmark_markdown,
    render_exit_experiment_markdown,
    run_benchmark,
    run_exit_experiment,
)
from .dashboard import write_dashboard
from .data import fetch_mt5_live_tick, load_market_data
from .engine import EngineConfig, generate_latest_signal
from .live_desk import fetch_mt5_candles_payload, fetch_mt5_desk_snapshot
from .models import BacktestSummary, SignalResult
from .notify import format_signal_message, send_notifications

HISTORY_FIELDS = [
    "generated_at",
    "bar_time",
    "symbol",
    "broker_symbol",
    "timeframe",
    "source",
    "macro_source",
    "server_utc_offset_hours",
    "is_stale",
    "price",
    "action",
    "grade",
    "raw_score",
    "confidence",
    "ml_prob_up",
    "regime",
    "entry",
    "stop_loss",
    "take_profit_1",
]

ALLOWED_HISTORY_SOURCES = {"mt5", "yfinance", "yahoo_http"}


def _append_history(history_path: Path, signal: SignalResult) -> list[dict[str, str]]:
    """Append real market signals only; never pollute history with CSV or unit-test rows."""
    history_path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, str]] = []
    if history_path.exists():
        with history_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                if row.get("source") in ALLOWED_HISTORY_SOURCES:
                    rows.append({k: row.get(k, "") for k in HISTORY_FIELDS})

    if signal.source not in ALLOWED_HISTORY_SOURCES:
        return rows

    tp = signal.trade_plan
    new_row = {
        "generated_at": signal.generated_at,
        "bar_time": signal.bar_time,
        "symbol": signal.symbol,
        "broker_symbol": signal.broker_symbol,
        "timeframe": signal.timeframe,
        "source": signal.source,
        "macro_source": signal.macro_source,
        "server_utc_offset_hours": (
            f"{signal.server_utc_offset_hours:+.2f}" if signal.server_utc_offset_hours is not None else ""
        ),
        "is_stale": "true" if signal.is_stale else "false",
        "price": f"{signal.price:.2f}",
        "action": signal.action,
        "grade": signal.grade,
        "raw_score": f"{signal.raw_score:+.4f}",
        "confidence": f"{signal.confidence:.4f}",
        "ml_prob_up": f"{signal.ml_prob_up:.4f}" if signal.ml_prob_up is not None else "",
        "regime": signal.regime.regime,
        "entry": f"{tp.entry:.2f}" if tp.entry is not None else "",
        "stop_loss": f"{tp.stop_loss:.2f}" if tp.stop_loss is not None else "",
        "take_profit_1": f"{tp.take_profit_1:.2f}" if tp.take_profit_1 is not None else "",
    }
    if not rows or (
        rows[-1].get("bar_time") != new_row["bar_time"]
        or rows[-1].get("timeframe") != new_row["timeframe"]
        or rows[-1].get("source") != new_row["source"]
        or rows[-1].get("broker_symbol") != new_row["broker_symbol"]
    ):
        rows.append(new_row)
    rows = rows[-500:]
    with history_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=HISTORY_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def _render_markdown(signal: SignalResult, bt: BacktestSummary | None) -> str:
    tp = signal.trade_plan
    ml_str = f"{signal.ml_prob_up * 100:.1f}%" if signal.ml_prob_up is not None else "warming up"
    stale_banner = f"\n> **⚠️ {signal.stale_reason}**\n" if signal.is_stale else ""
    macro_note = (
        "`yahoo_delayed` (delayed — broker MT5 lacked DXY/US10Y)"
        if signal.macro_source == "yahoo_delayed"
        else f"`{signal.macro_source}`"
    )
    offset_str = (
        f"{signal.server_utc_offset_hours:+.2f}h → UTC"
        if signal.server_utc_offset_hours is not None
        else "N/A (already UTC)"
    )
    lines = [
        f"# Gold ({signal.broker_symbol} {signal.timeframe}) — {signal.action}"
        + (" [STALE]" if signal.is_stale else ""),
        stale_banner,
        f"- **Closed bar time (UTC):** `{signal.bar_time}` (age `{signal.bar_age_minutes:.0f}m`)",
        f"- **Source:** `{signal.source}` (`{signal.broker_symbol}`"
        + (f" · {signal.broker_name}" if signal.broker_name else "")
        + ")",
        f"- **Server time offset:** {offset_str}",
        f"- **Macro source:** {macro_note}",
        f"- **Closed candle price:** `${signal.price:.2f}`",
    ]
    if signal.live_tick is not None:
        lt = signal.live_tick
        lines.append(f"- **MT5 live tick:** Bid `${lt.bid:.2f}` | Ask `${lt.ask:.2f}` | Spread `${lt.spread:.2f}` (`{lt.time}`)")
    lines.extend(
        [
            f"- **Signal:** **{signal.action}** (Grade `{signal.grade}` | Score `{signal.raw_score:+.4f}` | Confidence `{signal.confidence * 100:.1f}%`)",
            f"- **Regime:** `{signal.regime.regime}` (ADX `{signal.regime.adx:.1f}`, ER `{signal.regime.efficiency_ratio:.2f}`, ATR `${signal.atr:.2f}`)",
            f"- **Session (UTC):** {signal.session}",
            f"- **ML P(up in horizon):** {ml_str}",
            "",
            "## Illustrative Trade Plan",
        ]
    )
    if tp.entry is not None:
        lines.extend(
            [
                f"- Entry: `${tp.entry:.2f}` | SL: `${tp.stop_loss:.2f}` (`${tp.sl_distance:.2f}` risk) | TP1: `${tp.take_profit_1:.2f}` ({tp.risk_reward_tp1:.1f}R) | TP2: `${tp.take_profit_2:.2f}` ({tp.risk_reward_tp2:.1f}R)",
                f"- Management tip (`partial_1r`): book 50% at 1R (`${(tp.entry + tp.sl_distance if tp.direction == 'BUY' else tp.entry - tp.sl_distance):.2f}`), move SL to breakeven, let runner target TP2 (3R)",
                f"- Suggested Lots (`{tp.risk_pct:.2f}%` of `${tp.account_balance:,.0f}`): `{tp.suggested_lots:.2f}`",
                f"- Invalidation: {tp.invalidation}",
            ]
        )
    else:
        lines.append(f"- {tp.invalidation}")

    lines.extend(["", "## Ensemble Breakdown", "| Component | Score | Weight | Notes |", "|---|---:|---:|---|"])
    for c in signal.components:
        lines.append(f"| `{c.name}` | `{c.score:+.2f}` | `{c.weight * 100:.0f}%` | {c.summary} |")

    if signal.warnings:
        lines.extend(["", "## Risk Warnings"])
        for w in signal.warnings:
            lines.append(f"- {w}")

    if bt is not None:
        pf = f"{bt.profit_factor:.2f}" if bt.profit_factor is not None else "N/A"
        hr = f"{bt.directional_hit_rate_pct:.1f}%" if bt.directional_hit_rate_pct is not None else "N/A"
        lines.extend(
            [
                "",
                "## Walk-Forward Out-of-Sample Backtest",
                f"- Bars evaluated: `{bt.bars_evaluated}` (`{bt.start_time[:10]}` → `{bt.end_time[:10]}`)",
                f"- Trades: `{bt.total_trades}` (Win rate `{bt.win_rate_pct:.1f}%`, Profit Factor `{pf}`, Avg `{bt.avg_r_multiple:+.2f}R`)",
                f"- Strategy Return: `{bt.total_return_pct:+.2f}%` vs Buy & Hold: `{bt.buy_and_hold_return_pct:+.2f}%`",
                f"- Max Drawdown: `{bt.max_drawdown_pct:.2f}%` | Directional Hit Rate: `{hr}`",
            ]
        )

    lines.extend(
        [
            "",
            "---",
            "*Probabilistic calculation and educational output only — not financial advice. No engine can guarantee market direction.*",
        ]
    )
    return "\n".join(lines) + "\n"


def _add_common_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--symbol", default="XAUUSD", help="Canonical gold symbol (default: XAUUSD)")
    p.add_argument("--mt5-symbol", default=None, help="Exact MT5 Market Watch symbol (e.g. XAUUSDm, GOLD)")
    p.add_argument(
        "--server-utc-offset",
        type=float,
        default=None,
        help="Optional MT5 broker server offset from UTC in hours (e.g. 2 or 3). Auto-detected if omitted.",
    )
    p.add_argument("--timeframe", default="H4", choices=["M15", "M30", "H1", "H4", "D1"])
    p.add_argument("--bars", type=int, default=5000, help="Number of closed historical bars to load")
    p.add_argument(
        "--source",
        default="mt5",
        choices=["mt5", "yfinance", "csv"],
        help="Strict data source (default: mt5 — no silent fallback to Yahoo)",
    )
    p.add_argument("--csv", default=None, help="Path to user-supplied real OHLCV CSV (when --source csv)")
    p.add_argument("--dxy-csv", default=None, help="Optional DXY CSV path")
    p.add_argument("--us10y-csv", default=None, help="Optional US10Y CSV path")
    p.add_argument("--horizon", type=int, default=6, help="ML prediction horizon in bars")
    p.add_argument("--account-balance", type=float, default=10_000.0)
    p.add_argument("--risk-pct", type=float, default=1.0)
    p.add_argument("--spread-slippage", type=float, default=0.40, help="Round-trip cost in USD/oz")
    p.add_argument(
        "--exit-mode",
        default="partial_1r",
        choices=["fixed", "be_at_1r", "partial_1r", "atr_trail"],
        help="Exit-management rule for backtesting (partial_1r = 50% @ 1R + BE -> 3R)",
    )
    p.add_argument(
        "--preset",
        default="trend_precision",
        choices=[
            "baseline",
            "no_volatile",
            "active_sessions",
            "htf_aligned",
            "strict_ab",
            "trending_only",
            "trend_macro_ablation",
            "trend_precision",
        ],
        help="Named strategy preset (default: trend_precision — MT5 2017-2026 validated)",
    )
    p.add_argument("--skip-volatile", action="store_true")
    p.add_argument("--skip-low-liquidity", action="store_true")
    p.add_argument("--require-htf", action="store_true")
    p.add_argument("--require-no-macro-conflict", action="store_true")
    p.add_argument("--only-trending", action="store_true")
    p.add_argument("--min-grade", default=None, choices=["A", "B", "C"])


def _build_mtf_overview(
    symbol: str,
    source: str,
    mt5_symbol: str | None,
    server_utc_offset: float | None,
    preset: str,
) -> list[dict[str, object]]:
    """Compute closed-bar indicator bias + strict signal across H1, H4, and D1."""
    overview: list[dict[str, object]] = []
    cfg = get_preset_config(preset)
    for tf in ("H1", "H4", "D1"):
        try:
            ds = load_market_data(
                symbol=symbol,
                timeframe=tf,
                bars=500,
                source=source,
                include_macro=False,
                mt5_symbol=mt5_symbol,
                server_utc_offset_hours=server_utc_offset,
            )
            sig = generate_latest_signal(ds, config=cfg)
            trd = next(c for c in sig.components if c.name == "trend")
            mom = next(c for c in sig.components if c.name == "momentum")
            e12 = float(trd.metrics.get("ema_12", sig.price))
            e26 = float(trd.metrics.get("ema_26", sig.price))
            e50 = float(trd.metrics.get("ema_50", sig.price))
            bias = "BULLISH" if (e12 > e26 > e50) else ("BEARISH" if (e12 < e26 < e50) else "MIXED")
            overview.append(
                {
                    "timeframe": tf,
                    "bar_time": sig.bar_time,
                    "price": round(sig.price, 2),
                    "ema_50": round(e50, 2),
                    "rsi": float(mom.metrics.get("rsi_14", 50.0)),
                    "adx": sig.regime.adx,
                    "er": sig.regime.efficiency_ratio,
                    "bias": bias,
                    "action": sig.action,
                    "grade": sig.grade,
                    "reason": sig.reasons[0] if sig.reasons else "",
                }
            )
        except Exception as exc:
            overview.append(
                {
                    "timeframe": tf,
                    "bar_time": "",
                    "price": 0.0,
                    "ema_50": None,
                    "rsi": 50.0,
                    "adx": 0.0,
                    "er": 0.0,
                    "bias": "MIXED",
                    "action": "NEUTRAL",
                    "grade": "NO_TRADE",
                    "reason": f"Unavailable: {str(exc)[:60]}",
                }
            )
    return overview


_MT5_LOCK = threading.Lock()


def _make_server_handler(
    docs_dir: str,
    reports_dir: str,
    mt5_symbol: str | None,
    server_utc_offset: float | None,
    state_lock: threading.Lock,
    state: dict[str, object],
):
    class DashboardHandler(SimpleHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            route = parsed.path
            if route == "/api/live":
                try:
                    with _MT5_LOCK:
                        tick = fetch_mt5_live_tick(
                            mt5_symbol=mt5_symbol,
                            server_utc_offset_hours=server_utc_offset,
                        )
                    body = json.dumps(tick).encode("utf-8")
                    self.send_response(200)
                except Exception as exc:
                    body = json.dumps({"error": str(exc), "stale": True, "source": "mt5"}).encode("utf-8")
                    self.send_response(503)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if route == "/api/desk":
                try:
                    with _MT5_LOCK:
                        snap = fetch_mt5_desk_snapshot(
                            mt5_symbol=mt5_symbol,
                            server_utc_offset_hours=server_utc_offset,
                        )
                    body = json.dumps(snap).encode("utf-8")
                    self.send_response(200)
                except Exception as exc:
                    body = json.dumps({"error": str(exc), "stale": True, "source": "mt5"}).encode("utf-8")
                    self.send_response(503)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if route == "/api/candles":
                qs = urllib.parse.parse_qs(parsed.query)
                tf = (qs.get("tf") or ["M5"])[0].upper()
                try:
                    cnt = max(40, min(400, int((qs.get("count") or ["240"])[0])))
                except ValueError:
                    cnt = 240
                try:
                    with _MT5_LOCK:
                        payload = fetch_mt5_candles_payload(
                            timeframe=tf,
                            count=cnt,
                            mt5_symbol=mt5_symbol,
                            server_utc_offset_hours=server_utc_offset,
                        )
                    body = json.dumps(payload).encode("utf-8")
                    self.send_response(200)
                except Exception as exc:
                    body = json.dumps({"error": str(exc), "stale": True, "source": "mt5"}).encode("utf-8")
                    self.send_response(503)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if route == "/api/state":
                with state_lock:
                    payload = dict(state)
                if not payload:
                    latest_json = Path(reports_dir) / "latest_signal.json"
                    if latest_json.exists():
                        try:
                            j = json.loads(latest_json.read_text(encoding="utf-8"))
                            payload = {
                                "bar_time": j.get("bar_time", ""),
                                "generated_at": j.get("generated_at", ""),
                                "action": j.get("action", ""),
                                "price": j.get("price"),
                            }
                        except Exception:
                            pass
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            super().do_GET()

        def log_message(self, format: str, *args: object) -> None:
            pass

    return functools.partial(DashboardHandler, directory=docs_dir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gold-engine", description="MT5-first Gold (XAUUSD) signal engine")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Generate latest BUY/SELL/NEUTRAL signal on closed candles")
    _add_common_args(run_p)
    run_p.add_argument("--json", action="store_true", help="Print JSON output")
    run_p.add_argument("--with-backtest", action="store_true", help="Also run walk-forward backtest")
    run_p.add_argument("--write-reports", action="store_true", help="Write reports/ JSON, MD, and CSV")
    run_p.add_argument("--reports-dir", default="reports")
    run_p.add_argument("--build-docs", action="store_true", help="Write docs/index.html dashboard")
    run_p.add_argument("--docs-dir", default="docs")
    run_p.add_argument("--notify", action="store_true", help="Send optional Telegram/Discord alerts")
    run_p.add_argument("--notify-only-actionable", action="store_true")

    serve_p = sub.add_parser("serve", help="Serve docs/ dashboard with live /api/live MT5 ticks and auto-refresh")
    serve_p.add_argument("--docs-dir", default="docs")
    serve_p.add_argument("--reports-dir", default="reports")
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--port", type=int, default=8787)
    serve_p.add_argument("--mt5-symbol", default=None)
    serve_p.add_argument("--server-utc-offset", type=float, default=None)
    serve_p.add_argument("--timeframe", default="H4", choices=["M15", "M30", "H1", "H4", "D1"])
    serve_p.add_argument("--bars", type=int, default=5000)
    serve_p.add_argument("--preset", default="trend_precision")
    serve_p.add_argument("--exit-mode", default="partial_1r")
    serve_p.add_argument("--refresh-seconds", type=int, default=60)
    serve_p.add_argument("--no-auto-refresh", action="store_true")

    bt_p = sub.add_parser("backtest", help="Run strict walk-forward out-of-sample backtest")
    _add_common_args(bt_p)
    bt_p.add_argument("--warmup", type=int, default=220)
    bt_p.add_argument("--retrain-every", type=int, default=24)
    bt_p.add_argument("--out", default=None)

    cmp_p = sub.add_parser("compare", help="Benchmark multiple timeframes and strict filter presets")
    cmp_p.add_argument("--symbol", default="XAUUSD")
    cmp_p.add_argument("--timeframes", nargs="+", default=["H1", "H4", "D1"])
    cmp_p.add_argument("--source", default="mt5", choices=["mt5", "yfinance"])
    cmp_p.add_argument("--horizon", type=int, default=6)
    cmp_p.add_argument("--spread-slippage", type=float, default=0.40)
    cmp_p.add_argument("--out", default="reports/benchmark.json")
    cmp_p.add_argument("--write-report", default="reports/BENCHMARK.md")

    exp_p = sub.add_parser("compare-exits", help="Compare exit rules using 60/40 holdout split")
    exp_p.add_argument("--symbol", default="XAUUSD")
    exp_p.add_argument("--timeframes", nargs="+", default=["H4", "D1"])
    exp_p.add_argument("--preset", default="trend_macro_ablation")
    exp_p.add_argument("--source", default="mt5", choices=["mt5", "yfinance"])
    exp_p.add_argument("--spread-slippage", type=float, default=0.40)
    exp_p.add_argument("--out", default="reports/exit_experiment.json")
    exp_p.add_argument("--write-report", default="reports/EXIT_EXPERIMENT.md")

    args = parser.parse_args(argv)

    if args.command == "serve":
        docs_path = Path(args.docs_dir).resolve()
        docs_path.mkdir(parents=True, exist_ok=True)
        reports_path = Path(args.reports_dir).resolve()
        reports_path.mkdir(parents=True, exist_ok=True)
        state_lock = threading.Lock()
        state: dict[str, object] = {}
        stop_evt = threading.Event()

        def _refresh_once(last_stamp: str) -> str:
            with _MT5_LOCK:
                mtf = _build_mtf_overview("XAUUSD", "mt5", args.mt5_symbol, args.server_utc_offset, args.preset)
            stamp = "|".join(f"{m['timeframe']}:{m['bar_time']}" for m in mtf)
            if stamp == last_stamp and (docs_path / "index.html").exists():
                return last_stamp
            cfg_s = get_preset_config(args.preset)
            with _MT5_LOCK:
                ds_s = load_market_data(
                    symbol="XAUUSD",
                    timeframe=args.timeframe,
                    bars=args.bars,
                    source="mt5",
                    mt5_symbol=args.mt5_symbol,
                    server_utc_offset_hours=args.server_utc_offset,
                )
            sig_s = generate_latest_signal(ds_s, config=cfg_s)
            bt_s, mk_s = run_walk_forward_backtest(
                ds_s,
                config=cfg_s,
                warmup_bars=220,
                retrain_every=max(24, len(ds_s.bars) // 60),
                max_hold_bars=24 if ds_s.timeframe == "H1" else (20 if ds_s.timeframe == "H4" else 15),
                exit_mode=args.exit_mode,
            )
            (reports_path / "latest_signal.json").write_text(json.dumps(sig_s.to_dict(), indent=2), encoding="utf-8")
            (reports_path / "LATEST_SIGNAL.md").write_text(_render_markdown(sig_s, bt_s), encoding="utf-8")
            (reports_path / "backtest_summary.json").write_text(json.dumps(bt_s.to_dict(), indent=2), encoding="utf-8")
            hist = _append_history(reports_path / "signal_history.csv", sig_s)
            write_dashboard(docs_path / "index.html", ds_s.bars, sig_s, bt_s, mk_s, history_rows=hist, mtf_overview=mtf)
            with state_lock:
                state.update(
                    {
                        "bar_time": sig_s.bar_time,
                        "generated_at": sig_s.generated_at,
                        "action": sig_s.action,
                        "price": round(sig_s.price, 2),
                        "mtf_stamp": stamp,
                    }
                )
            return stamp

        def _auto_loop() -> None:
            last_stamp = ""
            while not stop_evt.is_set():
                try:
                    last_stamp = _refresh_once(last_stamp)
                except Exception:
                    pass
                stop_evt.wait(max(20, int(args.refresh_seconds)))

        if not args.no_auto_refresh:
            t = threading.Thread(target=_auto_loop, daemon=True)
            t.start()

        handler = _make_server_handler(
            str(docs_path), str(reports_path), args.mt5_symbol, args.server_utc_offset, state_lock, state
        )
        server = ThreadingHTTPServer((args.host, args.port), handler)
        print(
            f"Serving MT5 dashboard at http://{args.host}:{args.port}/ "
            "(live ticks at /api/live, auto-refresh on new closed bar). Press Ctrl+C to stop."
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop_evt.set()
            server.server_close()
        return 0

    if args.command == "compare":
        report = run_benchmark(
            timeframes=args.timeframes,
            source=args.source,
            symbol=args.symbol,
            spread_slippage_usd=args.spread_slippage,
            horizon_bars=args.horizon,
        )
        out_json = Path(args.out)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
        md = render_benchmark_markdown(report)
        out_md = Path(args.write_report)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(md, encoding="utf-8")
        print(md)
        return 0

    if args.command == "compare-exits":
        report = run_exit_experiment(
            timeframes=args.timeframes,
            preset_name=args.preset,
            source=args.source,
            symbol=args.symbol,
            spread_slippage_usd=args.spread_slippage,
        )
        out_json = Path(args.out)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
        md = render_exit_experiment_markdown(report)
        out_md = Path(args.write_report)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(md, encoding="utf-8")
        print(md)
        return 0

    if args.preset and not any(
        [
            args.skip_volatile,
            args.skip_low_liquidity,
            args.require_htf,
            args.require_no_macro_conflict,
            args.only_trending,
            args.min_grade,
        ]
    ):
        cfg = get_preset_config(
            args.preset,
            horizon_bars=args.horizon,
            account_balance=args.account_balance,
            risk_pct=args.risk_pct,
        )
    else:
        cfg = EngineConfig(
            horizon_bars=args.horizon,
            account_balance=args.account_balance,
            risk_pct=args.risk_pct,
            skip_volatile=args.skip_volatile,
            skip_low_liquidity_sessions=args.skip_low_liquidity,
            require_htf_alignment=args.require_htf,
            require_no_macro_conflict=args.require_no_macro_conflict,
            only_trending=args.only_trending,
            min_grade=args.min_grade,
        )

    ds = load_market_data(
        symbol=args.symbol,
        timeframe=args.timeframe,
        bars=args.bars,
        source=args.source,
        csv_path=args.csv,
        dxy_csv_path=args.dxy_csv,
        us10y_csv_path=args.us10y_csv,
        mt5_symbol=args.mt5_symbol,
        server_utc_offset_hours=args.server_utc_offset,
    )

    if args.command == "backtest":
        summary, _ = run_walk_forward_backtest(
            ds,
            config=cfg,
            warmup_bars=args.warmup,
            spread_slippage_usd=args.spread_slippage,
            retrain_every=args.retrain_every,
            exit_mode=args.exit_mode,
        )
        payload = json.dumps(summary.to_dict(), indent=2)
        if args.out:
            p = Path(args.out)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(payload, encoding="utf-8")
        print(payload)
        return 0

    signal = generate_latest_signal(ds, config=cfg)
    bt_summary: BacktestSummary | None = None
    markers: list[dict[str, str | float]] = []
    if args.with_backtest or args.build_docs:
        bt_summary, markers = run_walk_forward_backtest(
            ds,
            config=cfg,
            warmup_bars=220,
            spread_slippage_usd=args.spread_slippage,
            retrain_every=max(24, len(ds.bars) // 60),
            max_hold_bars=24 if ds.timeframe == "H1" else (20 if ds.timeframe == "H4" else 15),
            exit_mode=args.exit_mode,
        )

    history_rows: list[dict[str, str]] = []
    if args.write_reports:
        rdir = Path(args.reports_dir)
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "latest_signal.json").write_text(
            json.dumps(signal.to_dict(), indent=2), encoding="utf-8"
        )
        (rdir / "LATEST_SIGNAL.md").write_text(_render_markdown(signal, bt_summary), encoding="utf-8")
        if bt_summary is not None:
            (rdir / "backtest_summary.json").write_text(
                json.dumps(bt_summary.to_dict(), indent=2), encoding="utf-8"
            )
        history_rows = _append_history(rdir / "signal_history.csv", signal)

    if args.build_docs:
        mtf_ov = (
            _build_mtf_overview(args.symbol, args.source, args.mt5_symbol, args.server_utc_offset, args.preset)
            if args.source == "mt5"
            else None
        )
        write_dashboard(
            Path(args.docs_dir) / "index.html",
            ds.bars,
            signal,
            bt_summary,
            markers,
            history_rows=history_rows,
            mtf_overview=mtf_ov,
        )

    if args.notify:
        sent = send_notifications(signal, only_actionable=args.notify_only_actionable)
        if sent and not args.json:
            print(f"Notifications: {', '.join(sent)}")

    if args.json:
        out_obj = signal.to_dict()
        if bt_summary is not None:
            out_obj["backtest"] = bt_summary.to_dict()
        print(json.dumps(out_obj, indent=2))
    else:
        print(format_signal_message(signal))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
