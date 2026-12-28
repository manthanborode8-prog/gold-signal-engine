"""Gold (XAUUSD) regime-adaptive ensemble BUY/SELL signal engine."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np

from .data import BAR_SECONDS
from .indicators import adx, atr, bollinger, efficiency_ratio, ema, macd, rsi
from .macro import analyze_macro
from .ml_model import CausalLogisticModel, build_feature_matrix, fit_and_predict_at
from .models import (
    Action,
    ComponentSignal,
    Grade,
    MarketDataset,
    RegimeType,
    SignalResult,
    TradePlan,
)
from .regime import classify_regime
from .structure import analyze_orb_breakout, analyze_structure_and_liquidity

REGIME_WEIGHTS: dict[RegimeType, dict[str, float]] = {
    "trending_up": {
        "trend": 0.28,
        "momentum": 0.20,
        "structure_liquidity": 0.20,
        "orb_breakout": 0.10,
        "mean_reversion": 0.04,
        "macro_dxy_yield": 0.10,
        "ml_probability": 0.08,
    },
    "trending_down": {
        "trend": 0.28,
        "momentum": 0.20,
        "structure_liquidity": 0.20,
        "orb_breakout": 0.10,
        "mean_reversion": 0.04,
        "macro_dxy_yield": 0.10,
        "ml_probability": 0.08,
    },
    "ranging": {
        "trend": 0.08,
        "momentum": 0.12,
        "structure_liquidity": 0.24,
        "orb_breakout": 0.04,
        "mean_reversion": 0.28,
        "macro_dxy_yield": 0.10,
        "ml_probability": 0.14,
    },
    "volatile": {
        "trend": 0.16,
        "momentum": 0.12,
        "structure_liquidity": 0.26,
        "orb_breakout": 0.06,
        "mean_reversion": 0.10,
        "macro_dxy_yield": 0.20,
        "ml_probability": 0.10,
    },
    "quiet": {
        "trend": 0.16,
        "momentum": 0.10,
        "structure_liquidity": 0.22,
        "orb_breakout": 0.26,
        "mean_reversion": 0.08,
        "macro_dxy_yield": 0.08,
        "ml_probability": 0.10,
    },
}


@dataclass
class EngineConfig:
    """Configurable thresholds, filter gates, and account parameters."""

    horizon_bars: int = 6
    action_threshold: float = 0.22
    volatile_threshold: float = 0.32
    account_balance: float = 10_000.0
    risk_pct: float = 1.0
    sl_min_pts: float = 2.5
    sl_atr_mult: float = 1.5
    tp1_r: float = 2.0
    tp2_r: float = 3.0
    min_train_bars: int = 100
    max_train_bars: int = 400
    ml_l2_reg: float = 12.0
    skip_volatile: bool = False
    skip_low_liquidity_sessions: bool = False
    require_htf_alignment: bool = False
    require_no_macro_conflict: bool = False
    min_grade: Grade | None = None
    only_trending: bool = False
    min_efficiency_ratio: float = 0.0
    min_adx: float = 0.0
    precision_trend_rule: bool = False
    weight_overrides: dict[str, float] | None = None


@dataclass
class PreparedFeatures:
    """Precomputed causal arrays for fast bar-by-bar evaluation."""

    dataset: MarketDataset
    opens: np.ndarray
    highs: np.ndarray
    lows: np.ndarray
    closes: np.ndarray
    volumes: np.ndarray
    ema_12: np.ndarray
    ema_26: np.ndarray
    ema_50: np.ndarray
    ema_200: np.ndarray
    rsi_14: np.ndarray
    macd_line: np.ndarray
    macd_sig: np.ndarray
    macd_hist: np.ndarray
    atr_14: np.ndarray
    adx_14: np.ndarray
    plus_di: np.ndarray
    minus_di: np.ndarray
    bb_mid: np.ndarray
    bb_upper: np.ndarray
    bb_lower: np.ndarray
    bb_width_pct: np.ndarray
    bb_pct_b: np.ndarray
    eff_ratio: np.ndarray
    ml_features: np.ndarray
    dxy_times: list[str]
    us10y_times: list[str]


def prepare_features(dataset: MarketDataset) -> PreparedFeatures:
    """Precompute all strictly causal indicator arrays once."""
    bars = dataset.bars
    opens = np.array([b.open for b in bars], dtype=float)
    highs = np.array([b.high for b in bars], dtype=float)
    lows = np.array([b.low for b in bars], dtype=float)
    closes = np.array([b.close for b in bars], dtype=float)
    volumes = np.array([b.volume for b in bars], dtype=float)

    ema_12 = ema(closes, 12)
    ema_26 = ema(closes, 26)
    ema_50 = ema(closes, 50)
    ema_200 = ema(closes, 200)
    rsi_14 = rsi(closes, 14)
    macd_line, macd_sig, macd_hist = macd(closes, 12, 26, 9)
    atr_14 = atr(highs, lows, closes, 14)
    adx_14, plus_di, minus_di = adx(highs, lows, closes, 14)
    bb_mid, bb_upper, bb_lower, bb_width_pct, bb_pct_b = bollinger(closes, 20, 2.0)
    eff_ratio = efficiency_ratio(closes, 20)
    ml_features = build_feature_matrix(
        opens,
        highs,
        lows,
        closes,
        ema_12,
        ema_26,
        ema_50,
        rsi_14,
        macd_hist,
        atr_14,
        bb_pct_b,
        adx_14,
    )

    return PreparedFeatures(
        dataset=dataset,
        opens=opens,
        highs=highs,
        lows=lows,
        closes=closes,
        volumes=volumes,
        ema_12=ema_12,
        ema_26=ema_26,
        ema_50=ema_50,
        ema_200=ema_200,
        rsi_14=rsi_14,
        macd_line=macd_line,
        macd_sig=macd_sig,
        macd_hist=macd_hist,
        atr_14=atr_14,
        adx_14=adx_14,
        plus_di=plus_di,
        minus_di=minus_di,
        bb_mid=bb_mid,
        bb_upper=bb_upper,
        bb_lower=bb_lower,
        bb_width_pct=bb_width_pct,
        bb_pct_b=bb_pct_b,
        eff_ratio=eff_ratio,
        ml_features=ml_features,
        dxy_times=[b.time for b in dataset.dxy_bars],
        us10y_times=[b.time for b in dataset.us10y_bars],
    )


def detect_session(iso_time: str) -> tuple[str, list[str]]:
    """Map UTC bar timestamp to FX/Gold session label and thin-liquidity warnings."""
    dt = datetime.fromisoformat(iso_time.replace("Z", "+00:00")).astimezone(timezone.utc)
    h = dt.hour
    warnings: list[str] = []
    if 13 <= h < 17:
        return "London-NY Overlap", warnings
    if 8 <= h < 13:
        return "London", warnings
    if 17 <= h < 21:
        return "New York", warnings
    if 21 <= h < 23:
        warnings.append("Rollover / late-NY thin liquidity (21:00-23:00 UTC): wider spreads likely")
        return "NY Close / Rollover", warnings
    warnings.append("Asian session: lower liquidity outside London/NY hours")
    return "Asian", warnings


def _score_trend(pf: PreparedFeatures, idx: int, safe_atr: float) -> tuple[float, str, dict[str, float]]:
    c = float(pf.closes[idx])
    e12 = float(pf.ema_12[idx]) if np.isfinite(pf.ema_12[idx]) else c
    e26 = float(pf.ema_26[idx]) if np.isfinite(pf.ema_26[idx]) else c
    e50 = float(pf.ema_50[idx]) if np.isfinite(pf.ema_50[idx]) else c
    e26_prev = float(pf.ema_26[idx - 5]) if idx >= 5 and np.isfinite(pf.ema_26[idx - 5]) else e26

    s_stack = 0.0
    if e12 > e26 > e50:
        s_stack = 0.60
    elif e12 < e26 < e50:
        s_stack = -0.60
    elif e12 > e26:
        s_stack = 0.25
    elif e12 < e26:
        s_stack = -0.25

    s_price = float(np.tanh((c - e50) / (2.5 * safe_atr))) * 0.25
    s_slope = float(np.tanh((e26 - e26_prev) / (1.2 * safe_atr))) * 0.25
    score = float(np.clip(s_stack + s_price + s_slope, -1.0, 1.0))

    label = (
        f"EMA12/26/50 {'bullish stack' if s_stack > 0.4 else ('bearish stack' if s_stack < -0.4 else 'mixed')} "
        f"(close {c:.2f} vs EMA50 {e50:.2f})"
    )
    return score, label, {"ema_12": round(e12, 2), "ema_26": round(e26, 2), "ema_50": round(e50, 2)}


def _score_momentum(pf: PreparedFeatures, idx: int, safe_atr: float) -> tuple[float, str, dict[str, float]]:
    r = float(pf.rsi_14[idx]) if np.isfinite(pf.rsi_14[idx]) else 50.0
    r_prev = float(pf.rsi_14[idx - 3]) if idx >= 3 and np.isfinite(pf.rsi_14[idx - 3]) else r
    mh = float(pf.macd_hist[idx]) if np.isfinite(pf.macd_hist[idx]) else 0.0
    pdi = float(pf.plus_di[idx]) if np.isfinite(pf.plus_di[idx]) else 20.0
    mdi = float(pf.minus_di[idx]) if np.isfinite(pf.minus_di[idx]) else 20.0

    # Mild directional momentum from RSI position and slope
    s_rsi = float(np.tanh((r - 50.0) / 18.0)) * 0.40 + float(np.tanh((r - r_prev) / 10.0)) * 0.20
    s_macd = float(np.tanh(mh / (0.45 * safe_atr))) * 0.30
    di_sum = pdi + mdi
    s_di = ((pdi - mdi) / di_sum) * 0.25 if di_sum > 1e-6 else 0.0

    score = float(np.clip(s_rsi + s_macd + s_di, -1.0, 1.0))
    label = f"RSI {r:.1f}, MACD hist {mh:+.2f}, +DI/-DI {pdi:.1f}/{mdi:.1f}"
    return score, label, {
        "rsi_14": round(r, 2),
        "macd_hist": round(mh, 3),
        "plus_di": round(pdi, 2),
        "minus_di": round(mdi, 2),
    }


def _score_mean_reversion(pf: PreparedFeatures, idx: int) -> tuple[float, str, dict[str, float]]:
    r = float(pf.rsi_14[idx]) if np.isfinite(pf.rsi_14[idx]) else 50.0
    pb = float(pf.bb_pct_b[idx]) if np.isfinite(pf.bb_pct_b[idx]) else 0.5

    # Fade stretched extremes; stay neutral in the middle 40-60% of the band
    s_bb = 0.0
    if pb < 0.15:
        s_bb = min(1.0, (0.15 - pb) / 0.25 + 0.35)
    elif pb > 0.85:
        s_bb = -min(1.0, (pb - 0.85) / 0.25 + 0.35)
    elif pb < 0.30:
        s_bb = 0.25
    elif pb > 0.70:
        s_bb = -0.25

    s_rsi = 0.0
    if r <= 30.0:
        s_rsi = min(1.0, (30.0 - r) / 15.0 + 0.45)
    elif r >= 70.0:
        s_rsi = -min(1.0, (r - 70.0) / 15.0 + 0.45)
    elif r <= 40.0:
        s_rsi = 0.20
    elif r >= 60.0:
        s_rsi = -0.20

    score = float(np.clip(0.55 * s_bb + 0.45 * s_rsi, -1.0, 1.0))
    if score > 0.25:
        state = "Oversold bounce zone"
    elif score < -0.25:
        state = "Overbought fade zone"
    else:
        state = "Mid-range"
    return score, f"{state} (BB %B={pb:.2f}, RSI={r:.1f})", {"bb_pct_b": round(pb, 3), "rsi_14": round(r, 2)}


def compute_staleness(
    bar_time: str,
    timeframe: str,
    live_tick_time: str | None = None,
    now_utc: datetime | None = None,
) -> tuple[bool, str, float]:
    """Return (is_stale, reason, bar_age_minutes_since_close)."""
    now = now_utc if now_utc is not None else datetime.now(timezone.utc)
    bar_s = BAR_SECONDS.get(timeframe.upper(), 3600)
    bar_open = datetime.fromisoformat(bar_time.replace("Z", "+00:00")).astimezone(timezone.utc)
    bar_close_ts = bar_open.timestamp() + bar_s
    age_s = max(0.0, now.timestamp() - bar_close_ts)
    age_min = age_s / 60.0

    # Weekend market closure check (gold spot closed Sat 00:00 UTC through Sun 22:00 UTC)
    is_weekend_closed = (now.weekday() == 5) or (now.weekday() == 6 and now.hour < 22)
    if is_weekend_closed:
        return True, f"STALE: Gold market closed for weekend (last closed bar {age_min / 60.0:.1f}h ago)", age_min

    # Check live MT5 tick freshness first if present
    if live_tick_time is not None:
        tick_dt = datetime.fromisoformat(live_tick_time.replace("Z", "+00:00")).astimezone(timezone.utc)
        tick_age = max(0.0, (now - tick_dt).total_seconds())
        if tick_age > 120.0:
            return True, f"STALE: MT5 tick is {tick_age:.0f}s old (>120s). Check MT5 connection/internet.", age_min

    # Closed-bar freshness: allow 2 bar intervals (+ 15 min buffer) during open market
    max_age_s = max(2 * bar_s + 900, 2700)
    if age_s > max_age_s:
        return True, f"STALE: Last closed {timeframe} bar is {age_min / 60.0:.1f}h old (> {max_age_s / 3600.0:.1f}h limit).", age_min

    return False, "", age_min


def evaluate_bar(
    pf: PreparedFeatures,
    idx: int,
    config: EngineConfig | None = None,
    cached_ml_model: CausalLogisticModel | None = None,
    fit_ml: bool = True,
    now_utc: datetime | None = None,
) -> tuple[SignalResult, CausalLogisticModel | None]:
    """Compute a complete, strictly causal signal at bar index `idx`."""
    cfg = config or EngineConfig()
    bar = pf.dataset.bars[idx]
    price = float(bar.close)
    atr_val = float(pf.atr_14[idx]) if np.isfinite(pf.atr_14[idx]) else price * 0.0025
    safe_atr = max(atr_val, price * 0.001)

    regime = classify_regime(
        idx,
        pf.closes,
        pf.ema_12,
        pf.ema_26,
        pf.ema_50,
        pf.adx_14,
        pf.bb_width_pct,
        pf.eff_ratio,
        pf.atr_14,
    )
    session, sess_warnings = detect_session(bar.time)
    warnings = list(sess_warnings)

    trend_s, trend_lbl, trend_m = _score_trend(pf, idx, safe_atr)
    mom_s, mom_lbl, mom_m = _score_momentum(pf, idx, safe_atr)
    mr_s, mr_lbl, mr_m = _score_mean_reversion(pf, idx)
    struct_s, struct_m, struct_notes = analyze_structure_and_liquidity(
        idx, pf.highs, pf.lows, pf.closes, safe_atr
    )
    orb_s, orb_m, orb_lbl = analyze_orb_breakout(pf.dataset.bars, idx, safe_atr)
    macro_s, macro_m, macro_lbl = analyze_macro(
        bar.time, pf.dataset.dxy_bars, pf.dxy_times, pf.dataset.us10y_bars, pf.us10y_times
    )
    if pf.dataset.macro_source == "yahoo_delayed" and macro_s is not None:
        macro_lbl = f"{macro_lbl} (delayed Yahoo)"
    elif pf.dataset.macro_source == "mt5" and macro_s is not None:
        macro_lbl = f"{macro_lbl} (MT5)"

    ml_prob: float | None = None
    model_out = cached_ml_model
    if fit_ml:
        ml_prob, fitted = fit_and_predict_at(
            pf.ml_features,
            pf.closes,
            idx,
            horizon=cfg.horizon_bars,
            min_train=cfg.min_train_bars,
            max_train=cfg.max_train_bars,
            l2_reg=cfg.ml_l2_reg,
        )
        if fitted is not None:
            model_out = fitted
    elif cached_ml_model is not None and np.all(np.isfinite(pf.ml_features[idx])):
        ml_prob = cached_ml_model.predict_proba_one(pf.ml_features[idx])

    base_weights = cfg.weight_overrides if cfg.weight_overrides is not None else REGIME_WEIGHTS[regime.regime]
    raw_items: list[tuple[str, float | None, float, str, dict]] = [
        ("trend", trend_s, base_weights.get("trend", 0.0), trend_lbl, trend_m),
        ("momentum", mom_s, base_weights.get("momentum", 0.0), mom_lbl, mom_m),
        (
            "structure_liquidity",
            struct_s,
            base_weights.get("structure_liquidity", 0.0),
            "; ".join(struct_notes) if struct_notes else "No active BOS/sweep signal",
            struct_m,
        ),
        ("orb_breakout", orb_s, base_weights.get("orb_breakout", 0.0), orb_lbl, orb_m),
        ("mean_reversion", mr_s, base_weights.get("mean_reversion", 0.0), mr_lbl, mr_m),
        ("macro_dxy_yield", macro_s, base_weights.get("macro_dxy_yield", 0.0), macro_lbl, macro_m),
        (
            "ml_probability",
            (2.0 * (ml_prob - 0.5)) if ml_prob is not None else None,
            base_weights.get("ml_probability", 0.0),
            (
                f"Causal logistic P(up in {cfg.horizon_bars} bars) = {ml_prob * 100:.1f}%"
                if ml_prob is not None
                else f"Insufficient history for ML (<{cfg.min_train_bars} resolved bars)"
            ),
            {"prob_up": round(ml_prob, 4) if ml_prob is not None else None},
        ),
    ]

    active_weight_sum = sum(w for _, s, w, _, _ in raw_items if s is not None)
    components: list[ComponentSignal] = []
    raw_score = 0.0
    for name, sc, w, lbl, metrics in raw_items:
        if sc is None or active_weight_sum <= 0.0:
            components.append(ComponentSignal(name, 0.0, 0.0, 0.0, lbl, metrics))
            continue
        norm_w = w / active_weight_sum
        ws = sc * norm_w
        raw_score += ws
        components.append(
            ComponentSignal(
                name=name,
                score=round(float(sc), 4),
                weight=round(float(norm_w), 4),
                weighted_score=round(float(ws), 4),
                summary=lbl,
                metrics=metrics,
            )
        )

    raw_score = float(np.clip(raw_score, -1.0, 1.0))
    threshold = cfg.volatile_threshold if regime.regime == "volatile" else cfg.action_threshold

    action: Action = "NEUTRAL"
    if raw_score >= threshold:
        action = "BUY"
    elif raw_score <= -threshold:
        action = "SELL"

    # Measure component agreement for confidence calibration
    active_scores = [c.score for c in components if c.weight > 0.0 and abs(c.score) > 0.05]
    if action == "BUY":
        aligned_ratio = sum(1 for s in active_scores if s > 0) / max(len(active_scores), 1)
    elif action == "SELL":
        aligned_ratio = sum(1 for s in active_scores if s < 0) / max(len(active_scores), 1)
    else:
        aligned_ratio = 0.35

    conf = min(0.92, max(0.05, abs(raw_score) * 0.85 + aligned_ratio * 0.30))

    # Gold-specific risk warnings and decorrelation dampener
    if regime.regime == "volatile" or regime.atr_pct >= 0.75:
        warnings.append(
            f"Elevated gold volatility (ATR={atr_val:.2f}, {regime.atr_pct:.2f}% of price): widen SL or reduce size"
        )
        conf *= 0.82

    if macro_s is not None and action == "BUY" and macro_s < -0.35:
        warnings.append("Macro conflict: DXY/US10Y rising sharply against BUY gold signal")
        conf *= 0.78
    elif macro_s is not None and action == "SELL" and macro_s > 0.35:
        warnings.append("Macro conflict: DXY/US10Y falling sharply against SELL gold signal")
        conf *= 0.78

    if pf.dataset.source in ("yfinance", "yahoo_http"):
        warnings.append("Yahoo GC=F futures proxy: ~15 min delayed and excludes broker spread (NOT MT5 spot)")
    if pf.dataset.macro_source == "yahoo_delayed":
        warnings.append("Macro DXY/US10Y loaded from Yahoo Finance (delayed) because broker MT5 lacked those symbols")
    is_latest_bar = idx == len(pf.dataset.bars) - 1
    if is_latest_bar:
        tick_time = pf.dataset.live_tick.time if pf.dataset.live_tick is not None else None
        is_stale, stale_reason, bar_age_min = compute_staleness(
            bar.time, pf.dataset.timeframe, live_tick_time=tick_time, now_utc=now_utc
        )
        if is_stale:
            warnings.insert(0, stale_reason)
    else:
        is_stale, stale_reason, bar_age_min = False, "", 0.0
    warnings.append("Check USD economic calendar before trading (avoid 30m before / 60m after CPI, NFP, FOMC)")

    # Optional strict quality / risk filter gates
    filter_reasons: list[str] = []
    if cfg.precision_trend_rule:
        # Validated pure-MT5 trend precision rule (2017-2026 D1, 2023-2026 H4, 2025-2026 H1):
        # Strictly requires aligned EMA12/26/50/200 stack, DI direction, non-chasing RSI band,
        # Kaufman Efficiency Ratio >= min_efficiency_ratio, and ADX >= min_adx.
        e12 = float(pf.ema_12[idx]) if np.isfinite(pf.ema_12[idx]) else float("nan")
        e26 = float(pf.ema_26[idx]) if np.isfinite(pf.ema_26[idx]) else float("nan")
        e50 = float(pf.ema_50[idx]) if np.isfinite(pf.ema_50[idx]) else float("nan")
        e200 = float(pf.ema_200[idx]) if np.isfinite(pf.ema_200[idx]) else float("nan")
        pdi_v = float(pf.plus_di[idx]) if np.isfinite(pf.plus_di[idx]) else float("nan")
        mdi_v = float(pf.minus_di[idx]) if np.isfinite(pf.minus_di[idx]) else float("nan")
        rsi_v = float(pf.rsi_14[idx]) if np.isfinite(pf.rsi_14[idx]) else float("nan")
        adx_v = float(pf.adx_14[idx]) if np.isfinite(pf.adx_14[idx]) else float("nan")
        er_v = float(pf.eff_ratio[idx]) if np.isfinite(pf.eff_ratio[idx]) else float("nan")
        vals_ok = all(math.isfinite(v) for v in (e12, e26, e50, e200, pdi_v, mdi_v, rsi_v, adx_v, er_v))
        if not vals_ok:
            action = "NEUTRAL"
            filter_reasons.append("Insufficient EMA200/ADX/ER warmup history")
        elif er_v < cfg.min_efficiency_ratio or adx_v < cfg.min_adx:
            action = "NEUTRAL"
            filter_reasons.append(
                f"Chop filter blocked trade: ER={er_v:.2f} (need ≥{cfg.min_efficiency_ratio:.2f}), "
                f"ADX={adx_v:.1f} (need ≥{cfg.min_adx:.0f})"
            )
        elif e12 > e26 > e50 > e200 and pdi_v > mdi_v and 45.0 <= rsi_v <= 75.0:
            action = "BUY"
            raw_score = float(np.clip(0.55 + 0.35 * min(1.0, er_v / 0.5), 0.55, 0.92))
        elif e12 < e26 < e50 < e200 and mdi_v > pdi_v and 25.0 <= rsi_v <= 55.0:
            action = "SELL"
            raw_score = float(-np.clip(0.55 + 0.35 * min(1.0, er_v / 0.5), 0.55, 0.92))
        else:
            action = "NEUTRAL"
            filter_reasons.append(
                f"Trend/DI/RSI alignment not met (RSI={rsi_v:.1f}, +DI/-DI={pdi_v:.1f}/{mdi_v:.1f}, close={price:.2f} vs EMA200={e200:.2f})"
            )

    if action != "NEUTRAL" and not cfg.precision_trend_rule:
        if cfg.only_trending and regime.regime not in ("trending_up", "trending_down"):
            filter_reasons.append(f"Filtered: only_trending enabled (regime={regime.regime})")
            action = "NEUTRAL"
        elif cfg.skip_volatile and regime.regime == "volatile":
            filter_reasons.append("Filtered: volatile regime skipped")
            action = "NEUTRAL"
        elif (
            cfg.skip_low_liquidity_sessions
            and pf.dataset.timeframe != "D1"
            and session in ("Asian", "NY Close / Rollover")
        ):
            filter_reasons.append(f"Filtered: low-liquidity session ({session})")
            action = "NEUTRAL"
        elif cfg.require_htf_alignment and np.isfinite(pf.ema_200[idx]) and np.isfinite(pf.ema_50[idx]):
            e200 = float(pf.ema_200[idx])
            e50 = float(pf.ema_50[idx])
            if action == "BUY" and (price < e200 or e50 < e200):
                filter_reasons.append(f"Filtered: BUY conflicts with HTF EMA200 bias ({price:.2f} / EMA200 {e200:.2f})")
                action = "NEUTRAL"
            elif action == "SELL" and (price > e200 or e50 > e200):
                filter_reasons.append(f"Filtered: SELL conflicts with HTF EMA200 bias ({price:.2f} / EMA200 {e200:.2f})")
                action = "NEUTRAL"
        elif cfg.require_no_macro_conflict and macro_s is not None:
            if (action == "BUY" and macro_s < -0.35) or (action == "SELL" and macro_s > 0.35):
                filter_reasons.append(f"Filtered: strong DXY/US10Y macro conflict ({macro_s:+.2f})")
                action = "NEUTRAL"

    if action == "NEUTRAL":
        grade: Grade = "NO_TRADE"
        conf = round(max(0.05, min(0.49, 0.50 - abs(raw_score))), 4)
    elif cfg.precision_trend_rule:
        adx_v = float(pf.adx_14[idx]) if np.isfinite(pf.adx_14[idx]) else 0.0
        er_v = float(pf.eff_ratio[idx]) if np.isfinite(pf.eff_ratio[idx]) else 0.0
        grade = "A" if (er_v >= 0.30 and adx_v >= 25.0) else "B"
        conf = round(float(np.clip(0.55 + min(0.25, er_v * 0.5) + min(0.10, (adx_v - cfg.min_adx) * 0.01), 0.55, 0.90)), 4)
    else:
        conf = round(float(np.clip(conf, 0.15, 0.92)), 4)
        if abs(raw_score) >= 0.45 and aligned_ratio >= 0.65 and regime.regime != "volatile":
            grade = "A"
        elif abs(raw_score) >= 0.30 and aligned_ratio >= 0.50:
            grade = "B"
        else:
            grade = "C"

        grade_rank = {"A": 3, "B": 2, "C": 1, "NO_TRADE": 0}
        if cfg.min_grade is not None and grade_rank[grade] < grade_rank[cfg.min_grade]:
            filter_reasons.append(f"Filtered: grade {grade} below minimum {cfg.min_grade}")
            action = "NEUTRAL"
            grade = "NO_TRADE"
            conf = round(max(0.05, min(0.49, 0.50 - abs(raw_score))), 4)

    # Build top reasons sorted by weighted contribution aligned with action
    if action == "BUY":
        ranked = sorted(components, key=lambda c: c.weighted_score, reverse=True)
        reasons = [c.summary for c in ranked if c.weighted_score > 0.01][:4]
    elif action == "SELL":
        ranked = sorted(components, key=lambda c: c.weighted_score)
        reasons = [c.summary for c in ranked if c.weighted_score < -0.01][:4]
    elif filter_reasons:
        reasons = filter_reasons + [f"Raw score was {raw_score:+.2f} before filter gate"]
    else:
        reasons = [
            f"Composite score {raw_score:+.2f} inside neutral band (±{threshold:.2f})",
            f"Regime '{regime.regime}' — waiting for clearer directional confluence",
        ]

    # Illustrative trade plan using gold calibration (1 lot XAUUSD = 100 oz -> $100 per $1 move)
    if action in ("BUY", "SELL"):
        sl_dist = max(cfg.sl_min_pts, atr_val, cfg.sl_atr_mult * atr_val * (1.0 if cfg.precision_trend_rule else regime.stop_width_mult))
        # Anchor slightly beyond confirmed swing only if close enough to keep reasonable R:R
        if action == "BUY":
            sl_price = price - sl_dist
            tp1_price = price + sl_dist * cfg.tp1_r
            tp2_price = price + sl_dist * cfg.tp2_r
            inv = f"Close below {sl_price:.2f} invalidates bullish setup"
        else:
            sl_price = price + sl_dist
            tp1_price = price - sl_dist * cfg.tp1_r
            tp2_price = price - sl_dist * cfg.tp2_r
            inv = f"Close above {sl_price:.2f} invalidates bearish setup"

        risk_usd = cfg.account_balance * (cfg.risk_pct / 100.0) * (1.0 if cfg.precision_trend_rule else regime.position_size_mult)
        raw_lots = risk_usd / (sl_dist * 100.0)
        lots = math.floor(raw_lots * 100.0) / 100.0
        trade_plan = TradePlan(
            direction=action,
            entry=round(price, 2),
            stop_loss=round(sl_price, 2),
            take_profit_1=round(tp1_price, 2),
            take_profit_2=round(tp2_price, 2),
            sl_distance=round(sl_dist, 2),
            risk_reward_tp1=round(cfg.tp1_r, 2),
            risk_reward_tp2=round(cfg.tp2_r, 2),
            suggested_lots=max(0.0, lots),
            account_balance=cfg.account_balance,
            risk_pct=round(cfg.risk_pct * (1.0 if cfg.precision_trend_rule else regime.position_size_mult), 2),
            invalidation=inv,
        )
    else:
        trade_plan = TradePlan(
            direction="NEUTRAL",
            entry=None,
            stop_loss=None,
            take_profit_1=None,
            take_profit_2=None,
            sl_distance=None,
            risk_reward_tp1=None,
            risk_reward_tp2=None,
            suggested_lots=None,
            account_balance=cfg.account_balance,
            risk_pct=0.0,
            invalidation="No active setup — stay flat until score crosses action threshold",
        )

    key_levels = {
        "ema_12": float(pf.ema_12[idx]) if np.isfinite(pf.ema_12[idx]) else None,
        "ema_26": float(pf.ema_26[idx]) if np.isfinite(pf.ema_26[idx]) else None,
        "ema_50": float(pf.ema_50[idx]) if np.isfinite(pf.ema_50[idx]) else None,
        "ema_200": float(pf.ema_200[idx]) if np.isfinite(pf.ema_200[idx]) else None,
        "bb_upper": float(pf.bb_upper[idx]) if np.isfinite(pf.bb_upper[idx]) else None,
        "bb_lower": float(pf.bb_lower[idx]) if np.isfinite(pf.bb_lower[idx]) else None,
        "swing_high": struct_m.get("last_swing_high"),
        "swing_low": struct_m.get("last_swing_low"),
        "orb_high": orb_m.get("orb_high"),
        "orb_low": orb_m.get("orb_low"),
    }

    result = SignalResult(
        generated_at=(now_utc or datetime.now(timezone.utc)).isoformat(),
        bar_time=bar.time,
        symbol=pf.dataset.symbol,
        broker_symbol=pf.dataset.broker_symbol,
        broker_name=pf.dataset.broker_name,
        timeframe=pf.dataset.timeframe,
        source=pf.dataset.source,
        macro_source=pf.dataset.macro_source,
        server_utc_offset_hours=pf.dataset.server_utc_offset_hours,
        is_stale=is_stale,
        stale_reason=stale_reason,
        bar_age_minutes=bar_age_min,
        live_tick=pf.dataset.live_tick if is_latest_bar else None,
        price=price,
        action=action,
        raw_score=raw_score,
        confidence=conf,
        ml_prob_up=ml_prob,
        grade=grade,
        regime=regime,
        session=session,
        atr=atr_val,
        components=components,
        reasons=reasons,
        warnings=warnings,
        trade_plan=trade_plan,
        key_levels=key_levels,
    )
    return result, model_out


def generate_latest_signal(
    dataset: MarketDataset,
    config: EngineConfig | None = None,
    now_utc: datetime | None = None,
) -> SignalResult:
    """Evaluate the latest CLOSED bar of a dataset."""
    if len(dataset.bars) < 55:
        raise ValueError(f"Need at least 55 closed bars to analyze gold; received {len(dataset.bars)}.")
    pf = prepare_features(dataset)
    res, _ = evaluate_bar(pf, len(dataset.bars) - 1, config=config, fit_ml=True, now_utc=now_utc)
    return res
