"""Real-time MT5 desk analytics: M1..D1 matrix, session/day/week levels, and causal TP1/TP2/TP3 tracker."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np

from .data import (
    MT5_GOLD_CANDIDATES,
    _pick_mt5_symbol,
    _wait_for_tick,
    compute_server_utc_offset_seconds,
    drop_unclosed_bars,
    server_epoch_to_utc_iso,
)
from .indicators import adx, atr, efficiency_ratio, ema, macd, rsi
from .models import Bar

DESK_TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")


def _rates_to_bars(rates: object, offset_s: int) -> list[Bar]:
    out: list[Bar] = []
    for r in rates:  # type: ignore[attr-defined]
        out.append(
            Bar(
                time=server_epoch_to_utc_iso(int(r["time"]), offset_s),  # type: ignore[index]
                open=float(r["open"]),  # type: ignore[index]
                high=float(r["high"]),  # type: ignore[index]
                low=float(r["low"]),  # type: ignore[index]
                close=float(r["close"]),  # type: ignore[index]
                volume=float(r["tick_volume"]),  # type: ignore[index]
            )
        )
    return out


def _tf_indicators(bars: list[Bar]) -> dict[str, Any]:
    closes = np.array([b.close for b in bars], dtype=float)
    highs = np.array([b.high for b in bars], dtype=float)
    lows = np.array([b.low for b in bars], dtype=float)
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    e50 = ema(closes, 50)
    e200 = ema(closes, 200)
    r14 = rsi(closes, 14)
    _, _, mh = macd(closes, 12, 26, 9)
    a14 = atr(highs, lows, closes, 14)
    adx14, pdi, mdi = adx(highs, lows, closes, 14)
    er20 = efficiency_ratio(closes, 20)
    return {
        "closes": closes,
        "highs": highs,
        "lows": lows,
        "ema9": e9,
        "ema21": e21,
        "ema50": e50,
        "ema200": e200,
        "rsi": r14,
        "macd_hist": mh,
        "atr": a14,
        "adx": adx14,
        "pdi": pdi,
        "mdi": mdi,
        "er": er20,
    }


def _classify_row_trend(ind: dict[str, Any], idx: int) -> tuple[str, float]:
    c = float(ind["closes"][idx])
    e9 = float(ind["ema9"][idx]) if np.isfinite(ind["ema9"][idx]) else c
    e21 = float(ind["ema21"][idx]) if np.isfinite(ind["ema21"][idx]) else c
    e50 = float(ind["ema50"][idx]) if np.isfinite(ind["ema50"][idx]) else c
    mh = float(ind["macd_hist"][idx]) if np.isfinite(ind["macd_hist"][idx]) else 0.0
    pdi = float(ind["pdi"][idx]) if np.isfinite(ind["pdi"][idx]) else 0.0
    mdi = float(ind["mdi"][idx]) if np.isfinite(ind["mdi"][idx]) else 0.0

    pts = 0
    if e9 > e21:
        pts += 1
    elif e9 < e21:
        pts -= 1
    if e21 > e50:
        pts += 1
    elif e21 < e50:
        pts -= 1
    if c > e50:
        pts += 1
    elif c < e50:
        pts -= 1
    if mh > 0:
        pts += 1
    elif mh < 0:
        pts -= 1
    if pdi > mdi:
        pts += 1
    elif mdi > pdi:
        pts -= 1

    if pts >= 3:
        return "Bullish", round(pts / 5.0, 2)
    if pts <= -3:
        return "Bearish", round(pts / 5.0, 2)
    return "Neutral", round(pts / 5.0, 2)


def compute_key_levels_from_bars(
    h1_bars: list[Bar],
    d1_bars: list[Bar],
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Compute real Asian/London/NY session H/L, PDH/PDL, PWH/PWL, and 24H range."""
    now = now_utc if now_utc is not None else datetime.now(timezone.utc)
    today = now.date()

    def _hl(subset: list[Bar]) -> dict[str, float | None]:
        if not subset:
            return {"high": None, "low": None}
        return {"high": round(max(b.high for b in subset), 2), "low": round(min(b.low for b in subset), 2)}

    asian: list[Bar] = []
    london: list[Bar] = []
    ny: list[Bar] = []
    last_24h: list[Bar] = []
    cutoff_24h = now - timedelta(hours=24)

    for b in h1_bars:
        dt = datetime.fromisoformat(b.time.replace("Z", "+00:00")).astimezone(timezone.utc)
        if dt >= cutoff_24h:
            last_24h.append(b)
        if dt.date() == today:
            if 0 <= dt.hour < 7:
                asian.append(b)
            elif 7 <= dt.hour < 13:
                london.append(b)
            elif 13 <= dt.hour < 21:
                ny.append(b)

    # Previous calendar day high/low from D1 (fallback to yesterday H1)
    pdh = pdl = pwh = pwl = None
    if d1_bars:
        prev_d = d1_bars[-1]
        dt_last = datetime.fromisoformat(prev_d.time.replace("Z", "+00:00")).astimezone(timezone.utc)
        if dt_last.date() >= today:
            prev_d = d1_bars[-2] if len(d1_bars) >= 2 else None
        if prev_d is not None:
            pdh, pdl = round(prev_d.high, 2), round(prev_d.low, 2)

    # Previous ISO week H/L from D1
    cur_week = now.isocalendar()[:2]
    prev_week_bars = [
        b for b in d1_bars
        if datetime.fromisoformat(b.time.replace("Z", "+00:00")).astimezone(timezone.utc).isocalendar()[:2] < cur_week
    ]
    if prev_week_bars:
        target_week = datetime.fromisoformat(prev_week_bars[-1].time.replace("Z", "+00:00")).astimezone(timezone.utc).isocalendar()[:2]
        wk_chunk = [
            b for b in prev_week_bars
            if datetime.fromisoformat(b.time.replace("Z", "+00:00")).astimezone(timezone.utc).isocalendar()[:2] == target_week
        ]
        pwh = round(max(b.high for b in wk_chunk), 2)
        pwl = round(min(b.low for b in wk_chunk), 2)

    h24 = _hl(last_24h)
    r24 = round(h24["high"] - h24["low"], 2) if (h24["high"] is not None and h24["low"] is not None) else None

    if 7 <= now.hour < 13:
        active_session = "LONDON"
    elif 13 <= now.hour < 17:
        active_session = "LDN / NY OVERLAP"
    elif 17 <= now.hour < 21:
        active_session = "NEW YORK"
    elif 21 <= now.hour < 23:
        active_session = "ROLLOVER"
    else:
        active_session = "ASIAN"

    return {
        "active_session": active_session,
        "asian": _hl(asian),
        "london": _hl(london),
        "ny": _hl(ny),
        "pdh": pdh,
        "pdl": pdl,
        "pwh": pwh,
        "pwl": pwl,
        "high_24h": h24["high"],
        "low_24h": h24["low"],
        "range_24h": r24,
    }


