"""Integration tests for signal generation, backtesting, and dashboard rendering."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from gold_engine.backtest import run_walk_forward_backtest
from gold_engine.benchmark import render_benchmark_markdown, run_benchmark
from gold_engine.cli import main as cli_main
from gold_engine.dashboard import render_dashboard_html
from gold_engine.data import save_csv
from gold_engine.engine import EngineConfig, generate_latest_signal
from fixtures import make_test_dataset


class EngineAndBacktestTests(unittest.TestCase):
    def test_latest_signal_contract(self) -> None:
        ds = make_test_dataset(symbol="XAUUSD", timeframe="H1", n_bars=320)
        sig = generate_latest_signal(ds, EngineConfig(horizon_bars=6))
        payload = sig.to_dict()
        self.assertIn(payload["action"], ("BUY", "SELL", "NEUTRAL"))
        self.assertGreaterEqual(payload["raw_score"], -1.0)
        self.assertLessEqual(payload["raw_score"], 1.0)
        self.assertIsNotNone(payload["ml_prob_up"])
        self.assertGreaterEqual(payload["ml_prob_up"], 0.0)
        self.assertLessEqual(payload["ml_prob_up"], 1.0)
        if payload["action"] != "NEUTRAL":
            self.assertGreaterEqual(payload["trade_plan"]["sl_distance"], 2.5)

    def test_walk_forward_backtest_and_dashboard(self) -> None:
        ds = make_test_dataset(symbol="XAUUSD", timeframe="H1", n_bars=360)
        summary, markers = run_walk_forward_backtest(
            ds, warmup_bars=120, spread_slippage_usd=0.40, retrain_every=15
        )
        self.assertGreater(summary.bars_evaluated, 150)
        self.assertEqual(
            summary.total_signals_buy + summary.total_signals_sell + summary.total_signals_neutral,
            summary.bars_evaluated,
        )
        sig = generate_latest_signal(ds)
        html_doc = render_dashboard_html(ds.bars, sig, summary, markers)
        self.assertIn("Gold (XAUUSD) MT5 Signal Engine", html_doc)
        self.assertNotIn("SYNTHETIC DEMO", html_doc)
        self.assertNotIn("85.00", html_doc)
        self.assertIn("Walk-Forward Out-of-Sample Backtest", html_doc)
        self.assertIn("embed-widget-advanced-chart.js", html_doc)
        self.assertIn("OANDA:XAUUSD", html_doc)
        self.assertIn("tradingview.com/chart/tmhe0OI3/", html_doc)
        self.assertNotIn("api.gold-api.com", html_doc)
        self.assertIn("/api/live", html_doc)
        self.assertIn("live-trade-tracker", html_doc)
        self.assertIn("btn-curr-inr", html_doc)
        self.assertIn("open.er-api.com/v6/latest/USD", html_doc)

    def test_cli_writes_reports_and_docs(self) -> None:
        ds = make_test_dataset(symbol="XAUUSD", timeframe="H1", n_bars=260)
        with tempfile.TemporaryDirectory() as tmp:
            csv_p = Path(tmp) / "prices.csv"
            save_csv(ds.bars, csv_p)
            rdir = Path(tmp) / "reports"
            ddir = Path(tmp) / "docs"
            with contextlib.redirect_stdout(io.StringIO()):
                rc = cli_main(
                    [
                        "run",
                        "--source",
                        "csv",
                        "--csv",
                        str(csv_p),
                        "--bars",
                        "260",
                        "--with-backtest",
                        "--write-reports",
                        "--reports-dir",
                        str(rdir),
                        "--build-docs",
                        "--docs-dir",
                        str(ddir),
                        "--json",
                    ]
                )
            self.assertEqual(rc, 0)
            self.assertTrue((rdir / "latest_signal.json").exists())
            self.assertTrue((rdir / "LATEST_SIGNAL.md").exists())
            self.assertTrue((rdir / "backtest_summary.json").exists())
            self.assertFalse((rdir / "signal_history.csv").exists())  # csv/test rows must never enter live history
            self.assertTrue((ddir / "index.html").exists())
            parsed = json.loads((rdir / "latest_signal.json").read_text(encoding="utf-8"))
            self.assertEqual(parsed["symbol"], "XAUUSD")

    def test_strict_filters_and_benchmark(self) -> None:
        ds = make_test_dataset(symbol="XAUUSD", timeframe="H1", n_bars=320)
        ds_h4 = make_test_dataset(symbol="XAUUSD", timeframe="H4", n_bars=240)
        base_sig = generate_latest_signal(ds, EngineConfig(horizon_bars=6))
        self.assertIn("ema_200", base_sig.key_levels)

        # Restricting to grade A/B and only_trending can never turn NEUTRAL into a trade
        strict_sig = generate_latest_signal(
            ds,
            EngineConfig(
                horizon_bars=6,
                skip_volatile=True,
                skip_low_liquidity_sessions=True,
                require_htf_alignment=True,
                require_no_macro_conflict=True,
                min_grade="B",
                only_trending=True,
            ),
        )
        if base_sig.action == "NEUTRAL":
            self.assertEqual(strict_sig.action, "NEUTRAL")
        if strict_sig.action != "NEUTRAL":
            self.assertIn(strict_sig.grade, ("A", "B"))
            self.assertIn(strict_sig.regime.regime, ("trending_up", "trending_down"))

        report = run_benchmark(
            timeframes=["H1", "H4"],
            datasets_override={"H1": ds, "H4": ds_h4},
            retrain_every=30,
        )
        self.assertEqual(len(report["results"]), 16)  # 2 timeframes * 8 presets
        md = render_benchmark_markdown(report)
        self.assertIn("strict_ab", md)
        self.assertIn("trend_macro_ablation", md)
        self.assertIn("trend_precision", md)

    def test_exit_modes_and_holdout_runner(self) -> None:
        from gold_engine.benchmark import render_exit_experiment_markdown, run_exit_experiment

        ds = make_test_dataset(symbol="XAUUSD", timeframe="H4", n_bars=320)
        for mode in ("fixed", "be_at_1r", "partial_1r", "atr_trail"):
            summary, _ = run_walk_forward_backtest(
                ds, warmup_bars=100, spread_slippage_usd=0.40, retrain_every=30, exit_mode=mode
            )
            self.assertGreater(summary.bars_evaluated, 100)
        exp = run_exit_experiment(timeframes=["H4"], datasets_override={"H4": ds})
        self.assertEqual(len(exp["results"]), 6)
        self.assertIn("partial_1R_tp3", render_exit_experiment_markdown(exp))

    def test_trend_precision_preset_blocks_chop(self) -> None:
        from gold_engine.benchmark import get_preset_config

        cfg = get_preset_config("trend_precision")
        self.assertTrue(cfg.precision_trend_rule)
        self.assertEqual(cfg.sl_atr_mult, 2.0)
        self.assertEqual(cfg.min_efficiency_ratio, 0.25)
        self.assertEqual(cfg.min_adx, 22.0)
        ds = make_test_dataset(symbol="XAUUSD", timeframe="H4", n_bars=320)
        sig = generate_latest_signal(ds, cfg)
        self.assertIn(sig.action, ("BUY", "SELL", "NEUTRAL"))
        if sig.action != "NEUTRAL":
            self.assertGreaterEqual(sig.regime.efficiency_ratio, 0.25)
            self.assertGreaterEqual(sig.regime.adx, 22.0)

    def test_no_demo_mode_in_production_data(self) -> None:
        from gold_engine.data import load_market_data

        with self.assertRaises(ValueError):
            load_market_data(source="demo")


if __name__ == "__main__":
    unittest.main()
