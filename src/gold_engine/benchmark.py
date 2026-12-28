"""Multi-timeframe and strict-filter out-of-sample benchmark runner."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .backtest import run_walk_forward_backtest
from .data import load_market_data
from .engine import EngineConfig
from .models import MarketDataset


@dataclass(frozen=True)
class PresetSpec:
    """Named a priori strategy filter preset (not grid-searched)."""

    name: str
    description: str
    config: EngineConfig


def build_presets(horizon_bars: int = 6, account_balance: float = 10_000.0, risk_pct: float = 1.0) -> list[PresetSpec]:
    """Return fixed, domain-motivated presets for honest ablation testing."""
    base = dict(horizon_bars=horizon_bars, account_balance=account_balance, risk_pct=risk_pct)
    return [
        PresetSpec(
            name="baseline",
            description="Original untuned ensemble across all regimes & sessions",
            config=EngineConfig(**base),
        ),
        PresetSpec(
            name="no_volatile",
            description="Skip trades when regime is 'volatile'",
            config=EngineConfig(**base, skip_volatile=True),
        ),
        PresetSpec(
            name="active_sessions",
            description="Skip Asian & rollover hours (intraday only)",
            config=EngineConfig(**base, skip_low_liquidity_sessions=True),
        ),
        PresetSpec(
            name="htf_aligned",
            description="Require EMA50 & price aligned with EMA200 HTF bias",
            config=EngineConfig(**base, require_htf_alignment=True),
        ),
        PresetSpec(
            name="strict_ab",
            description="No volatile + active sessions + HTF EMA200 + no macro conflict + grade A/B only",
            config=EngineConfig(
                **base,
                skip_volatile=True,
                skip_low_liquidity_sessions=True,
                require_htf_alignment=True,
                require_no_macro_conflict=True,
                min_grade="B",
            ),
        ),
        PresetSpec(
            name="trending_only",
            description="Trade only inside trending_up / trending_down regimes with HTF alignment",
            config=EngineConfig(**base, only_trending=True, require_htf_alignment=True),
        ),
        PresetSpec(
            name="trend_precision",
            description="MT5-validated: EMA12/26/50/200 stack + DI + non-chasing RSI + ER>=0.25 + ADX>=22 + SL=2.0*ATR",
            config=EngineConfig(
                **base,
                sl_atr_mult=2.0,
                min_efficiency_ratio=0.25,
                min_adx=22.0,
                precision_trend_rule=True,
                weight_overrides={
                    "trend": 0.45,
                    "momentum": 0.30,
                    "structure_liquidity": 0.15,
                    "macro_dxy_yield": 0.10,
                    "orb_breakout": 0.0,
                    "mean_reversion": 0.0,
                    "ml_probability": 0.0,
                },
            ),
        ),
        PresetSpec(
            name="trend_macro_ablation",
            description="Ablation: Trend + Structure + Macro only (no mean-reversion/ML)",
            config=EngineConfig(
                **base,
                skip_volatile=True,
                require_htf_alignment=True,
                weight_overrides={
                    "trend": 0.40,
                    "momentum": 0.20,
                    "structure_liquidity": 0.25,
                    "macro_dxy_yield": 0.15,
                    "orb_breakout": 0.0,
                    "mean_reversion": 0.0,
                    "ml_probability": 0.0,
                },
            ),
        ),
    ]


def get_preset_config(
    name: str, horizon_bars: int = 6, account_balance: float = 10_000.0, risk_pct: float = 1.0
) -> EngineConfig:
    """Return EngineConfig for a named preset."""
    for p in build_presets(horizon_bars=horizon_bars, account_balance=account_balance, risk_pct=risk_pct):
        if p.name == name:
            return p.config
    valid = [p.name for p in build_presets()]
    raise ValueError(f"Unknown preset '{name}'. Choose from: {valid}")


def run_benchmark(
    timeframes: list[str],
    source: str = "mt5",
    symbol: str = "XAUUSD",
    bars_by_tf: dict[str, int] | None = None,
    spread_slippage_usd: float = 0.40,
    horizon_bars: int = 6,
    retrain_every: int = 24,
    datasets_override: dict[str, MarketDataset] | None = None,
) -> dict[str, Any]:
    """Evaluate all presets across requested timeframes using walk-forward out-of-sample simulation."""
    tf_bars = bars_by_tf or {"H1": 2400, "H4": 1400, "D1": 900}
    presets = build_presets(horizon_bars=horizon_bars)
    rows: list[dict[str, Any]] = []
    tf_meta: dict[str, dict[str, Any]] = {}

    for tf in timeframes:
        tf_u = tf.upper()
        if datasets_override is not None and tf_u in datasets_override:
            ds = datasets_override[tf_u]
        else:
            ds = load_market_data(
                symbol=symbol,
                timeframe=tf_u,
                bars=tf_bars.get(tf_u, 1000),
                source=source,
            )

        n = len(ds.bars)
        warmup = min(220, max(60, n // 5))
        # Adaptive retrain interval so long H1 series finish quickly while staying realistic
        rt_every = max(retrain_every, n // 60)
        max_hold = 18 if tf_u == "H1" else (12 if tf_u == "H4" else 10)
        tf_meta[tf_u] = {
            "source": ds.source,
            "broker_symbol": ds.broker_symbol,
            "bars_loaded": n,
            "dxy_bars": len(ds.dxy_bars),
            "us10y_bars": len(ds.us10y_bars),
            "start": ds.bars[0].time[:10] if ds.bars else "",
            "end": ds.bars[-1].time[:10] if ds.bars else "",
            "warmup": warmup,
        }

        for preset in presets:
            summary, _ = run_walk_forward_backtest(
                ds,
                config=preset.config,
                warmup_bars=warmup,
                spread_slippage_usd=spread_slippage_usd,
                retrain_every=rt_every,
                max_hold_bars=max_hold,
            )
            rows.append(
                {
                    "timeframe": tf_u,
                    "preset": preset.name,
                    "description": preset.description,
                    "bars_evaluated": summary.bars_evaluated,
                    "start_time": summary.start_time[:10],
                    "end_time": summary.end_time[:10],
                    "trades": summary.total_trades,
                    "win_rate_pct": round(summary.win_rate_pct, 1),
                    "profit_factor": round(summary.profit_factor, 2) if summary.profit_factor is not None else None,
                    "avg_r": round(summary.avg_r_multiple, 3),
                    "return_pct": round(summary.total_return_pct, 2),
                    "buy_hold_pct": round(summary.buy_and_hold_return_pct, 2),
                    "max_dd_pct": round(summary.max_drawdown_pct, 2),
                    "sharpe": round(summary.sharpe_approx, 2),
                    "hit_rate_pct": (
                        round(summary.directional_hit_rate_pct, 1)
                        if summary.directional_hit_rate_pct is not None
                        else None
                    ),
                    "ml_brier": round(summary.ml_brier_score, 4) if summary.ml_brier_score is not None else None,
                    "buy_signals": summary.total_signals_buy,
                    "sell_signals": summary.total_signals_sell,
                    "neutral_signals": summary.total_signals_neutral,
                }
            )

    return {
        "symbol": symbol,
        "spread_slippage_usd": spread_slippage_usd,
        "horizon_bars": horizon_bars,
        "timeframes": tf_meta,
        "results": rows,
    }


def render_benchmark_markdown(report: dict[str, Any]) -> str:
    """Format multi-timeframe benchmark results as a readable Markdown table."""
    lines = [
        f"# Gold ({report['symbol']}) Multi-Timeframe & Filter Benchmark",
        "",
        f"- **Round-trip spread/slippage cost:** `${report['spread_slippage_usd']:.2f}/oz`",
        f"- **Forward horizon:** `{report['horizon_bars']} bars`",
        "- **Evaluation:** strict walk-forward out-of-sample, next-bar-open fill, SL-before-TP intrabar order",
        "",
        "## Datasets",
        "| TF | Source | Bars | Range | DXY Bars | US10Y Bars | Warmup |",
        "|---|---|---:|---|---:|---:|---:|",
    ]
    for tf, m in report["timeframes"].items():
        lines.append(
            f"| `{tf}` | `{m['source']}` | {m['bars_loaded']} | `{m['start']}` → `{m['end']}` | "
            f"{m['dxy_bars']} | {m['us10y_bars']} | {m['warmup']} |"
        )

    lines.extend(
        [
            "",
            "## Out-of-Sample Results",
            "| TF | Preset | Trades | Win% | PF | Avg R | Return% | B&H% | MaxDD% | Hit% | Sharpe |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in report["results"]:
        pf = f"{r['profit_factor']:.2f}" if r["profit_factor"] is not None else "N/A"
        hr = f"{r['hit_rate_pct']:.1f}%" if r["hit_rate_pct"] is not None else "N/A"
        lines.append(
            f"| `{r['timeframe']}` | `{r['preset']}` | {r['trades']} | {r['win_rate_pct']:.1f}% | "
            f"{pf} | {r['avg_r']:+.3f} | {r['return_pct']:+.2f}% | {r['buy_hold_pct']:+.2f}% | "
            f"{r['max_dd_pct']:.2f}% | {hr} | {r['sharpe']:.2f} |"
        )

    lines.extend(
        [
            "",
            "## Preset Definitions",
            "- `baseline`: original untuned ensemble across all regimes & sessions",
            "- `no_volatile`: skip trades when regime is `volatile`",
            "- `active_sessions`: skip Asian & rollover hours (intraday only)",
            "- `htf_aligned`: require price & EMA50 aligned with EMA200",
            "- `strict_ab`: `no_volatile` + `active_sessions` + `htf_aligned` + no strong DXY/US10Y conflict + Grade A/B only",
            "- `trending_only`: only `trending_up` / `trending_down` regimes with HTF EMA200 alignment",
            "- `trend_macro_ablation`: Trend + Momentum + Structure + Macro only (mean-reversion/ORB/ML disabled)",
            "",
            "---",
            "*Note: Small trade counts can look misleadingly good or bad due to variance. Treat positive rows as hypotheses to validate forward on paper trading before risking capital.*",
        ]
    )
    return "\n".join(lines) + "\n"


def run_exit_experiment(
    timeframes: list[str] | None = None,
    preset_name: str = "trend_macro_ablation",
    source: str = "mt5",
    symbol: str = "XAUUSD",
    spread_slippage_usd: float = 0.40,
    datasets_override: dict[str, MarketDataset] | None = None,
) -> dict[str, Any]:
    """Compare exit-management rules using a strict 60% early / 40% unseen holdout split."""
    tfs = timeframes or ["H4", "D1"]
    bars_map = {"H1": 2400, "H4": 1400, "D1": 900}
    specs = [
        ("fixed_1.5R", "fixed", 1.5),
        ("fixed_2.0R", "fixed", 2.0),
        ("fixed_3.0R", "fixed", 3.0),
        ("be_at_1R_tp2", "be_at_1r", 2.0),
        ("partial_1R_tp3", "partial_1r", 3.0),
        ("atr_trail_1.5", "atr_trail", 2.0),
    ]
    rows: list[dict[str, Any]] = []
    for tf in tfs:
        tf_u = tf.upper()
        if datasets_override is not None and tf_u in datasets_override:
            ds = datasets_override[tf_u]
        else:
            ds = load_market_data(symbol=symbol, timeframe=tf_u, bars=bars_map.get(tf_u, 1000), source=source)

        n = len(ds.bars)
        split_idx = int(n * 0.60)
        train_ds = MarketDataset(ds.symbol, ds.broker_symbol, ds.timeframe, ds.source, ds.bars[:split_idx], ds.dxy_bars, ds.us10y_bars, ds.note)
        hold_ds = MarketDataset(ds.symbol, ds.broker_symbol, ds.timeframe, ds.source, ds.bars[max(0, split_idx - 220):], ds.dxy_bars, ds.us10y_bars, ds.note)
        max_hold = 18 if tf_u == "H1" else (14 if tf_u == "H4" else 12)
        warmup_train = min(220, max(60, len(train_ds.bars) // 4))
        warmup_hold = min(220, max(60, len(hold_ds.bars) // 3))

        for label, exit_mode, tp1_r in specs:
            base_cfg = get_preset_config(preset_name)
            cfg = EngineConfig(**{**base_cfg.__dict__, "tp1_r": tp1_r})
            tr, _ = run_walk_forward_backtest(
                train_ds, config=cfg, warmup_bars=warmup_train, spread_slippage_usd=spread_slippage_usd, retrain_every=30, max_hold_bars=max_hold, exit_mode=exit_mode
            )
            ho, _ = run_walk_forward_backtest(
                hold_ds, config=cfg, warmup_bars=warmup_hold, spread_slippage_usd=spread_slippage_usd, retrain_every=30, max_hold_bars=max_hold, exit_mode=exit_mode
            )
            rows.append(
                {
                    "timeframe": tf_u,
                    "exit_rule": label,
                    "train_trades": tr.total_trades,
                    "train_win_pct": round(tr.win_rate_pct, 1),
                    "train_pf": round(tr.profit_factor, 2) if tr.profit_factor is not None else None,
                    "train_ret_pct": round(tr.total_return_pct, 2),
                    "train_dd_pct": round(tr.max_drawdown_pct, 2),
                    "hold_trades": ho.total_trades,
                    "hold_win_pct": round(ho.win_rate_pct, 1),
                    "hold_pf": round(ho.profit_factor, 2) if ho.profit_factor is not None else None,
                    "hold_ret_pct": round(ho.total_return_pct, 2),
                    "hold_dd_pct": round(ho.max_drawdown_pct, 2),
                    "hold_avg_r": round(ho.avg_r_multiple, 3),
                }
            )
    return {"symbol": symbol, "preset": preset_name, "spread_slippage_usd": spread_slippage_usd, "results": rows}


def render_exit_experiment_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Gold ({report['symbol']}) Exit-Management Holdout Experiment (`{report['preset']}`)",
        "",
        f"- **Round-trip cost:** `${report['spread_slippage_usd']:.2f}/oz`",
        "- **Split:** First **60%** (train window) vs last **40%** (unseen holdout window; EMA200 warmup prefixed causally)",
        "- **Rule:** Only consider an exit upgrade if it improves **both** train and holdout — avoid picking single-slice winners.",
        "",
        "| TF | Exit Rule | Train Tr | Train Win% | Train PF | Train Ret% | Hold Tr | Hold Win% | Hold PF | Hold Ret% | Hold DD% | Hold AvgR |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in report["results"]:
        tpf = f"{r['train_pf']:.2f}" if r["train_pf"] is not None else "N/A"
        hpf = f"{r['hold_pf']:.2f}" if r["hold_pf"] is not None else "N/A"
        lines.append(
            f"| `{r['timeframe']}` | `{r['exit_rule']}` | {r['train_trades']} | {r['train_win_pct']:.1f}% | {tpf} | {r['train_ret_pct']:+.2f}% | "
            f"{r['hold_trades']} | {r['hold_win_pct']:.1f}% | {hpf} | {r['hold_ret_pct']:+.2f}% | {r['hold_dd_pct']:.2f}% | {r['hold_avg_r']:+.3f} |"
        )
    return "\n".join(lines) + "\n"
