"""Command-line interface for the gold signal engine."""

from __future__ import annotations

import argparse
import csv
import json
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
from .data import generate_synthetic_gold_bars, load_market_data, save_csv
from .engine import EngineConfig, generate_latest_signal
from .models import BacktestSummary, SignalResult
from .notify import format_signal_message, send_notifications

HISTORY_FIELDS = [
    "generated_at",
    "bar_time",
    "symbol",
    "timeframe",
    "source",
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


def _append_history(history_path: Path, signal: SignalResult) -> list[dict[str, str]]:
    history_path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, str]] = []
    if history_path.exists():
        with history_path.open("r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))

    tp = signal.trade_plan
    new_row = {
        "generated_at": signal.generated_at,
        "bar_time": signal.bar_time,
        "symbol": signal.symbol,
        "timeframe": signal.timeframe,
        "source": signal.source,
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
    # Deduplicate same bar_time + timeframe + source
    if not rows or (
        rows[-1].get("bar_time") != new_row["bar_time"]
        or rows[-1].get("timeframe") != new_row["timeframe"]
        or rows[-1].get("source") != new_row["source"]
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
    demo_note = (
        "\n> **Notice:** Generated from **synthetic demo data**. Configure `--source auto` "
        "(default in GitHub Actions) for live Yahoo Finance `GC=F` / MT5 data.\n"
        if signal.is_synthetic
        else ""
    )
    ml_str = f"{signal.ml_prob_up * 100:.1f}%" if signal.ml_prob_up is not None else "warming up"
    lines = [
        f"# Gold ({signal.symbol} {signal.timeframe}) — {signal.action}",
        demo_note,
        f"- **Bar time (UTC):** `{signal.bar_time}`",
        f"- **Source:** `{signal.source}` (`{signal.broker_symbol}`)",
        f"- **Price:** `${signal.price:.2f}`",
        f"- **Signal:** **{signal.action}** (Grade `{signal.grade}` | Score `{signal.raw_score:+.4f}` | Confidence `{signal.confidence * 100:.1f}%`)",
        f"- **Regime:** `{signal.regime.regime}` (ADX `{signal.regime.adx:.1f}`, ER `{signal.regime.efficiency_ratio:.2f}`, ATR `${signal.atr:.2f}`)",
        f"- **Session:** {signal.session}",
        f"- **ML P(up in horizon):** {ml_str}",
        "",
        "## Illustrative Trade Plan",
    ]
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
            "*Probabilistic research and educational output only — not financial advice. No engine can guarantee market direction.*",
        ]
    )
    return "\n".join(lines) + "\n"


def _add_common_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--symbol", default="XAUUSD", help="Gold symbol alias (default: XAUUSD)")
    p.add_argument("--timeframe", default="H1", choices=["M15", "M30", "H1", "H4", "D1"])
    p.add_argument("--bars", type=int, default=600, help="Number of historical bars to load")
    p.add_argument("--source", default="auto", choices=["auto", "yfinance", "mt5", "csv", "demo"])
    p.add_argument("--csv", default=None, help="Path to local gold OHLCV CSV (when --source csv)")
    p.add_argument("--dxy-csv", default=None, help="Optional DXY CSV path")
    p.add_argument("--us10y-csv", default=None, help="Optional US10Y CSV path")
    p.add_argument("--horizon", type=int, default=6, help="ML prediction horizon in bars")
    p.add_argument("--account-balance", type=float, default=10_000.0)
    p.add_argument("--risk-pct", type=float, default=1.0)
    p.add_argument("--spread-slippage", type=float, default=0.40, help="Round-trip cost in USD/oz")
    p.add_argument(
        "--exit-mode",
        default="fixed",
        choices=["fixed", "be_at_1r", "partial_1r", "atr_trail"],
        help="Exit-management rule for backtesting (partial_1r = 50% @ 1R + BE -> 3R)",
    )
    p.add_argument(
        "--preset",
        default=None,
        choices=[
            "baseline",
            "no_volatile",
            "active_sessions",
            "htf_aligned",
            "strict_ab",
            "trending_only",
            "trend_macro_ablation",
        ],
        help="Apply a named strategy preset (overrides individual filter flags)",
    )
    p.add_argument("--skip-volatile", action="store_true", help="Return NEUTRAL in volatile regime")
    p.add_argument("--skip-low-liquidity", action="store_true", help="Skip Asian/rollover hours on intraday TFs")
    p.add_argument("--require-htf", action="store_true", help="Require price & EMA50 aligned with EMA200")
    p.add_argument("--require-no-macro-conflict", action="store_true", help="Block signals fighting strong DXY/US10Y")
    p.add_argument("--only-trending", action="store_true", help="Trade only in trending_up/trending_down regimes")
    p.add_argument("--min-grade", default=None, choices=["A", "B", "C"], help="Minimum setup grade to emit BUY/SELL")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gold-engine", description="Gold (XAUUSD) BUY/SELL signal engine")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Generate latest BUY/SELL/NEUTRAL signal")
    _add_common_args(run_p)
    run_p.add_argument("--json", action="store_true", help="Print JSON output")
    run_p.add_argument("--with-backtest", action="store_true", help="Also run walk-forward backtest")
    run_p.add_argument("--write-reports", action="store_true", help="Write reports/ JSON, MD, and CSV")
    run_p.add_argument("--reports-dir", default="reports")
    run_p.add_argument("--build-docs", action="store_true", help="Write docs/index.html GitHub Pages dashboard")
    run_p.add_argument("--docs-dir", default="docs")
    run_p.add_argument("--notify", action="store_true", help="Send optional Telegram/Discord alerts")
    run_p.add_argument("--notify-only-actionable", action="store_true")

    bt_p = sub.add_parser("backtest", help="Run strict walk-forward out-of-sample backtest")
    _add_common_args(bt_p)
    bt_p.add_argument("--warmup", type=int, default=120)
    bt_p.add_argument("--retrain-every", type=int, default=12)
    bt_p.add_argument("--out", default=None, help="Optional JSON output path")

    cmp_p = sub.add_parser("compare", help="Benchmark multiple timeframes and strict filter presets")
    cmp_p.add_argument("--symbol", default="XAUUSD")
    cmp_p.add_argument("--timeframes", nargs="+", default=["H1", "H4", "D1"])
    cmp_p.add_argument("--source", default="auto", choices=["auto", "yfinance", "mt5", "demo"])
    cmp_p.add_argument("--horizon", type=int, default=6)
    cmp_p.add_argument("--spread-slippage", type=float, default=0.40)
    cmp_p.add_argument("--out", default="reports/benchmark.json")
    cmp_p.add_argument("--write-report", default="reports/BENCHMARK.md")

    exp_p = sub.add_parser("compare-exits", help="Compare exit rules using 60/40 holdout split")
    exp_p.add_argument("--symbol", default="XAUUSD")
    exp_p.add_argument("--timeframes", nargs="+", default=["H4", "D1"])
    exp_p.add_argument("--preset", default="trend_macro_ablation")
    exp_p.add_argument("--source", default="auto", choices=["auto", "yfinance", "mt5", "demo"])
    exp_p.add_argument("--spread-slippage", type=float, default=0.40)
    exp_p.add_argument("--out", default="reports/exit_experiment.json")
    exp_p.add_argument("--write-report", default="reports/EXIT_EXPERIMENT.md")

    samp_p = sub.add_parser("generate-sample", help="Write deterministic synthetic sample CSVs")
    samp_p.add_argument("--out-dir", default="data")
    samp_p.add_argument("--bars", type=int, default=720)
    samp_p.add_argument("--timeframe", default="H1")

    args = parser.parse_args(argv)

    if args.command == "generate-sample":
        g, d, t = generate_synthetic_gold_bars(n_bars=args.bars, timeframe=args.timeframe)
        out = Path(args.out_dir)
        save_csv(g, out / "sample_xauusd_h1.csv")
        save_csv(d, out / "sample_dxy_h1.csv")
        save_csv(t, out / "sample_us10y_h1.csv")
        print(f"Wrote {len(g)} synthetic bars to {out}")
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

    if args.preset:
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

    # run
    signal = generate_latest_signal(ds, config=cfg)
    bt_summary: BacktestSummary | None = None
    markers: list[dict[str, str | float]] = []
    if args.with_backtest or args.build_docs:
        bt_summary, markers = run_walk_forward_backtest(
            ds,
            config=cfg,
            spread_slippage_usd=args.spread_slippage,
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
        write_dashboard(
            Path(args.docs_dir) / "index.html",
            ds.bars,
            signal,
            bt_summary,
            markers,
            history_rows=history_rows,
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
