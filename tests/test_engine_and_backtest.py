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

from gold_engine.backtest import run_walk_forward_backtest
from gold_engine.cli import main as cli_main
from gold_engine.dashboard import render_dashboard_html
from gold_engine.data import load_market_data
from gold_engine.engine import EngineConfig, generate_latest_signal


class EngineAndBacktestTests(unittest.TestCase):
    def test_latest_signal_contract(self) -> None:
        ds = load_market_data(symbol="GOLD", timeframe="H1", bars=320, source="demo")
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
        ds = load_market_data(symbol="XAUUSD", timeframe="H1", bars=360, source="demo")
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
        self.assertIn("Gold (XAUUSD) Probabilistic Signal Engine", html_doc)
        self.assertIn("SYNTHETIC DEMO DATA", html_doc)
        self.assertIn("Walk-Forward Out-of-Sample Backtest", html_doc)

    def test_cli_writes_reports_and_docs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rdir = Path(tmp) / "reports"
            ddir = Path(tmp) / "docs"
            with contextlib.redirect_stdout(io.StringIO()):
                rc = cli_main(
                    [
                        "run",
                        "--source",
                        "demo",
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
            self.assertTrue((rdir / "signal_history.csv").exists())
            self.assertTrue((ddir / "index.html").exists())
            parsed = json.loads((rdir / "latest_signal.json").read_text(encoding="utf-8"))
            self.assertEqual(parsed["symbol"], "XAUUSD")


if __name__ == "__main__":
    unittest.main()