def find_latest_causal_setup(
    bars: list[Bar],
    ind: dict[str, Any],
    sl_atr_mult: float = 1.6,
    lookback: int = 80,
) -> dict[str, Any] | None:
    """Find the most recent REAL causal setup (EMA9/21/50 + MACD + RSI + ADX>=18) and track TP1/TP2/TP3/SL hits.

    Zero repainting: entry is fixed at the signal bar's closed price, and subsequent closed bars
    check whether TP1 (1R), TP2 (2R), TP3 (3R), or SL were reached.
    """
    n = len(bars)
    if n < 60:
        return None
    start = max(55, n - lookback)
    setup_idx = -1
    direction = ""
    for i in range(start, n):
        e9 = ind["ema9"][i]
        e21 = ind["ema21"][i]
        e50 = ind["ema50"][i]
        r = ind["rsi"][i]
        a = ind["atr"][i]
        ax = ind["adx"][i]
        mh = ind["macd_hist"][i]
        mh_prev = ind["macd_hist"][i - 1]
        if not all(np.isfinite(x) for x in (e9, e21, e50, r, a, ax, mh, mh_prev)):
            continue
        if ax < 18.0:
            continue
        prev_e9 = ind["ema9"][i - 1]
        prev_e21 = ind["ema21"][i - 1]
        bull_cross = prev_e9 <= prev_e21 and e9 > e21
        bear_cross = prev_e9 >= prev_e21 and e9 < e21
        bull_break = e9 > e21 > e50 and mh > 0 and mh_prev <= 0 and 45 <= r <= 72
        bear_break = e9 < e21 < e50 and mh < 0 and mh_prev >= 0 and 28 <= r <= 55
        if (bull_cross and bars[i].close > e50 and 45 <= r <= 72) or bull_break:
            setup_idx, direction = i, "BUY"
        elif (bear_cross and bars[i].close < e50 and 28 <= r <= 55) or bear_break:
            setup_idx, direction = i, "SELL"

    if setup_idx < 0:
        return None

    entry = float(bars[setup_idx].close)
    atr_v = float(ind["atr"][setup_idx])
    sl_dist = max(2.0, round(sl_atr_mult * atr_v, 2))
    if direction == "BUY":
        sl = round(entry - sl_dist, 2)
        tp1 = round(entry + sl_dist * 1.0, 2)
        tp2 = round(entry + sl_dist * 2.0, 2)
        tp3 = round(entry + sl_dist * 3.0, 2)
    else:
        sl = round(entry + sl_dist, 2)
        tp1 = round(entry - sl_dist * 1.0, 2)
        tp2 = round(entry - sl_dist * 2.0, 2)
        tp3 = round(entry - sl_dist * 3.0, 2)

    hits: list[dict[str, Any]] = []
    tp1_hit = tp2_hit = tp3_hit = sl_hit = be_hit = False
    for j in range(setup_idx + 1, n):
        b = bars[j]
        if direction == "BUY":
            if not tp1_hit and b.low <= sl:
                sl_hit = True
                hits.append({"label": "SL", "time": b.time, "price": sl})
                break
            if not tp1_hit and b.high >= tp1:
                tp1_hit = True
                hits.append({"label": "TP1", "time": b.time, "price": tp1})
            elif tp1_hit and b.low <= entry:
                be_hit = True
                hits.append({"label": "BE", "time": b.time, "price": round(entry, 2)})
                break
            if tp1_hit and not tp2_hit and b.high >= tp2:
                tp2_hit = True
                hits.append({"label": "TP2", "time": b.time, "price": tp2})
            if tp2_hit and not tp3_hit and b.high >= tp3:
                tp3_hit = True
                hits.append({"label": "TP3", "time": b.time, "price": tp3})
                break
        else:
            if not tp1_hit and b.high >= sl:
                sl_hit = True
                hits.append({"label": "SL", "time": b.time, "price": sl})
                break
            if not tp1_hit and b.low <= tp1:
                tp1_hit = True
                hits.append({"label": "TP1", "time": b.time, "price": tp1})
            elif tp1_hit and b.high >= entry:
                be_hit = True
                hits.append({"label": "BE", "time": b.time, "price": round(entry, 2)})
                break
            if tp1_hit and not tp2_hit and b.low <= tp2:
                tp2_hit = True
                hits.append({"label": "TP2", "time": b.time, "price": tp2})
            if tp2_hit and not tp3_hit and b.low <= tp3:
                tp3_hit = True
                hits.append({"label": "TP3", "time": b.time, "price": tp3})
                break

    if tp3_hit:
        status = "TP3 HIT"
    elif tp2_hit:
        status = "TP2 → BE" if be_hit else "TP2 HIT"
    elif tp1_hit:
        status = "TP1 → BE" if be_hit else "TP1 HIT"
    elif sl_hit:
        status = "SL HIT"
    else:
        status = "ACTIVE"
    return {
        "direction": direction,
        "signal_time": bars[setup_idx].time,
        "entry": round(entry, 2),
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "sl_distance": sl_dist,
        "status": status,
        "hits": hits,
    }


