"""Causal macro context scorer for Gold (inverse DXY & US10Y yield impulse)."""

from __future__ import annotations

from bisect import bisect_right
from typing import Any

import numpy as np

from .models import Bar


def _causal_series_score(
    target_time: str,
    macro_bars: list[Bar],
    macro_times: list[str],
    lookback_short: int = 6,
    lookback_long: int = 18,
) -> tuple[float | None, float | None]:
    """Return (inverse_gold_score, pct_change_short) using ONLY macro bars <= target_time."""
    if not macro_bars:
        return None, None
    pos = bisect_right(macro_times, target_time) - 1
    if pos < lookback_short:
        return None, None
    now_c = macro_bars[pos].close
    short_c = macro_bars[pos - lookback_short].close
    if short_c <= 0.0:
        return None, None
    ret_s = (now_c - short_c) / short_c
    ret_l = 0.0
    if pos >= lookback_long and macro_bars[pos - lookback_long].close > 0.0:
        ret_l = (now_c - macro_bars[pos - lookback_long].close) / macro_bars[pos - lookback_long].close
    combined = 0.65 * ret_s + 0.35 * ret_l
    # Scale: ~0.4% move on DXY or ~2% relative move on yield is meaningful
    return float(combined), float(ret_s * 100.0)


def analyze_macro(
    target_time: str,
    dxy_bars: list[Bar],
    dxy_times: list[str],
    us10y_bars: list[Bar],
    us10y_times: list[str],
) -> tuple[float | None, dict[str, Any], str]:
    """Score inverse USD/yield macro impulse for gold in [-1, +1]; returns None if unavailable."""
    dxy_comb, dxy_pct = _causal_series_score(target_time, dxy_bars, dxy_times)
    tnx_comb, tnx_pct = _causal_series_score(target_time, us10y_bars, us10y_times)

    parts: list[tuple[float, float]] = []
    metrics: dict[str, Any] = {
        "dxy_chg_pct": round(dxy_pct, 3) if dxy_pct is not None else None,
        "us10y_chg_pct": round(tnx_pct, 3) if tnx_pct is not None else None,
    }
    labels: list[str] = []

    if dxy_comb is not None:
        # Falling DXY -> bullish gold
        dxy_score = float(-np.tanh(dxy_comb / 0.0035))
        parts.append((dxy_score, 0.65))
        trend = "falling (bullish gold)" if dxy_score > 0.15 else ("rising (bearish gold)" if dxy_score < -0.15 else "flat")
        labels.append(f"DXY {dxy_pct:+.2f}% {trend}")

    if tnx_comb is not None:
        # Falling US10Y yield -> bullish gold
        tnx_score = float(-np.tanh(tnx_comb / 0.015))
        parts.append((tnx_score, 0.35))
        trend = "easing" if tnx_score > 0.15 else ("rising" if tnx_score < -0.15 else "flat")
        labels.append(f"US10Y {tnx_pct:+.2f}% {trend}")

    if not parts:
        return None, metrics, "Macro feeds unavailable (skipped)"

    w_sum = sum(w for _, w in parts)
    score = float(np.clip(sum(s * w for s, w in parts) / w_sum, -1.0, 1.0))
    return score, metrics, "; ".join(labels)
