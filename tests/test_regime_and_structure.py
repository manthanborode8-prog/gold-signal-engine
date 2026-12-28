"""Unit tests for regime detection, causal structure/liquidity, and ORB."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from gold_engine.data import normalize_symbol
from gold_engine.engine import prepare_features
from gold_engine.regime import classify_regime
from gold_engine.structure import analyze_orb_breakout, confirmed_swings
from fixtures import make_test_bars


class RegimeAndStructureTests(unittest.TestCase):
    def test_strong_uptrend_classified_as_trending_up(self) -> None:
        bars = []
        p = 2800.0
        for i in range(150):
            o = p
            c = p + 3.0 + (0.4 if i % 2 == 0 else -0.1)
            bars.append((o, c + 1.2, o - 1.0, c))
            p = c
        from gold_engine.models import Bar, MarketDataset

        ds = MarketDataset(
            symbol="XAUUSD",
            broker_symbol="TEST",
            timeframe="H1",
            source="test",
            bars=[Bar(f"2026-10-{(i // 24) + 1:02d}T{i % 24:02d}:00:00+00:00", *b, 100.0) for i, b in enumerate(bars)],
        )
        pf = prepare_features(ds)
        reg = classify_regime(
            len(bars) - 1,
            pf.closes,
            pf.ema_12,
            pf.ema_26,
            pf.ema_50,
            pf.adx_14,
            pf.bb_width_pct,
            pf.eff_ratio,
            pf.atr_14,
        )
        self.assertEqual(reg.regime, "trending_up")
        self.assertTrue(reg.ma_aligned_up)

    def test_confirmed_swings_ignore_unconfirmed_right_edge(self) -> None:
        highs = np.array([10, 11, 12, 20, 12, 11, 10, 11, 12, 25], dtype=float)
        lows = highs - 2.0
        sh, _ = confirmed_swings(highs, lows, end_idx=9, left=3, right=3, lookback=20)
        # Pivot at idx 3 (20.0) IS confirmed by idx 6; spike at idx 9 (25.0) is NOT confirmed
        pivot_indices = [idx for idx, _ in sh]
        self.assertIn(3, pivot_indices)
        self.assertNotIn(9, pivot_indices)

    def test_orb_breakout_up(self) -> None:
        bars, _, _ = make_test_bars(n_bars=40, timeframe="H1", seed=7)
        # Force Asian bars (00..06) inside 2900..2910 and bar 07 to break cleanly above
        from gold_engine.models import Bar

        mod = []
        for b in bars[:10]:
            hour = int(b.time[11:13])
            if hour < 7:
                mod.append(Bar(b.time, 2904.0, 2909.0, 2901.0, 2905.0, 100.0))
            elif hour == 7:
                mod.append(Bar(b.time, 2906.0, 2925.0, 2905.0, 2922.0, 500.0))
            else:
                mod.append(b)
        score, meta, _ = analyze_orb_breakout(mod, 7, atr_val=4.0)
        self.assertGreater(score, 0.5)
        self.assertEqual(meta["status"], "breakout_up")

    def test_symbol_normalization(self) -> None:
        self.assertEqual(normalize_symbol("XAUUSDm"), "XAUUSD")
        self.assertEqual(normalize_symbol("GOLD"), "XAUUSD")
        self.assertEqual(normalize_symbol("XAU/USD"), "XAUUSD")


if __name__ == "__main__":
    unittest.main()
