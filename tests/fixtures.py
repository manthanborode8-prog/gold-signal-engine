"""Unit-test-only deterministic OHLCV fixture builder (never imported by src/gold_engine)."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from gold_engine.data import BAR_SECONDS
from gold_engine.models import Bar, MarketDataset


def make_test_bars(
    n_bars: int = 320,
    timeframe: str = "H1",
    seed: int = 42,
    start_price: float = 2900.0,
) -> tuple[list[Bar], list[Bar], list[Bar]]:
    """Create deterministic multi-regime candles purely for offline unit tests."""
    rng = random.Random(seed)
    step_s = BAR_SECONDS.get(timeframe.upper(), 3600)
    dt = datetime(2026, 9, 7, 0, 0, tzinfo=timezone.utc)

    gold_bars: list[Bar] = []
    dxy_bars: list[Bar] = []
    us10y_bars: list[Bar] = []
    price, dxy, tnx = start_price, 101.5, 4.15
    regimes = [
        (0.00045, 0.0022),
        (0.00000, 0.0018),
        (-0.00042, 0.0026),
        (0.00005, 0.0046),
        (0.00002, 0.0009),
        (0.00055, 0.0025),
    ]
    seg_len = max(40, n_bars // len(regimes))

    for i in range(n_bars):
        while dt.weekday() >= 5:
            dt += timedelta(seconds=step_s)
        drift, vol = regimes[min(i // seg_len, len(regimes) - 1)]
        hour = dt.hour
        sess_mult = 1.35 if 12 <= hour <= 17 else (1.15 if 7 <= hour <= 20 else 0.72)
        macro_shock = rng.gauss(0.0, 1.0)
        dxy_ret = -0.35 * drift + 0.0009 * macro_shock + rng.gauss(0.0, 0.0006)
        tnx_ret = -0.25 * drift + 0.0015 * macro_shock + rng.gauss(0.0, 0.0012)
        gold_ret = drift - 0.55 * dxy_ret + rng.gauss(0.0, vol * sess_mult)

        o = price
        c = max(500.0, o * (1.0 + gold_ret))
        h = max(o, c) + abs(rng.gauss(0.0, vol * sess_mult * 0.65)) * o
        l = max(500.0, min(o, c) - abs(rng.gauss(0.0, vol * sess_mult * 0.65)) * o)
        vol_qty = round((900 + abs(gold_ret) * 450000) * sess_mult * rng.uniform(0.7, 1.35))
        ts = dt.isoformat()

        gold_bars.append(Bar(ts, round(o, 2), round(h, 2), round(l, 2), round(c, 2), float(vol_qty)))
        dxy_c = max(70.0, dxy * (1.0 + dxy_ret))
        dxy_bars.append(Bar(ts, round(dxy, 3), round(max(dxy, dxy_c) * 1.0005, 3), round(min(dxy, dxy_c) * 0.9995, 3), round(dxy_c, 3), 1000.0))
        tnx_c = max(0.5, tnx * (1.0 + tnx_ret))
        us10y_bars.append(Bar(ts, round(tnx, 3), round(max(tnx, tnx_c) * 1.001, 3), round(min(tnx, tnx_c) * 0.999, 3), round(tnx_c, 3), 1000.0))

        price, dxy, tnx = c, dxy_c, tnx_c
        dt += timedelta(seconds=step_s)
    return gold_bars, dxy_bars, us10y_bars


def make_test_dataset(
    symbol: str = "XAUUSD",
    timeframe: str = "H1",
    n_bars: int = 320,
    seed: int = 42,
) -> MarketDataset:
    g, d, t = make_test_bars(n_bars=n_bars, timeframe=timeframe, seed=seed)
    return MarketDataset(
        symbol=symbol,
        broker_symbol="UNIT_TEST",
        timeframe=timeframe,
        source="unit_test",
        bars=g,
        dxy_bars=d,
        us10y_bars=t,
        note="Offline unit-test fixture only.",
    )
