"""Strict walk-forward out-of-sample backtester for the gold signal engine."""

from __future__ import annotations

import math

import numpy as np

from .engine import EngineConfig, evaluate_bar, prepare_features
from .ml_model import CausalLogisticModel
from .models import BacktestSummary, BacktestTrade, MarketDataset


def run_walk_forward_backtest(
    dataset: MarketDataset,
    config: EngineConfig | None = None,
    warmup_bars: int = 120,
    spread_slippage_usd: float = 0.40,
    retrain_every: int = 12,
    max_hold_bars: int = 18,
) -> tuple[BacktestSummary, list[dict[str, str | float]]]:
    """Run non-overlapping out-of-sample trade simulation + signal accuracy diagnostics.

    Returns (summary, chart_markers) where chart_markers marks bar-level BUY/SELL triggers.
    """
    cfg = config or EngineConfig()
    bars = dataset.bars
    n = len(bars)
    if n < warmup_bars + cfg.horizon_bars + 10:
        warmup_bars = max(55, min(warmup_bars, n - cfg.horizon_bars - 5))
    if n < warmup_bars + 5:
        raise ValueError(f"Not enough bars ({n}) for walk-forward backtest.")

    pf = prepare_features(dataset)
    ml_model: CausalLogisticModel | None = None

    equity = 100.0
    peak_equity = 100.0
    max_dd = 0.0
    equity_curve: list[dict[str, float | str]] = []
    trades: list[BacktestTrade] = []
    markers: list[dict[str, str | float]] = []

    buy_count = 0
    sell_count = 0
    neutral_count = 0

    dir_correct = 0
    dir_total = 0
    brier_sum = 0.0
    brier_count = 0

    in_trade_until = -1
    by_regime_raw: dict[str, list[BacktestTrade]] = {}

    last_eval_idx = n - 2  # need next bar open for realistic fill
    for i in range(warmup_bars, last_eval_idx + 1):
        should_fit = (i == warmup_bars) or ((i - warmup_bars) % max(1, retrain_every) == 0)
        sig, ml_model = evaluate_bar(
            pf, i, config=cfg, cached_ml_model=ml_model, fit_ml=should_fit
        )

        # Track signal counts & forward horizon accuracy (even if a trade is already open)
        if sig.action == "BUY":
            buy_count += 1
        elif sig.action == "SELL":
            sell_count += 1
        else:
            neutral_count += 1

        if i + cfg.horizon_bars < n:
            future_ret = bars[i + cfg.horizon_bars].close - bars[i].close
            if sig.action == "BUY":
                dir_total += 1
                if future_ret > 0:
                    dir_correct += 1
            elif sig.action == "SELL":
                dir_total += 1
                if future_ret < 0:
                    dir_correct += 1
            if sig.ml_prob_up is not None:
                y_true = 1.0 if future_ret > 0 else 0.0
                brier_sum += (sig.ml_prob_up - y_true) ** 2
                brier_count += 1

        # Simulate non-overlapping position filled at NEXT bar open
        if i > in_trade_until and sig.action in ("BUY", "SELL") and sig.trade_plan.sl_distance:
            entry_idx = i + 1
            entry_bar = bars[entry_idx]
            sl_dist = sig.trade_plan.sl_distance
            tp_dist = sl_dist * cfg.tp1_r
            half_cost = spread_slippage_usd / 2.0

            if sig.action == "BUY":
                entry_price = entry_bar.open + half_cost
                sl_price = entry_price - sl_dist
                tp_price = entry_price + tp_dist
            else:
                entry_price = entry_bar.open - half_cost
                sl_price = entry_price + sl_dist
                tp_price = entry_price - tp_dist

            exit_idx = min(n - 1, entry_idx + max_hold_bars - 1)
            exit_price = bars[exit_idx].close - (half_cost if sig.action == "BUY" else -half_cost)
            outcome: str = "TIME"

            for j in range(entry_idx, exit_idx + 1):
                b = bars[j]
                if sig.action == "BUY":
                    # Conservative assumption: if both SL and TP occur in same bar, SL hits first
                    if b.low <= sl_price:
                        exit_idx = j
                        exit_price = sl_price - half_cost
                        outcome = "SL"
                        break
                    if b.high >= tp_price:
                        exit_idx = j
                        exit_price = tp_price - half_cost
                        outcome = "TP"
                        break
                else:
                    if b.high >= sl_price:
                        exit_idx = j
                        exit_price = sl_price + half_cost
                        outcome = "SL"
                        break
                    if b.low <= tp_price:
                        exit_idx = j
                        exit_price = tp_price + half_cost
                        outcome = "TP"
                        break

            raw_move = (exit_price - entry_price) if sig.action == "BUY" else (entry_price - exit_price)
            r_mult = raw_move / sl_dist if sl_dist > 0 else 0.0
            risk_frac = (cfg.risk_pct * sig.regime.position_size_mult) / 100.0
            pnl_pct = r_mult * risk_frac * 100.0

            equity *= 1.0 + pnl_pct / 100.0
            peak_equity = max(peak_equity, equity)
            dd = (peak_equity - equity) / peak_equity * 100.0 if peak_equity > 0 else 0.0
            max_dd = max(max_dd, dd)

            trade = BacktestTrade(
                signal_time=sig.bar_time,
                entry_time=entry_bar.time,
                exit_time=bars[exit_idx].time,
                direction=sig.action,
                regime=sig.regime.regime,
                entry_price=round(entry_price, 2),
                stop_loss=round(sl_price, 2),
                take_profit=round(tp_price, 2),
                exit_price=round(exit_price, 2),
                outcome=outcome,  # type: ignore[arg-type]
                r_multiple=round(r_mult, 3),
                pnl_pct=round(pnl_pct, 3),
                cost_usd=spread_slippage_usd,
            )
            trades.append(trade)
            by_regime_raw.setdefault(sig.regime.regime, []).append(trade)
            markers.append(
                {
                    "time": sig.bar_time,
                    "price": round(bars[i].close, 2),
                    "action": sig.action,
                    "outcome": outcome,
                    "r_multiple": round(r_mult, 2),
                }
            )
            in_trade_until = exit_idx

        # Sample equity curve cleanly (keep compact for JSON/HTML)
        if i == warmup_bars or i == last_eval_idx or (i - warmup_bars) % max(1, (last_eval_idx - warmup_bars) // 120) == 0:
            bh_base = bars[warmup_bars].close
            bh_eq = (bars[i].close / bh_base * 100.0) if bh_base > 0 else 100.0
            equity_curve.append(
                {
                    "time": bars[i].time,
                    "equity": round(equity, 3),
                    "buy_hold": round(bh_eq, 3),
                }
            )

    total_trades = len(trades)
    wins = sum(1 for t in trades if t.r_multiple > 0)
    losses = sum(1 for t in trades if t.r_multiple < 0)
    timeouts = sum(1 for t in trades if t.outcome == "TIME")
    win_rate = (wins / total_trades * 100.0) if total_trades else 0.0
    avg_r = float(np.mean([t.r_multiple for t in trades])) if total_trades else 0.0

    gross_win = sum(t.r_multiple for t in trades if t.r_multiple > 0)
    gross_loss = abs(sum(t.r_multiple for t in trades if t.r_multiple < 0))
    profit_factor = (gross_win / gross_loss) if gross_loss > 1e-9 else (None if gross_win == 0 else 9.99)

    bh_start = bars[warmup_bars].close
    bh_end = bars[last_eval_idx + 1].close
    bh_ret_pct = ((bh_end - bh_start) / bh_start * 100.0) if bh_start > 0 else 0.0
    total_ret_pct = equity - 100.0

    if total_trades >= 2:
        rets = np.array([t.pnl_pct / 100.0 for t in trades], dtype=float)
        sd = float(np.std(rets, ddof=1))
        # Rough annualization scaled to actual trades observed
        trades_per_year = max(12.0, min(250.0, total_trades * (252.0 / max(10.0, (last_eval_idx - warmup_bars) / 24.0))))
        sharpe = (float(np.mean(rets)) / sd * math.sqrt(trades_per_year)) if sd > 1e-9 else 0.0
    else:
        sharpe = 0.0

    by_regime: dict[str, dict[str, float | int]] = {}
    for reg, r_trades in sorted(by_regime_raw.items()):
        rw = sum(1 for t in r_trades if t.r_multiple > 0)
        by_regime[reg] = {
            "trades": len(r_trades),
            "win_rate_pct": round(rw / len(r_trades) * 100.0, 1),
            "avg_r": round(float(np.mean([t.r_multiple for t in r_trades])), 3),
        }

    summary = BacktestSummary(
        bars_evaluated=last_eval_idx - warmup_bars + 1,
        start_time=bars[warmup_bars].time,
        end_time=bars[last_eval_idx + 1].time,
        spread_slippage_usd=spread_slippage_usd,
        horizon_bars=cfg.horizon_bars,
        total_signals_buy=buy_count,
        total_signals_sell=sell_count,
        total_signals_neutral=neutral_count,
        total_trades=total_trades,
        wins=wins,
        losses=losses,
        timeouts=timeouts,
        win_rate_pct=win_rate,
        avg_r_multiple=avg_r,
        profit_factor=profit_factor,
        total_return_pct=total_ret_pct,
        buy_and_hold_return_pct=bh_ret_pct,
        max_drawdown_pct=max_dd,
        sharpe_approx=sharpe,
        directional_hit_rate_pct=(dir_correct / dir_total * 100.0) if dir_total else None,
        ml_brier_score=(brier_sum / brier_count) if brier_count else None,
        by_regime=by_regime,
        equity_curve=equity_curve,
        recent_trades=trades[-15:],
    )
    return summary, markers
