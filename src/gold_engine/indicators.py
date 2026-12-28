"""Strictly causal technical indicators implemented with NumPy only."""

from __future__ import annotations

import numpy as np


def sma(values: np.ndarray, period: int) -> np.ndarray:
    """Causal simple moving average."""
    n = len(values)
    out = np.full(n, np.nan, dtype=float)
    if period <= 0 or n < period:
        return out
    csum = np.cumsum(values, dtype=float)
    out[period - 1] = csum[period - 1] / period
    if n > period:
        out[period:] = (csum[period:] - csum[:-period]) / period
    return out


def ema(values: np.ndarray, period: int) -> np.ndarray:
    """Causal exponential moving average seeded with SMA."""
    n = len(values)
    out = np.full(n, np.nan, dtype=float)
    if period <= 0 or n < period:
        return out
    alpha = 2.0 / (period + 1.0)
    out[period - 1] = float(np.mean(values[:period]))
    for i in range(period, n):
        out[i] = alpha * values[i] + (1.0 - alpha) * out[i - 1]
    return out


def wilder_smooth(values: np.ndarray, period: int) -> np.ndarray:
    """Causal Wilder smoothing."""
    n = len(values)
    out = np.full(n, np.nan, dtype=float)
    if period <= 0 or n < period:
        return out
    out[period - 1] = float(np.mean(values[:period]))
    for i in range(period, n):
        out[i] = (out[i - 1] * (period - 1) + values[i]) / period
    return out


def rsi(closes: np.ndarray, period: int = 14) -> np.ndarray:
    """Wilder RSI in [0, 100]."""
    n = len(closes)
    out = np.full(n, np.nan, dtype=float)
    if n <= period:
        return out
    deltas = np.diff(closes)
    gains = np.where(deltas > 0.0, deltas, 0.0)
    losses = np.where(deltas < 0.0, -deltas, 0.0)
    avg_gain = wilder_smooth(gains, period)
    avg_loss = wilder_smooth(losses, period)
    for i in range(period - 1, len(deltas)):
        g = avg_gain[i]
        l = avg_loss[i]
        if l == 0.0 and g == 0.0:
            out[i + 1] = 50.0
        elif l == 0.0:
            out[i + 1] = 100.0
        else:
            rs = g / l
            out[i + 1] = 100.0 - (100.0 / (1.0 + rs))
    return out


def macd(
    closes: np.ndarray, fast: int = 12, slow: int = 26, signal_period: int = 9
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (macd_line, signal_line, histogram)."""
    n = len(closes)
    ema_fast = ema(closes, fast)
    ema_slow = ema(closes, slow)
    line = ema_fast - ema_slow
    sig = np.full(n, np.nan, dtype=float)
    valid_idx = np.where(np.isfinite(line))[0]
    if len(valid_idx) >= signal_period:
        start = int(valid_idx[0])
        sub = ema(line[start:], signal_period)
        sig[start:] = sub
    hist = line - sig
    return line, sig, hist


def true_range(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray) -> np.ndarray:
    """True range series."""
    n = len(closes)
    tr = np.zeros(n, dtype=float)
    if n == 0:
        return tr
    tr[0] = highs[0] - lows[0]
    if n > 1:
        prev_c = closes[:-1]
        tr[1:] = np.maximum(
            highs[1:] - lows[1:],
            np.maximum(np.abs(highs[1:] - prev_c), np.abs(lows[1:] - prev_c)),
        )
    return tr


def atr(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int = 14) -> np.ndarray:
    """Wilder Average True Range."""
    if len(closes) < period:
        return np.full(len(closes), np.nan, dtype=float)
    return wilder_smooth(true_range(highs, lows, closes), period)


def adx(
    highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int = 14
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (adx, plus_di, minus_di) using Wilder smoothing."""
    n = len(closes)
    nan_arr = np.full(n, np.nan, dtype=float)
    if n < period * 2:
        return nan_arr.copy(), nan_arr.copy(), nan_arr.copy()

    up_move = np.zeros(n, dtype=float)
    dn_move = np.zeros(n, dtype=float)
    up_move[1:] = highs[1:] - highs[:-1]
    dn_move[1:] = lows[:-1] - lows[1:]

    plus_dm = np.where((up_move > dn_move) & (up_move > 0.0), up_move, 0.0)
    minus_dm = np.where((dn_move > up_move) & (dn_move > 0.0), dn_move, 0.0)

    tr_s = wilder_smooth(true_range(highs, lows, closes), period)
    p_dm_s = wilder_smooth(plus_dm, period)
    m_dm_s = wilder_smooth(minus_dm, period)

    plus_di = np.where(tr_s > 0.0, 100.0 * p_dm_s / np.where(tr_s > 0.0, tr_s, 1.0), np.nan)
    minus_di = np.where(tr_s > 0.0, 100.0 * m_dm_s / np.where(tr_s > 0.0, tr_s, 1.0), np.nan)

    denom = plus_di + minus_di
    dx = np.where(
        np.isfinite(denom) & (denom > 0.0),
        100.0 * np.abs(plus_di - minus_di) / np.where(denom > 0.0, denom, 1.0),
        np.nan,
    )

    adx_out = np.full(n, np.nan, dtype=float)
    valid = np.where(np.isfinite(dx))[0]
    if len(valid) >= period:
        start = int(valid[0])
        adx_out[start:] = wilder_smooth(dx[start:], period)
    return adx_out, plus_di, minus_di


def bollinger(
    closes: np.ndarray, period: int = 20, num_std: float = 2.0
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return (mid, upper, lower, width_pct, pct_b)."""
    n = len(closes)
    mid = sma(closes, period)
    upper = np.full(n, np.nan, dtype=float)
    lower = np.full(n, np.nan, dtype=float)
    width_pct = np.full(n, np.nan, dtype=float)
    pct_b = np.full(n, np.nan, dtype=float)
    if n < period:
        return mid, upper, lower, width_pct, pct_b
    for i in range(period - 1, n):
        window = closes[i - period + 1 : i + 1]
        sd = float(np.std(window, ddof=0))
        m = mid[i]
        u = m + num_std * sd
        l = m - num_std * sd
        upper[i] = u
        lower[i] = l
        if m > 0.0:
            width_pct[i] = (u - l) / m * 100.0
        span = u - l
        pct_b[i] = (closes[i] - l) / span if span > 1e-12 else 0.5
    return mid, upper, lower, width_pct, pct_b


def efficiency_ratio(closes: np.ndarray, period: int = 20) -> np.ndarray:
    """Kaufman Efficiency Ratio in [0, 1]."""
    n = len(closes)
    out = np.full(n, np.nan, dtype=float)
    if n <= period:
        return out
    abs_diff = np.abs(np.diff(closes))
    for i in range(period, n):
        net = abs(closes[i] - closes[i - period])
        path = float(np.sum(abs_diff[i - period : i]))
        out[i] = net / path if path > 1e-12 else 0.0
    return out


def rolling_percentile(values: np.ndarray, idx: int, lookback: int = 120) -> float:
    """Causal percentile rank (0..1) of values[idx] within the trailing window."""
    if not np.isfinite(values[idx]):
        return 0.5
    start = max(0, idx - lookback + 1)
    window = values[start : idx + 1]
    window = window[np.isfinite(window)]
    if len(window) < 5:
        return 0.5
    return float(np.mean(window <= values[idx]))
