"""Leak-free, pure-NumPy regularized logistic regression for P(gold up in horizon bars)."""

from __future__ import annotations

import numpy as np


def _sigmoid(z: np.ndarray) -> np.ndarray:
    clipped = np.clip(z, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-clipped))


def build_feature_matrix(
    opens: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    ema_fast: np.ndarray,
    ema_mid: np.ndarray,
    ema_slow: np.ndarray,
    rsi_arr: np.ndarray,
    macd_hist: np.ndarray,
    atr_arr: np.ndarray,
    bb_pct_b: np.ndarray,
    adx_arr: np.ndarray,
) -> np.ndarray:
    """Build strictly causal feature rows X[t] using only data at or before bar t."""
    n = len(closes)
    X = np.full((n, 11), np.nan, dtype=float)
    if n < 35:
        return X

    log_ret = np.zeros(n, dtype=float)
    safe_prev = np.where(closes[:-1] > 0, closes[:-1], 1.0)
    log_ret[1:] = np.log(np.maximum(closes[1:], 1e-9) / safe_prev)

    for t in range(30, n):
        c = closes[t]
        a = atr_arr[t]
        if not np.isfinite(a) or a <= 0.0 or c <= 0.0:
            continue
        if not (
            np.isfinite(ema_fast[t])
            and np.isfinite(ema_mid[t])
            and np.isfinite(ema_slow[t])
            and np.isfinite(rsi_arr[t])
            and np.isfinite(macd_hist[t])
            and np.isfinite(bb_pct_b[t])
        ):
            continue

        ret_1 = (c - closes[t - 1]) / a
        ret_3 = (c - closes[t - 3]) / a
        ret_8 = (c - closes[t - 8]) / a
        ema_spread_fm = (ema_fast[t] - ema_mid[t]) / a
        ema_spread_ms = (ema_mid[t] - ema_slow[t]) / a
        rsi_norm = (rsi_arr[t] - 50.0) / 50.0
        macd_norm = macd_hist[t] / a
        pctb_norm = bb_pct_b[t] - 0.5

        vol_10 = float(np.std(log_ret[t - 9 : t + 1]))
        vol_30 = float(np.std(log_ret[t - 29 : t + 1]))
        vol_ratio = (vol_10 / vol_30 - 1.0) if vol_30 > 1e-9 else 0.0

        bar_range = highs[t] - lows[t]
        close_loc = ((c - lows[t]) / bar_range - 0.5) if bar_range > 1e-9 else 0.0

        hi_20 = float(np.max(highs[t - 19 : t + 1]))
        lo_20 = float(np.min(lows[t - 19 : t + 1]))
        donch_pos = ((c - lo_20) / (hi_20 - lo_20) - 0.5) if hi_20 > lo_20 else 0.0

        row = np.array(
            [
                ret_1,
                ret_3,
                ret_8,
                ema_spread_fm,
                ema_spread_ms,
                rsi_norm,
                macd_norm,
                pctb_norm,
                vol_ratio,
                close_loc,
                donch_pos,
            ],
            dtype=float,
        )
        # Clip extreme spikes so outliers don't skew logistic weights
        X[t] = np.clip(row, -6.0, 6.0)
    return X


class CausalLogisticModel:
    """L2-regularized binary logistic regression trained strictly on past resolved labels."""

    def __init__(self, l2_reg: float = 5.0, max_iter: int = 25) -> None:
        self.l2_reg = l2_reg
        self.max_iter = max_iter
        self.mean: np.ndarray | None = None
        self.std: np.ndarray | None = None
        self.weights: np.ndarray | None = None
        self.bias: float = 0.0
        self.n_samples: int = 0

    def fit(self, X: np.ndarray, y: np.ndarray) -> bool:
        """Fit via Newton-Raphson / IRLS with L2 penalty on weights (not bias)."""
        if len(X) < 60 or len(np.unique(y)) < 2:
            return False
        self.n_samples = len(X)
        self.mean = np.mean(X, axis=0)
        raw_std = np.std(X, axis=0)
        self.std = np.where(raw_std > 1e-8, raw_std, 1.0)
        Xs = (X - self.mean) / self.std

        n, d = Xs.shape
        Xb = np.hstack([np.ones((n, 1), dtype=float), Xs])
        theta = np.zeros(d + 1, dtype=float)
        # Initialize bias to log-odds of class balance
        p0 = float(np.clip(np.mean(y), 0.05, 0.95))
        theta[0] = float(np.log(p0 / (1.0 - p0)))

        reg = np.eye(d + 1, dtype=float) * self.l2_reg
        reg[0, 0] = 1e-6  # keep intercept effectively unregularized

        for _ in range(self.max_iter):
            p = _sigmoid(Xb @ theta)
            w = np.maximum(p * (1.0 - p), 1e-6)
            grad = Xb.T @ (p - y) + reg @ theta
            H = (Xb.T * w) @ Xb + reg
            try:
                step = np.linalg.solve(H, grad)
            except np.linalg.LinAlgError:
                return False
            theta -= step
            if float(np.max(np.abs(step))) < 1e-6:
                break

        self.bias = float(theta[0])
        self.weights = theta[1:].copy()
        return True

    def predict_proba_one(self, x: np.ndarray) -> float | None:
        if self.weights is None or self.mean is None or self.std is None:
            return None
        if not np.all(np.isfinite(x)):
            return None
        xs = (x - self.mean) / self.std
        z = self.bias + float(np.dot(xs, self.weights))
        return float(_sigmoid(np.array([z]))[0])


def fit_and_predict_at(
    X: np.ndarray,
    closes: np.ndarray,
    idx: int,
    horizon: int = 6,
    min_train: int = 100,
    max_train: int = 400,
    l2_reg: float = 12.0,
) -> tuple[float | None, CausalLogisticModel | None]:
    """Train strictly on bars j where j + horizon <= idx (target known at idx!)."""
    last_label_idx = idx - horizon
    if last_label_idx < min_train or not np.all(np.isfinite(X[idx])):
        return None, None
    start_idx = max(0, last_label_idx - max_train + 1)

    train_X = []
    train_y = []
    for j in range(start_idx, last_label_idx + 1):
        if not np.all(np.isfinite(X[j])):
            continue
        future_c = closes[j + horizon]
        cur_c = closes[j]
        if cur_c <= 0.0:
            continue
        train_X.append(X[j])
        train_y.append(1.0 if future_c > cur_c else 0.0)

    if len(train_X) < min_train:
        return None, None

    model = CausalLogisticModel(l2_reg=l2_reg)
    if not model.fit(np.asarray(train_X, dtype=float), np.asarray(train_y, dtype=float)):
        return None, None
    prob = model.predict_proba_one(X[idx])
    return prob, model