def _tf_map(mt5: object) -> dict[str, int]:
    return {
        "M1": mt5.TIMEFRAME_M1,  # type: ignore[attr-defined]
        "M5": mt5.TIMEFRAME_M5,  # type: ignore[attr-defined]
        "M15": mt5.TIMEFRAME_M15,  # type: ignore[attr-defined]
        "M30": mt5.TIMEFRAME_M30,  # type: ignore[attr-defined]
        "H1": mt5.TIMEFRAME_H1,  # type: ignore[attr-defined]
        "H4": mt5.TIMEFRAME_H4,  # type: ignore[attr-defined]
        "D1": mt5.TIMEFRAME_D1,  # type: ignore[attr-defined]
    }


def fetch_mt5_desk_snapshot(
    mt5_symbol: str | None = None,
    server_utc_offset_hours: float | None = None,
) -> dict[str, Any]:
    """Return M1..D1 live matrix, real session/day/week key levels, and live MT5 tick."""
    import MetaTrader5 as mt5  # type: ignore

    if not mt5.initialize():
        raise RuntimeError(f"MT5 initialize() failed: {mt5.last_error()}")
    try:
        candidates = ([mt5_symbol] if mt5_symbol else []) + list(MT5_GOLD_CANDIDATES)
        chosen = _pick_mt5_symbol(mt5, candidates)
        if chosen is None:
            raise RuntimeError(f"Gold symbol not found in MT5 Market Watch: {candidates}")
        tick = _wait_for_tick(mt5, chosen)
        if tick is None or float(tick.time) <= 0.0:
            raise RuntimeError(f"No live tick returned by MT5 for {chosen}.")
        offset_s = compute_server_utc_offset_seconds(float(tick.time), explicit_offset_hours=server_utc_offset_hours)
        tf_ids = _tf_map(mt5)

        matrix: list[dict[str, Any]] = []
        m5_bars: list[Bar] = []
        h1_bars: list[Bar] = []
        d1_bars: list[Bar] = []
        bull_count = 0
        bear_count = 0

        for tf in DESK_TIMEFRAMES:
            rates = mt5.copy_rates_from_pos(chosen, tf_ids[tf], 1, 220)
            if rates is None or len(rates) < 60:
                matrix.append({"timeframe": tf, "trend": "N/A", "score": 0.0, "rsi": None, "adx": None, "er": None, "close": None})
                continue
            bars = drop_unclosed_bars(_rates_to_bars(rates, offset_s), tf)
            if not bars:
                bars = _rates_to_bars(rates, offset_s)
            if tf == "M5":
                m5_bars = bars
            elif tf == "H1":
                h1_bars = bars
            elif tf == "D1":
                d1_bars = bars
            ind = _tf_indicators(bars)
            idx = len(bars) - 1
            trend, sc = _classify_row_trend(ind, idx)
            if trend == "Bullish":
                bull_count += 1
            elif trend == "Bearish":
                bear_count += 1
            matrix.append(
                {
                    "timeframe": tf,
                    "bar_time": bars[-1].time,
                    "close": round(bars[-1].close, 2),
                    "trend": trend,
                    "score": sc,
                    "rsi": round(float(ind["rsi"][idx]), 1) if np.isfinite(ind["rsi"][idx]) else None,
                    "adx": round(float(ind["adx"][idx]), 1) if np.isfinite(ind["adx"][idx]) else None,
                    "er": round(float(ind["er"][idx]), 2) if np.isfinite(ind["er"][idx]) else None,
                    "ema9": round(float(ind["ema9"][idx]), 2) if np.isfinite(ind["ema9"][idx]) else None,
                    "ema21": round(float(ind["ema21"][idx]), 2) if np.isfinite(ind["ema21"][idx]) else None,
                    "ema50": round(float(ind["ema50"][idx]), 2) if np.isfinite(ind["ema50"][idx]) else None,
                }
            )

        if bull_count >= 5:
            overall_trend = "Bullish"
        elif bear_count >= 5:
            overall_trend = "Bearish"
        elif bull_count > bear_count:
            overall_trend = "Bullish"
        elif bear_count > bull_count:
            overall_trend = "Bearish"
        else:
            overall_trend = "Mixed"

        # Current position from M5 closed-bar causal setup (reuse loop bars)
        m5_setup = None
        if len(m5_bars) >= 80:
            m5_setup = find_latest_causal_setup(m5_bars, _tf_indicators(m5_bars), sl_atr_mult=1.6, lookback=90)

        cur_pos = "Neutral"
        if m5_setup and m5_setup["status"] in ("ACTIVE", "TP1 HIT", "TP2 HIT"):
            cur_pos = "Bullish" if m5_setup["direction"] == "BUY" else "Bearish"
        else:
            cur_pos = overall_trend

        levels = compute_key_levels_from_bars(h1_bars, d1_bars)
        bid = float(tick.bid)
        ask = float(tick.ask)
        mid = round((bid + ask) / 2.0, 2)
        range_pos = None
        if levels["high_24h"] is not None and levels["low_24h"] is not None and levels["high_24h"] > levels["low_24h"]:
            range_pos = round(max(0.0, min(100.0, (mid - levels["low_24h"]) / (levels["high_24h"] - levels["low_24h"]) * 100.0)), 1)

        tick_utc = datetime.fromtimestamp(float(tick.time) - offset_s, tz=timezone.utc)
        age_s = max(0.0, (datetime.now(timezone.utc) - tick_utc).total_seconds())
        return {
            "source": "mt5",
            "symbol": chosen,
            "server_utc_offset_hours": round(offset_s / 3600.0, 2),
            "tick": {
                "bid": round(bid, 2),
                "ask": round(ask, 2),
                "mid": mid,
                "spread": round(ask - bid, 2),
                "time_utc": tick_utc.isoformat(),
                "age_seconds": round(age_s, 1),
                "stale": age_s > 120.0,
            },
            "current_position": cur_pos,
            "current_trend": overall_trend,
            "bullish_tfs": bull_count,
            "bearish_tfs": bear_count,
            "matrix": matrix,
            "levels": levels,
            "range_pos_pct": range_pos,
            "m5_setup": m5_setup,
        }
    finally:
        mt5.shutdown()


