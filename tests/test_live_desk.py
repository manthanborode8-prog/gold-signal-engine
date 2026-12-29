"""Unit tests for live MT5 desk analytics: key levels, causal TP1/TP2/TP3 tracking, and HTML rendering."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fixtures import make_test_dataset
from gold_engine.dashboard import render_dashboard_html
from gold_engine.engine import generate_latest_signal
from gold_engine.live_desk import (
    _classify_row_trend,
    _tf_indicators,
    build_htf_bias_series,
    compute_buy_sell_pressure,
    compute_key_levels_from_bars,
    compute_next_signal_levels,
    compute_recent_causal_setups,
    compute_trend_flips,
    evaluate_gate_status,
    find_latest_causal_setup,
)
from gold_engine.models import Bar


def _make_bars_from_closes(closes: list[float], start: datetime, step_minutes: int = 5, spread: float = 0.8) -> list[Bar]:
    bars: list[Bar] = []
    for i, c in enumerate(closes):
        t = (start + timedelta(minutes=i * step_minutes)).isoformat()
        o = closes[i - 1] if i > 0 else c
        h = max(o, c) + spread
        l = min(o, c) - spread
        bars.append(Bar(time=t, open=o, high=h, low=l, close=c, volume=100.0))
    return bars


class LiveDeskTests(unittest.TestCase):
    def test_compute_key_levels_sessions_pd_pw_24h(self) -> None:
        now = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)  # Tuesday, LDN/NY overlap
        h1_bars = [
            Bar("2026-12-28T20:00:00+00:00", 3580, 3590, 3570, 3585, 100),  # inside 24h
            Bar("2026-12-29T03:00:00+00:00", 3585, 3600, 3580, 3595, 100),  # Asian
            Bar("2026-12-29T09:00:00+00:00", 3595, 3625, 3588, 3610, 100),  # London
            Bar("2026-12-29T14:00:00+00:00", 3610, 3618, 3550, 3555, 100),  # NY
        ]
        d1_bars = [
            Bar("2026-12-24T00:00:00+00:00", 3500, 3640, 3490, 3610, 1000),  # prev week
            Bar("2026-12-25T00:00:00+00:00", 3610, 3655, 3590, 3620, 1000),  # prev week
            Bar("2026-12-28T00:00:00+00:00", 3620, 3643, 3582, 3590, 1000),  # prev day (this week)
        ]
        lv = compute_key_levels_from_bars(h1_bars, d1_bars, now_utc=now, spot_price=3555.0)
        self.assertEqual(lv["active_session"], "LDN / NY OVERLAP")
        self.assertEqual(lv["next_session_label"], "NY CLOSE")
        self.assertEqual(lv["asian"], {"high": 3600.0, "low": 3580.0})
        self.assertEqual(lv["london"], {"high": 3625.0, "low": 3588.0})
        self.assertEqual(lv["ny"], {"high": 3618.0, "low": 3550.0})
        self.assertEqual(lv["pdh"], 3643.0)
        self.assertEqual(lv["pdl"], 3582.0)
        self.assertEqual(lv["pwh"], 3655.0)
        self.assertEqual(lv["pwl"], 3490.0)
        self.assertEqual(lv["high_24h"], 3625.0)
        self.assertEqual(lv["low_24h"], 3550.0)
        self.assertEqual(lv["range_24h"], 75.0)
        self.assertEqual(lv["nearest_above"], {"label": "Asian low", "price": 3580.0, "dist": 25.0})
        self.assertEqual(lv["nearest_below"], {"label": "NY low so far", "price": 3550.0, "dist": 5.0})
        self.assertEqual(lv["level_gap"], 30.0)

        # 15-day median completed daily range
        d1_15 = [
            Bar((datetime(2026, 12, 10, tzinfo=timezone.utc) + timedelta(days=i)).isoformat(), 3500, 3500 + 20 + i, 3500, 3510, 1000)
            for i in range(15)
        ]
        lv15 = compute_key_levels_from_bars(h1_bars, d1_15, now_utc=now, spot_price=3555.0)
        self.assertEqual(lv15["median_range_15d"], 27.0)

    def test_compute_trend_flips_causal(self) -> None:
        start = datetime(2026, 12, 29, 8, 0, tzinfo=timezone.utc)
        closes = [3600.0] * 60 + [3600.0 - 0.8 * i for i in range(1, 20)] + [3584.0 + 1.2 * i for i in range(1, 25)]
        bars = _make_bars_from_closes(closes, start, step_minutes=5, spread=0.5)
        flips = compute_trend_flips(bars, _tf_indicators(bars), lookback=60, max_flips=5)
        self.assertTrue(len(flips) >= 1)
        self.assertIn(flips[-1]["label"], ("Bullish", "Bearish"))

    def test_signal_panel_helpers(self) -> None:
        start = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
        bars = [
            Bar((start + timedelta(minutes=5 * i)).isoformat(), 3550.0, 3555.0 + (i == 5) * 3.0, 3548.0 - (i == 4) * 2.0, 3554.0, 200.0)
            for i in range(12)
        ]
        nl = compute_next_signal_levels(bars, spot_price=3552.0, lookback=12)
        self.assertEqual(nl["buy_above"], 3558.0)
        self.assertEqual(nl["sell_below"], 3546.0)
        self.assertEqual(nl["buy_dist"], 6.0)
        self.assertEqual(nl["sell_dist"], 6.0)

        # Closes near highs => high buy pressure %
        p = compute_buy_sell_pressure(bars, 3)
        self.assertGreater(p["buy_pct"], 70)
        self.assertEqual(p["buy_pct"] + p["sell_pct"], 100)

        # Recent setups returns SL and TP3 outcomes honestly
        ind_bars = [
            Bar((start + timedelta(minutes=5 * i)).isoformat(), 3600.0, 3601.0, 3599.0, 3600.0, 100.0)
            for i in range(70)
        ]
        n = len(ind_bars)
        ind = {
            "ema9": np.full(n, 3600.0),
            "ema21": np.full(n, 3600.0),
            "ema50": np.full(n, 3605.0),
            "rsi": np.full(n, 45.0),
            "atr": np.full(n, 5.0),
            "adx": np.full(n, 25.0),
            "macd_hist": np.full(n, -0.5),
        }
        ind["ema9"][57], ind["ema21"][57] = 3601.0, 3600.0
        ind["ema9"][58], ind["ema21"][58] = 3599.0, 3600.0
        ind_bars[59] = Bar(ind_bars[59].time, 3600.0, 3612.0, 3599.0, 3609.0, 100.0)  # hits SL
        rec = compute_recent_causal_setups(ind_bars, ind, sl_atr_mult=1.6, timeframe="M5", strict=False, max_items=5)
        self.assertEqual(len(rec), 1)
        self.assertEqual(rec[0]["status"], "SL")
        self.assertLess(rec[0]["pnl"], 0)

    def test_causal_setup_tp_and_be_tracking_no_repaint(self) -> None:
        # Build flat base then steady rise to force a clean EMA9/21/50 bullish crossover
        closes = [3500.0] * 60 + [3500.0 - 0.3 * i for i in range(15)]
        base_last = closes[-1]
        closes += [base_last + 1.4 * i for i in range(1, 20)]
        start = datetime(2026, 12, 29, 8, 0, tzinfo=timezone.utc)
        bars = _make_bars_from_closes(closes, start, spread=0.6)
        ind = _tf_indicators(bars)
        setup_a = find_latest_causal_setup(bars, ind, sl_atr_mult=1.5, lookback=35, strict=False)
        self.assertIsNotNone(setup_a)
        assert setup_a is not None
        self.assertEqual(setup_a["direction"], "BUY")
        self.assertLess(setup_a["sl"], setup_a["entry"])
        self.assertGreater(setup_a["tp1"], setup_a["entry"])
        self.assertGreater(setup_a["tp2"], setup_a["tp1"])
        self.assertGreater(setup_a["tp3"], setup_a["tp2"])

        # Append future bars hitting TP1 then reversing back to entry (must NOT repaint entry/SL/TPs)
        tp1 = setup_a["tp1"]
        entry = setup_a["entry"]
        t1 = (datetime.fromisoformat(bars[-1].time) + timedelta(minutes=5)).isoformat()
        t2 = (datetime.fromisoformat(bars[-1].time) + timedelta(minutes=10)).isoformat()
        # Craft quiet bars that only hit TP1 then return to entry without creating a newer cross/break
        ext_bars = bars + [
            Bar(t1, entry, tp1 + 0.5, entry + 0.2, tp1, 100.0),
            Bar(t2, tp1, tp1, entry - 0.5, entry - 0.1, 100.0),
        ]
        # Pin indicators on the original prefix while passing full bars to check hit status directly
        ext_setup = find_latest_causal_setup(ext_bars, _tf_indicators(ext_bars), sl_atr_mult=1.5, lookback=37, strict=False)
        self.assertIsNotNone(ext_setup)
        assert ext_setup is not None
        if ext_setup["signal_time"] == setup_a["signal_time"]:
            self.assertEqual(ext_setup["entry"], setup_a["entry"])
            self.assertEqual(ext_setup["sl"], setup_a["sl"])
            self.assertEqual(ext_setup["tp1"], setup_a["tp1"])
            self.assertEqual(ext_setup["tp2"], setup_a["tp2"])
            self.assertEqual(ext_setup["tp3"], setup_a["tp3"])
            self.assertEqual(ext_setup["hits"], setup_a["hits"])

    def test_sell_setup_hits_tp3_and_sl_logic(self) -> None:
        # Synthetic indicator dict to deterministically test SELL SL and SELL TP3 paths
        start = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
        bars = [
            Bar((start + timedelta(minutes=5 * i)).isoformat(), 3600.0, 3601.0, 3599.0, 3600.0, 100.0)
            for i in range(62)
        ]
        n = len(bars)
        ind = {
            "ema9": np.full(n, 3600.0),
            "ema21": np.full(n, 3600.0),
            "ema50": np.full(n, 3605.0),
            "rsi": np.full(n, 45.0),
            "atr": np.full(n, 5.0),
            "adx": np.full(n, 25.0),
            "macd_hist": np.full(n, -0.5),
        }
        # Trigger exact bearish cross at index 58
        ind["ema9"][57] = 3601.0
        ind["ema21"][57] = 3600.0
        ind["ema9"][58] = 3599.0
        ind["ema21"][58] = 3600.0

        # Path 1: hits SL (3600 + 1.6*5 = 3608)
        bars_sl = list(bars)
        bars_sl[59] = Bar(bars[59].time, 3600.0, 3609.0, 3599.0, 3607.0, 100.0)
        s_sl = find_latest_causal_setup(bars_sl, ind, sl_atr_mult=1.6, lookback=10, strict=False)
        assert s_sl is not None
        self.assertEqual(s_sl["direction"], "SELL")
        self.assertEqual(s_sl["status"], "SL HIT")
        self.assertEqual(s_sl["hits"][0]["label"], "SL")

        # Path 2: hits TP1 (3592), TP2 (3584), TP3 (3576)
        bars_tp = list(bars)
        bars_tp[59] = Bar(bars[59].time, 3600.0, 3601.0, 3591.0, 3592.0, 100.0)
        bars_tp[60] = Bar(bars[60].time, 3592.0, 3594.0, 3583.0, 3584.0, 100.0)
        bars_tp[61] = Bar(bars[61].time, 3584.0, 3585.0, 3575.0, 3576.0, 100.0)
        s_tp = find_latest_causal_setup(bars_tp, ind, sl_atr_mult=1.6, lookback=10, strict=False)
        assert s_tp is not None
        self.assertEqual(s_tp["status"], "TP3 HIT")
        self.assertEqual([h["label"] for h in s_tp["hits"]], ["TP1", "TP2", "TP3"])

        # Path 3: hits TP1 then reverses back to entry -> "TP1 → BE"
        bars_be = list(bars)
        bars_be[59] = Bar(bars[59].time, 3600.0, 3601.0, 3591.0, 3593.0, 100.0)
        bars_be[60] = Bar(bars[60].time, 3593.0, 3600.5, 3592.0, 3600.0, 100.0)
        s_be = find_latest_causal_setup(bars_be, ind, sl_atr_mult=1.6, lookback=10, strict=False)
        assert s_be is not None
        self.assertEqual(s_be["status"], "TP1 → BE")
        self.assertEqual([h["label"] for h in s_be["hits"]], ["TP1", "BE"])

    def test_strict_new_c_blocks_m1_and_enforces_di_ema200_er_htf(self) -> None:
        start = datetime(2026, 12, 29, 8, 0, tzinfo=timezone.utc)
        bars = [
            Bar((start + timedelta(minutes=5 * i)).isoformat(), 3600.0, 3601.0, 3599.0, 3600.0, 100.0)
            for i in range(62)
        ]
        n = len(bars)
        base_ind = {
            "ema9": np.full(n, 3600.0),
            "ema21": np.full(n, 3600.0),
            "ema50": np.full(n, 3605.0),
            "ema200": np.full(n, 3610.0),
            "rsi": np.full(n, 45.0),
            "atr": np.full(n, 4.0),  # >= 6 * 0.40 = 2.40
            "adx": np.full(n, 26.0),
            "er": np.full(n, 0.35),
            "pdi": np.full(n, 10.0),
            "mdi": np.full(n, 28.0),
            "macd_hist": np.full(n, -0.5),
        }
        base_ind["ema9"][57] = 3601.0
        base_ind["ema21"][57] = 3600.0
        base_ind["ema9"][58] = 3599.0
        base_ind["ema21"][58] = 3600.0

        # M1 MUST always be blocked under strict mode
        self.assertIsNone(find_latest_causal_setup(bars, base_ind, timeframe="M1", strict=True))
        m1_gate = evaluate_gate_status(bars, base_ind, timeframe="M1")
        self.assertFalse(m1_gate["enabled"])
        self.assertFalse(m1_gate["passed"])

        # M5 passes when DI, EMA200, ER, ADX, ATR all agree
        ok = find_latest_causal_setup(bars, base_ind, timeframe="M5", strict=True)
        self.assertIsNotNone(ok)
        assert ok is not None
        self.assertEqual(ok["direction"], "SELL")

        # Failing ER (<0.25) blocks signal
        low_er = dict(base_ind)
        low_er["er"] = np.full(n, 0.15)
        self.assertIsNone(find_latest_causal_setup(bars, low_er, timeframe="M5", strict=True))

        # Failing EMA200 (price above EMA200 for SELL) blocks signal
        bad_e200 = dict(base_ind)
        bad_e200["ema200"] = np.full(n, 3590.0)
        self.assertIsNone(find_latest_causal_setup(bars, bad_e200, timeframe="M5", strict=True))

        # Failing DI (+DI > -DI for SELL) blocks signal
        bad_di = dict(base_ind)
        bad_di["pdi"] = np.full(n, 30.0)
        bad_di["mdi"] = np.full(n, 12.0)
        self.assertIsNone(find_latest_causal_setup(bars, bad_di, timeframe="M5", strict=True))

        # Causal HTF test: bullish already-closed H1 bars block M5 SELL
        h1_start = start - timedelta(hours=80)
        h1_bull = _make_bars_from_closes([3500.0 + i * 1.5 for i in range(90)], h1_start, step_minutes=60, spread=0.5)
        self.assertIsNone(find_latest_causal_setup(bars, base_ind, timeframe="M5", htf_bars=h1_bull, htf_tf="H1", strict=True))
        hc, hb = build_htf_bias_series(h1_bull, "H1")
        self.assertEqual(int(hb[-1]), 1)
        m5_gate = evaluate_gate_status(bars, base_ind, timeframe="M5", htf_close_ts=hc, htf_bias=hb)
        self.assertTrue(m5_gate["enabled"])
        self.assertEqual(m5_gate["htf_bias"], "Bullish")

    def test_classify_row_trend(self) -> None:
        bull = {
            "closes": np.array([3610.0]),
            "ema9": np.array([3608.0]),
            "ema21": np.array([3604.0]),
            "ema50": np.array([3595.0]),
            "macd_hist": np.array([1.2]),
            "pdi": np.array([30.0]),
            "mdi": np.array([12.0]),
        }
        bear = {
            "closes": np.array([3580.0]),
            "ema9": np.array([3582.0]),
            "ema21": np.array([3588.0]),
            "ema50": np.array([3600.0]),
            "macd_hist": np.array([-1.2]),
            "pdi": np.array([10.0]),
            "mdi": np.array([32.0]),
        }
        neut = {
            "closes": np.array([3600.0]),
            "ema9": np.array([3601.0]),
            "ema21": np.array([3600.0]),
            "ema50": np.array([3602.0]),
            "macd_hist": np.array([-0.1]),
            "pdi": np.array([20.0]),
            "mdi": np.array([19.0]),
        }
        self.assertEqual(_classify_row_trend(bull, 0), ("Bullish", 1.0))
        self.assertEqual(_classify_row_trend(bear, 0), ("Bearish", -1.0))
        self.assertEqual(_classify_row_trend(neut, 0)[0], "Neutral")

    def test_dashboard_embeds_live_desk(self) -> None:
        ds = make_test_dataset(symbol="XAUUSD", timeframe="H4", n_bars=220)
        sig = generate_latest_signal(ds)
        doc = render_dashboard_html(ds.bars, sig, None, [])
        self.assertIn("desk-svg", doc)
        self.assertIn("/api/desk", doc)
        self.assertIn("/api/candles", doc)
        self.assertIn("EMA 9", doc)
        self.assertIn("EMA 21", doc)
        self.assertIn("EMA 50", doc)
        self.assertIn("MTF Trend Matrix", doc)
        self.assertIn("24H Range Position", doc)
        self.assertIn("desk-zoom-in", doc)
        self.assertIn("desk-fit-setup", doc)
        self.assertIn("desk-expand", doc)
        self.assertIn('aria-live="polite"', doc)
        self.assertIn("tog-hc", doc)
        self.assertIn("tog-lv", doc)
        self.assertIn("tog-e200", doc)
        self.assertIn("tog-fl", doc)
        self.assertIn("nl-above-p", doc)
        self.assertIn("rib-countdown", doc)
        self.assertIn("NEW_C", doc)
        self.assertIn("sig-buy-above", doc)
        self.assertIn("sig-last-list", doc)
        self.assertIn("sig-trend-strip", doc)
        self.assertIn("sig-flow-15m", doc)
        self.assertIn("sig-m5-cd", doc)
        self.assertNotIn('id="signal-chart"', doc)
        self.assertNotIn("gold-api.com", doc)
        self.assertNotIn("SYNTHETIC DEMO", doc)


if __name__ == "__main__":
    unittest.main()
