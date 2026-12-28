"""Unit tests for causal technical indicators."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gold_engine.indicators import adx, atr, bollinger, efficiency_ratio, ema, macd, rsi, sma


class IndicatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.closes = np.linspace(2800.0, 2950.0, 100)
        self.highs = self.closes + 4.0
        self.lows = self.closes - 4.0

    def test_sma_and_ema_uptrend(self) -> None:
        s = sma(self.closes, 10)
        e = ema(self.closes, 10)
        self.assertTrue(np.isnan(s[8]))
        self.assertAlmostEqual(s[9], float(np.mean(self.closes[:10])), places=6)
        # For a strictly linear ramp, EMA and SMA share the same steady-state lag (N-1)/2
        self.assertAlmostEqual(e[-1], s[-1], places=6)
        # After an accelerating jump, EMA reacts faster than SMA
        accel = self.closes.copy()
        accel[-5:] += np.array([5.0, 12.0, 22.0, 35.0, 50.0])
        self.assertGreater(ema(accel, 10)[-1], sma(accel, 10)[-1])

    def test_rsi_bounds_and_monotonic(self) -> None:
        r = rsi(self.closes, 14)
        self.assertTrue(np.isnan(r[13]))
        self.assertGreater(r[-1], 95.0)
        flat = np.full(40, 2900.0)
        rf = rsi(flat, 14)
        self.assertAlmostEqual(rf[-1], 50.0, places=6)

    def test_macd_atr_adx_bollinger_efficiency(self) -> None:
        line, sig, hist = macd(self.closes)
        self.assertTrue(np.isfinite(line[-1]) and np.isfinite(sig[-1]) and np.isfinite(hist[-1]))

        a = atr(self.highs, self.lows, self.closes, 14)
        self.assertGreater(a[-1], 7.0)

        adx_v, pdi, mdi = adx(self.highs, self.lows, self.closes, 14)
        self.assertTrue(np.isfinite(adx_v[-1]))
        self.assertGreater(pdi[-1], mdi[-1])

        mid, up, lo, w, pb = bollinger(self.closes, 20, 2.0)
        self.assertGreater(up[-1], mid[-1])
        self.assertLess(lo[-1], mid[-1])
        self.assertGreater(w[-1], 0.0)
        self.assertGreater(pb[-1], 0.5)

        er = efficiency_ratio(self.closes, 20)
        self.assertAlmostEqual(er[-1], 1.0, places=6)


if __name__ == "__main__":
    unittest.main()
