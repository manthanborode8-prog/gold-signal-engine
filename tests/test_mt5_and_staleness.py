"""Tests for strict MT5 mode, server-time -> UTC fix, closed candles, staleness, and log isolation."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fixtures import make_test_dataset
from gold_engine.cli import HISTORY_FIELDS, _append_history
from gold_engine.dashboard import render_dashboard_html
from gold_engine.data import (
    compute_ice_dxy_value,
    compute_server_utc_offset_seconds,
    drop_unclosed_bars,
    load_market_data,
    server_epoch_to_utc_iso,
)
from gold_engine.engine import compute_staleness, generate_latest_signal
from gold_engine.models import Bar, LiveTick


class Mt5AndStalenessTests(unittest.TestCase):
    def test_auto_source_rejected_no_silent_fallback(self) -> None:
        with self.assertRaises(ValueError):
            load_market_data(source="auto")

    def test_mt5_fails_loudly_without_yahoo_fallback(self) -> None:
        with mock.patch.dict(sys.modules, {"MetaTrader5": None}):
            with self.assertRaises(RuntimeError) as ctx:
                load_market_data(source="mt5")
        self.assertIn("MT5", str(ctx.exception))

    def test_server_utc_offset_and_conversion(self) -> None:
        now_utc = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc).timestamp()
        # Broker server clock is UTC+2 (EET)
        server_tick = now_utc + 2 * 3600 + 30  # slight tick drift within rounding
        offset_s = compute_server_utc_offset_seconds(server_tick, now_utc_epoch=now_utc)
        self.assertEqual(offset_s, 7200)
        self.assertEqual(
            server_epoch_to_utc_iso(server_tick - 30, offset_s),
            "2026-12-28T12:00:00+00:00",
        )
        # Explicit offset works even when tick is old (e.g. weekend)
        self.assertEqual(
            compute_server_utc_offset_seconds(0.0, now_utc_epoch=now_utc, explicit_offset_hours=3.0),
            10800,
        )
        # Cached 13.25h-old tick (like right after PC wake-up) must be rejected, not fake UTC-11.25!
        with self.assertRaises(ValueError):
            compute_server_utc_offset_seconds(now_utc - 11.25 * 3600, now_utc_epoch=now_utc)

    def test_drop_unclosed_bars(self) -> None:
        now = datetime(2026, 12, 28, 14, 30, tzinfo=timezone.utc)
        bars = [
            Bar("2026-12-28T08:00:00+00:00", 3600, 3610, 3595, 3605, 100),  # closes 12:00 -> CLOSED
            Bar("2026-12-28T12:00:00+00:00", 3605, 3620, 3600, 3615, 120),  # closes 16:00 -> OPEN (drop!)
        ]
        closed = drop_unclosed_bars(bars, "H4", now_utc=now)
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0].time, "2026-12-28T08:00:00+00:00")
        # M1 and M5 must NOT fall back to 3600s (which would drop the latest hour!)
        m5_now = datetime(2026, 12, 29, 17, 8, tzinfo=timezone.utc)
        m5_bars = [
            Bar("2026-12-29T17:00:00+00:00", 3553, 3556, 3552, 3555, 100),  # closes 17:05 -> CLOSED
            Bar("2026-12-29T17:05:00+00:00", 3555, 3558, 3554, 3557, 100),  # closes 17:10 -> OPEN (drop!)
        ]
        self.assertEqual(len(drop_unclosed_bars(m5_bars, "M5", now_utc=m5_now)), 1)
        m1_bars = [
            Bar("2026-12-29T17:07:00+00:00", 3556, 3557, 3555, 3556, 50),   # closes 17:08 -> CLOSED
            Bar("2026-12-29T17:08:00+00:00", 3556, 3558, 3556, 3557, 20),   # closes 17:09 -> OPEN (drop!)
        ]
        self.assertEqual(len(drop_unclosed_bars(m1_bars, "M1", now_utc=m5_now)), 1)

    def test_staleness_detection(self) -> None:
        # Fresh weekday bar + fresh tick
        now = datetime(2026, 12, 28, 12, 10, tzinfo=timezone.utc)  # Monday
        stale, reason, _ = compute_staleness(
            "2026-12-28T08:00:00+00:00", "H4",
            live_tick_time=(now - timedelta(seconds=15)).isoformat(),
            now_utc=now,
        )
        self.assertFalse(stale, reason)

        # Stale tick (>120s)
        stale, reason, _ = compute_staleness(
            "2026-12-28T08:00:00+00:00", "H4",
            live_tick_time=(now - timedelta(seconds=300)).isoformat(),
            now_utc=now,
        )
        self.assertTrue(stale)
        self.assertIn("STALE", reason)

        # Stale closed bar (>8h 15m)
        stale, reason, _ = compute_staleness(
            "2026-12-27T20:00:00+00:00", "H4",
            live_tick_time=None,
            now_utc=now,
        )
        self.assertTrue(stale)
        self.assertIn("STALE", reason)

        # Weekend closure
        sat = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)
        stale, reason, _ = compute_staleness("2026-12-25T20:00:00+00:00", "H4", now_utc=sat)
        self.assertTrue(stale)
        self.assertIn("weekend", reason.lower())

    def test_dashboard_uses_mt5_only_no_gold_api(self) -> None:
        base = make_test_dataset(symbol="XAUUSD", timeframe="H4", n_bars=220)
        ds = type(base)(
            symbol="XAUUSD",
            broker_symbol="XAUUSDm",
            broker_name="TestBroker",
            timeframe="H4",
            source="mt5",
            bars=base.bars,
            dxy_bars=base.dxy_bars,
            us10y_bars=base.us10y_bars,
            macro_source="yahoo_delayed",
            server_utc_offset_hours=2.0,
            live_tick=LiveTick(time="2026-12-28T12:00:00+00:00", bid=3600.0, ask=3600.3, mid=3600.15, spread=0.3),
        )
        sig = generate_latest_signal(ds)
        mtf = [
            {"timeframe": "H1", "bar_time": "2026-12-29T15:00:00+00:00", "price": 3563.38, "ema_50": 3604.02, "rsi": 27.2, "adx": 18.3, "er": 0.25, "bias": "BEARISH", "action": "NEUTRAL", "grade": "NO_TRADE", "reason": "ADX < 22"},
        ]
        html_doc = render_dashboard_html(ds.bars, sig, None, [], mtf_overview=mtf)
        self.assertNotIn("api.gold-api.com", html_doc)
        self.assertIn("/api/live", html_doc)
        self.assertIn("/api/state", html_doc)
        self.assertIn("Multi-Timeframe Live Indicators", html_doc)
        self.assertIn("BEARISH BIAS", html_doc)
        self.assertIn("MACRO: DELAYED YAHOO", html_doc)
        self.assertIn("stale-banner", html_doc)
        self.assertIn("MT5: XAUUSDm", html_doc)
        self.assertIn("Server +2.00h", html_doc)

    def test_history_rejects_csv_and_test_rows(self) -> None:
        ds = make_test_dataset(symbol="XAUUSD", timeframe="H4", n_bars=180)
        sig = generate_latest_signal(ds)  # source == "unit_test"
        with tempfile.TemporaryDirectory() as tmp:
            hp = Path(tmp) / "signal_history.csv"
            # Pre-seed a bad csv row
            hp.write_text(
                ",".join(HISTORY_FIELDS)
                + "\n2026-01-01,2026-01-01,XAUUSD,H1,XAUUSD,csv,,0,false,3000,BUY,A,0.5,0.6,,ranging,3000,2990,3020\n",
                encoding="utf-8",
            )
            rows = _append_history(hp, sig)
            self.assertEqual(rows, [])

    def test_ice_dxy_formula_and_partial_live_badge(self) -> None:
        val = compute_ice_dxy_value(
            {
                "EURUSD": 1.0630,
                "USDJPY": 162.71,
                "GBPUSD": 1.2733,
                "USDCAD": 1.4405,
                "USDSEK": 10.5637,
                "USDCHF": 0.8682,
            }
        )
        self.assertIsNotNone(val)
        assert val is not None
        self.assertAlmostEqual(val, 106.76, places=1)
        self.assertIsNone(compute_ice_dxy_value({"EURUSD": 1.06}))

        base = make_test_dataset(symbol="XAUUSD", timeframe="H4", n_bars=220)
        ds = type(base)(
            symbol="XAUUSD",
            broker_symbol="XAUUSD",
            broker_name="MetaQuotes",
            timeframe="H4",
            source="mt5",
            bars=base.bars,
            dxy_bars=base.dxy_bars,
            us10y_bars=base.us10y_bars,
            macro_source="mt5_dxy_yahoo_us10y",
            dxy_source="mt5_ice_basket",
            us10y_source="yahoo_delayed",
            server_utc_offset_hours=2.0,
        )
        sig = generate_latest_signal(ds)
        doc = render_dashboard_html(ds.bars, sig, None, [])
        self.assertIn("DXY: LIVE MT5", doc)
        self.assertIn("US10Y: DELAYED", doc)
        self.assertIn("rib-dxy", doc)


if __name__ == "__main__":
    unittest.main()
