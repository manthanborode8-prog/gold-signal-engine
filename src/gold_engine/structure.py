"""Causal ICT/SMC structure, liquidity sweeps, FVGs, and Opening Range Breakout."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np

from .models import Bar


def confirmed_swings(
    highs: np.ndarray,
    lows: np.ndarray,
    end_idx: int,
    left: int = 3,
    right: int = 3,
    lookback: int = 120,
) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    """Return confirmed pivot highs and lows strictly visible at `end_idx` (no lookahead)."""
    start = max(left, end_idx - lookback)
    last_pivot = end_idx - right
    swing_highs: list[tuple[int, float]] = []
    swing_lows: list[tuple[int, float]] = []
    if last_pivot < start:
        return swing_highs, swing_lows

    for p in range(start, last_pivot + 1):
        h_val = float(highs[p])
        l_val = float(lows[p])
        left_h = highs[p - left : p]
        right_h = highs[p + 1 : p + right + 1]
        if h_val > float(np.max(left_h)) and h_val >= float(np.max(right_h)):
            swing_highs.append((p, h_val))
        left_l = lows[p - left : p]
        right_l = lows[p + 1 : p + right + 1]
        if l_val < float(np.min(left_l)) and l_val <= float(np.min(right_l)):
            swing_lows.append((p, l_val))
    return swing_highs, swing_lows


def analyze_structure_and_liquidity(
    idx: int,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    atr_val: float,
) -> tuple[float, dict[str, Any], list[str]]:
    """Score BOS/CHoCH, unmitigated FVGs, liquidity sweeps, and premium/discount location."""
    sh, sl = confirmed_swings(highs, lows, idx, left=3, right=3, lookback=120)
    close = float(closes[idx])
    safe_atr = max(atr_val, close * 0.001)
    notes: list[str] = []
    score = 0.0

    last_sh = sh[-1][1] if sh else None
    prev_sh = sh[-2][1] if len(sh) >= 2 else None
    last_sl = sl[-1][1] if sl else None
    prev_sl = sl[-2][1] if len(sl) >= 2 else None

    # 1. Swing progression (HH/HL vs LH/LL)
    if last_sh is not None and prev_sh is not None and last_sl is not None and prev_sl is not None:
        if last_sh > prev_sh and last_sl > prev_sl:
            score += 0.35
            notes.append(f"Bullish HH/HL structure ({last_sl:.2f} -> {last_sh:.2f})")
        elif last_sh < prev_sh and last_sl < prev_sl:
            score -= 0.35
            notes.append(f"Bearish LH/LL structure ({last_sh:.2f} -> {last_sl:.2f})")

    # 2. BOS (Break of Structure) on current/recent close
    recent_bos = "none"
    if last_sh is not None and close > last_sh:
        score += 0.40
        recent_bos = "bullish_bos"
        notes.append(f"Bullish BOS close above swing high {last_sh:.2f}")
    elif last_sl is not None and close < last_sl:
        score -= 0.40
        recent_bos = "bearish_bos"
        notes.append(f"Bearish BOS close below swing low {last_sl:.2f}")

    # 3. Liquidity sweep within last 4 bars (wick beyond confirmed swing, close back inside)
    sweep_state = "none"
    scan_start = max(0, idx - 3)
    if last_sl is not None:
        for k in range(idx, scan_start - 1, -1):
            # Only check sweep against a swing already confirmed before bar k
            if sl and sl[-1][0] + 3 < k and lows[k] < last_sl - 0.05 * safe_atr and closes[k] > last_sl:
                score += 0.35
                sweep_state = "bullish_ssl_sweep"
                notes.append(f"Sell-side liquidity sweep below {last_sl:.2f} reclaimed")
                break
    if sweep_state == "none" and last_sh is not None:
        for k in range(idx, scan_start - 1, -1):
            if sh and sh[-1][0] + 3 < k and highs[k] > last_sh + 0.05 * safe_atr and closes[k] < last_sh:
                score -= 0.35
                sweep_state = "bearish_bsl_sweep"
                notes.append(f"Buy-side liquidity sweep above {last_sh:.2f} rejected")
                break

    # 4. Unfilled Fair Value Gap (FVG) bias in last 20 bars
    bull_fvg = 0
    bear_fvg = 0
    fvg_start = max(2, idx - 20)
    for k in range(fvg_start, idx + 1):
        # Bullish FVG: low[k] > high[k-2]
        if lows[k] > highs[k - 2] + 0.1 * safe_atr:
            # Check if later candles up to idx did not fully fill below high[k-2]
            if k == idx or float(np.min(lows[k + 1 : idx + 1])) > highs[k - 2]:
                bull_fvg += 1
        # Bearish FVG: high[k] < low[k-2]
        if highs[k] < lows[k - 2] - 0.1 * safe_atr:
            if k == idx or float(np.max(highs[k + 1 : idx + 1])) < lows[k - 2]:
                bear_fvg += 1
    if bull_fvg > bear_fvg:
        score += min(0.20, 0.10 * (bull_fvg - bear_fvg))
    elif bear_fvg > bull_fvg:
        score -= min(0.20, 0.10 * (bear_fvg - bull_fvg))

    # 5. Dealing-range premium/discount nudge (only mild weight so it doesn't fight strong BOS)
    range_hi = float(np.max(highs[max(0, idx - 47) : idx + 1]))
    range_lo = float(np.min(lows[max(0, idx - 47) : idx + 1]))
    pos = (close - range_lo) / (range_hi - range_lo) if range_hi > range_lo else 0.5
    if pos < 0.25 and recent_bos != "bearish_bos":
        score += 0.10
    elif pos > 0.75 and recent_bos != "bullish_bos":
        score -= 0.10

    score = float(np.clip(score, -1.0, 1.0))
    metrics: dict[str, Any] = {
        "last_swing_high": round(last_sh, 2) if last_sh is not None else None,
        "last_swing_low": round(last_sl, 2) if last_sl is not None else None,
        "recent_bos": recent_bos,
        "liquidity_sweep": sweep_state,
        "bull_fvgs": bull_fvg,
        "bear_fvgs": bear_fvg,
        "range_position": round(pos, 3),
    }
    return score, metrics, notes


def analyze_orb_breakout(bars: list[Bar], idx: int, atr_val: float) -> tuple[float, dict[str, Any], str]:
    """Gold Asian-session / Opening Range Breakout (calibrated from gold-orb-ea)."""
    cur = bars[idx]
    cur_dt = datetime.fromisoformat(cur.time.replace("Z", "+00:00")).astimezone(timezone.utc)
    cur_date = cur_dt.date()

    # Collect earlier bars from the same UTC day up to 06:00 UTC (Asian session box)
    asian_bars: list[Bar] = []
    first_day_bars: list[Bar] = []
    for k in range(max(0, idx - 30), idx):
        dt_k = datetime.fromisoformat(bars[k].time.replace("Z", "+00:00")).astimezone(timezone.utc)
        if dt_k.date() != cur_date:
            continue
        first_day_bars.append(bars[k])
        if dt_k.hour < 7:
            asian_bars.append(bars[k])

    box = asian_bars if len(asian_bars) >= 3 else (first_day_bars[:4] if len(first_day_bars) >= 3 else [])
    if not box or cur_dt.hour < 7:
        # Still inside range-building window or insufficient bars (e.g., D1)
        return 0.0, {"orb_high": None, "orb_low": None, "status": "building_or_na"}, "ORB range building / N/A"

    orb_high = max(b.high for b in box)
    orb_low = min(b.low for b in box)
    width = orb_high - orb_low
    safe_atr = max(atr_val, cur.close * 0.001)

    if width < 0.3 * safe_atr:
        return 0.0, {"orb_high": round(orb_high, 2), "orb_low": round(orb_low, 2), "status": "too_narrow"}, "ORB range too narrow"

    # Breakout buffer to avoid single-tick wicks
    buf = 0.1 * safe_atr
    if cur.close > orb_high + buf:
        strength = min(1.0, 0.55 + (cur.close - orb_high) / (2.0 * safe_atr))
        return float(strength), {
            "orb_high": round(orb_high, 2),
            "orb_low": round(orb_low, 2),
            "status": "breakout_up",
        }, f"Bullish ORB breakout above {orb_high:.2f}"
    if cur.close < orb_low - buf:
        strength = min(1.0, 0.55 + (orb_low - cur.close) / (2.0 * safe_atr))
        return float(-strength), {
            "orb_high": round(orb_high, 2),
            "orb_low": round(orb_low, 2),
            "status": "breakout_down",
        }, f"Bearish ORB breakout below {orb_low:.2f}"

    return 0.0, {
        "orb_high": round(orb_high, 2),
        "orb_low": round(orb_low, 2),
        "status": "inside_range",
    }, f"Inside ORB range ({orb_low:.2f} - {orb_high:.2f})"
