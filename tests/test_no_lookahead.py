"""Anti-lookahead test: mutating future bars must NEVER alter past signals."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gold_engine.data import generate_synthetic_gold_bars
from gold_engine.engine import EngineConfig, evaluate_bar, prepare_features
from gold_engine.models import Bar, MarketDataset


class NoLookaheadTests(unittest.TestCase):
    def test_future_perturbation_cannot_change_past_signal(self) -> None:
        gold, dxy, tnx = generate_synthetic_gold_bars(n_bars=280, timeframe="H1", seed=99)
        cut = 210

        # Wildly alter gold, DXY, and US10Y strictly AFTER `cut`
        gold_alt = list(gold[: cut + 1]) + [
            Bar(b.time, b.open * 4.0, b.high * 4.5, b.low * 3.5, b.close * 4.2, b.volume * 10.0)
            for b in gold[cut + 1 :]
        ]
        dxy_alt = list(dxy[: cut + 1]) + [
            Bar(b.time, b.open * 0.5, b.high * 0.55, b.low * 0.45, b.close * 0.48, b.volume)
            for b in dxy[cut + 1 :]
        ]
        tnx_alt = list(tnx[: cut + 1]) + [
            Bar(b.time, b.open * 3.0, b.high * 3.1, b.low * 2.9, b.close * 3.0, b.volume)
            for b in tnx[cut + 1 :]
        ]

        ds_orig = MarketDataset("XAUUSD", "TEST", "H1", "test", gold, dxy, tnx, is_synthetic=True)
        ds_alt = MarketDataset("XAUUSD", "TEST", "H1", "test", gold_alt, dxy_alt, tnx_alt, is_synthetic=True)

        cfg = EngineConfig(
            horizon_bars=6,
            min_train_bars=100,
            skip_volatile=True,
            require_htf_alignment=True,
            require_no_macro_conflict=True,
            min_grade="B",
        )
        sig_orig, _ = evaluate_bar(prepare_features(ds_orig), cut, config=cfg, fit_ml=True)
        sig_alt, _ = evaluate_bar(prepare_features(ds_alt), cut, config=cfg, fit_ml=True)

        self.assertEqual(sig_orig.action, sig_alt.action)
        self.assertEqual(sig_orig.raw_score, sig_alt.raw_score)
        self.assertEqual(sig_orig.confidence, sig_alt.confidence)
        self.assertEqual(sig_orig.ml_prob_up, sig_alt.ml_prob_up)
        self.assertEqual(sig_orig.regime, sig_alt.regime)
        self.assertEqual(sig_orig.components, sig_alt.components)
        self.assertEqual(sig_orig.key_levels, sig_alt.key_levels)


if __name__ == "__main__":
    unittest.main()
