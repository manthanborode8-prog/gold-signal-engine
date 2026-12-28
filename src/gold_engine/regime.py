"""Gold-calibrated market regime classifier."""

from __future__ import annotations

import math

import numpy as np

from .indicators import rolling_percentile
from .models import RegimeResult, RegimeType


def classify_regime(
    idx: int,
    closes: np.ndarray,
    ema_fast: np.ndarray,
    ema_mid: np.ndarray,
    ema_slow: np.ndarray,
    adx_arr: np.ndarray,
    bb_width_pct: np.ndarray,
    eff_ratio: np.ndarray,
    atr_arr: np.ndarray,
) -> RegimeResult:
    """Classify bar `idx` into trending_up, trending_down, ranging, volatile, or quiet."""
    close = float(closes[idx])
    adx_val = float(adx_arr[idx]) if np.isfinite(adx_arr[idx]) else 18.0
    bbw_val = float(bb_width_pct[idx]) if np.isfinite(bb_width_pct[idx]) else 1.5
    er_val = float(eff_ratio[idx]) if np.isfinite(eff_ratio[idx]) else 0.25
    atr_val = float(atr_arr[idx]) if np.isfinite(atr_arr[idx]) else close * 0.0025
    atr_pct = (atr_val / close * 100.0) if close > 0.0 else 0.0

    ef = float(ema_fast[idx]) if np.isfinite(ema_fast[idx]) else close
    em = float(ema_mid[idx]) if np.isfinite(ema_mid[idx]) else close
    es = float(ema_slow[idx]) if np.isfinite(ema_slow[idx]) else close

    ma_up = ef > em > es
    ma_dn = ef < em < es

    # Relative volatility percentiles stay valid regardless of gold's nominal price level
    bbw_pctile = rolling_percentile(bb_width_pct, idx, lookback=120)
    atr_pctile = rolling_percentile(np.where(closes > 0, atr_arr / closes * 100.0, np.nan), idx, lookback=120)

    if adx_val >= 23.0 and ma_up and er_val >= 0.25:
        regime: RegimeType = "trending_up"
    elif adx_val >= 23.0 and ma_dn and er_val >= 0.25:
        regime = "trending_down"
    elif (bbw_pctile >= 0.85 or atr_pctile >= 0.88) and adx_val < 25.0:
        regime = "volatile"
    elif (bbw_pctile <= 0.18 and atr_pctile <= 0.25) and adx_val < 20.0:
        regime = "quiet"
    else:
        regime = "ranging"

    # Also protect against extreme shock bars even when ADX is elevated
    if atr_pctile >= 0.96 and adx_val < 30.0 and regime not in ("trending_up", "trending_down"):
        regime = "volatile"

    conf = 0.35
    if adx_val >= 30.0:
        conf += 0.25
    elif adx_val < 16.0:
        conf += 0.15
    if bbw_pctile >= 0.85 or bbw_pctile <= 0.18:
        conf += 0.15
    if er_val >= 0.38 or er_val <= 0.12:
        conf += 0.15
    if ma_up or ma_dn:
        conf += 0.05
    conf = round(min(0.95, max(0.3, conf)), 2)

    risk_map: dict[RegimeType, tuple[float, float, str]] = {
        "trending_up": (1.0, 1.0, "Trend-following: buy pullbacks to EMA20/demand and confirmed breakouts"),
        "trending_down": (1.0, 1.0, "Trend-following: sell rallies to EMA20/supply and confirmed breakdowns"),
        "ranging": (0.8, 0.9, "Mean-reversion: fade range extremes and sweeps; avoid breakout chasing"),
        "volatile": (0.5, 1.5, "Defensive: reduce size, widen stops, wait for structure clarity"),
        "quiet": (0.6, 0.8, "Squeeze watch: wait for confirmed range/ORB breakout expansion"),
    }
    size_mult, stop_mult, style = risk_map[regime]

    return RegimeResult(
        regime=regime,
        confidence=conf,
        adx=round(adx_val if math.isfinite(adx_val) else 0.0, 2),
        bb_width_pct=round(bbw_val if math.isfinite(bbw_val) else 0.0, 4),
        efficiency_ratio=round(er_val if math.isfinite(er_val) else 0.0, 4),
        atr_pct=round(atr_pct if math.isfinite(atr_pct) else 0.0, 4),
        ma_aligned_up=ma_up,
        ma_aligned_down=ma_dn,
        position_size_mult=size_mult,
        stop_width_mult=stop_mult,
        recommended_style=style,
    )