def fetch_mt5_candles_payload(
    timeframe: str = "M5",
    count: int = 120,
    mt5_symbol: str | None = None,
    server_utc_offset_hours: float | None = None,
) -> dict[str, Any]:
    """Return live + closed candles with EMA9/21/50, RSI, MACD, ADX, and causal TP1/TP2/TP3 setup."""
    import MetaTrader5 as mt5  # type: ignore

    tf_u = timeframe.upper()
    if tf_u not in DESK_TIMEFRAMES:
        raise ValueError(f"Unsupported timeframe '{timeframe}'. Choose from {DESK_TIMEFRAMES}.")
    if not mt5.initialize():
        raise RuntimeError(f"MT5 initialize() failed: {mt5.last_error()}")
    try:
        candidates = ([mt5_symbol] if mt5_symbol else []) + list(MT5_GOLD_CANDIDATES)
        chosen = _pick_mt5_symbol(mt5, candidates)
        if chosen is None:
            raise RuntimeError(f"Gold symbol not found in MT5 Market Watch: {candidates}")
        tick = _wait_for_tick(mt5, chosen)
        if tick is None or float(tick.time) <= 0.0:
            raise RuntimeError(f"No live tick returned by MT5 for {chosen}.")
        offset_s = compute_server_utc_offset_seconds(float(tick.time), explicit_offset_hours=server_utc_offset_hours)
        tf_ids = _tf_map(mt5)

        # Fetch closed + forming bar (start_pos=0) strictly for chart visualization; setup uses closed bars only!
        fetch_n = max(count + 80, 220)
        rates = mt5.copy_rates_from_pos(chosen, tf_ids[tf_u], 0, fetch_n)
        if rates is None or len(rates) < 60:
            raise RuntimeError(f"MT5 returned insufficient {tf_u} candles for {chosen}.")
        all_bars = _rates_to_bars(rates, offset_s)
        closed_bars = all_bars[:-1] if len(all_bars) > 1 else all_bars
        ind_closed = _tf_indicators(closed_bars)
        ind_all = _tf_indicators(all_bars)

        setup = find_latest_causal_setup(closed_bars, ind_closed, sl_atr_mult=1.6, lookback=min(90, len(closed_bars) - 56))
        trend_lbl, trend_sc = _classify_row_trend(ind_closed, len(closed_bars) - 1)

        slice_start = max(0, len(all_bars) - count)
        candles_out = []
        for i in range(slice_start, len(all_bars)):
            b = all_bars[i]
            candles_out.append(
                {
                    "t": b.time,
                    "o": round(b.open, 2),
                    "h": round(b.high, 2),
                    "l": round(b.low, 2),
                    "c": round(b.close, 2),
                    "ema9": round(float(ind_all["ema9"][i]), 2) if np.isfinite(ind_all["ema9"][i]) else None,
                    "ema21": round(float(ind_all["ema21"][i]), 2) if np.isfinite(ind_all["ema21"][i]) else None,
                    "ema50": round(float(ind_all["ema50"][i]), 2) if np.isfinite(ind_all["ema50"][i]) else None,
                    "live": (i == len(all_bars) - 1),
                }
            )
        last_c = len(closed_bars) - 1
        tick_utc = datetime.fromtimestamp(float(tick.time) - offset_s, tz=timezone.utc)
        age_s = max(0.0, (datetime.now(timezone.utc) - tick_utc).total_seconds())
        return {
            "source": "mt5",
            "symbol": chosen,
            "timeframe": tf_u,
            "trend": trend_lbl,
            "trend_score": trend_sc,
            "indicators": {
                "rsi": round(float(ind_closed["rsi"][last_c]), 1) if np.isfinite(ind_closed["rsi"][last_c]) else None,
                "macd_hist": round(float(ind_closed["macd_hist"][last_c]), 3) if np.isfinite(ind_closed["macd_hist"][last_c]) else None,
                "atr": round(float(ind_closed["atr"][last_c]), 2) if np.isfinite(ind_closed["atr"][last_c]) else None,
                "adx": round(float(ind_closed["adx"][last_c]), 1) if np.isfinite(ind_closed["adx"][last_c]) else None,
                "er": round(float(ind_closed["er"][last_c]), 2) if np.isfinite(ind_closed["er"][last_c]) else None,
            },
            "tick": {
                "bid": round(float(tick.bid), 2),
                "ask": round(float(tick.ask), 2),
                "mid": round((float(tick.bid) + float(tick.ask)) / 2.0, 2),
                "spread": round(float(tick.ask) - float(tick.bid), 2),
                "time_utc": tick_utc.isoformat(),
                "age_seconds": round(age_s, 1),
                "stale": age_s > 120.0,
            },
            "setup": setup,
            "candles": candles_out,
        }
    finally:
        mt5.shutdown()
