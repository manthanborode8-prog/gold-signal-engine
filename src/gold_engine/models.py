"""Typed data structures for the MT5-first gold signal engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Action = Literal["BUY", "SELL", "NEUTRAL"]
RegimeType = Literal["trending_up", "trending_down", "ranging", "volatile", "quiet"]
Grade = Literal["A", "B", "C", "NO_TRADE"]


@dataclass(frozen=True)
class Bar:
    """Single CLOSED OHLCV candle normalized to UTC ISO-8601."""

    time: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LiveTick:
    """Latest broker tick from MetaTrader 5 (normalized to UTC ISO-8601)."""

    time: str
    bid: float
    ask: float
    mid: float
    spread: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MarketDataset:
    """Closed gold bars, optional live MT5 tick, and explicitly sourced macro series."""

    symbol: str
    broker_symbol: str
    timeframe: str
    source: str
    bars: list[Bar]
    dxy_bars: list[Bar] = field(default_factory=list)
    us10y_bars: list[Bar] = field(default_factory=list)
    note: str = ""
    broker_name: str = ""
    server_utc_offset_hours: float | None = None
    macro_source: str = "unavailable"  # mt5 | yahoo_delayed | csv | unavailable
    dxy_source: str = "unavailable"
    us10y_source: str = "unavailable"
    live_tick: LiveTick | None = None


@dataclass(frozen=True)
class ComponentSignal:
    """Normalized signal contribution in [-1.0, +1.0]."""

    name: str
    score: float  # -1 = strong bearish, 0 = neutral, +1 = strong bullish
    weight: float
    weighted_score: float
    summary: str
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RegimeResult:
    """Detected market regime and adaptive risk multipliers."""

    regime: RegimeType
    confidence: float
    adx: float
    bb_width_pct: float
    efficiency_ratio: float
    atr_pct: float
    ma_aligned_up: bool
    ma_aligned_down: bool
    position_size_mult: float
    stop_width_mult: float
    recommended_style: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TradePlan:
    """Illustrative execution plan calibrated for XAUUSD."""

    direction: Action
    entry: float | None
    stop_loss: float | None
    take_profit_1: float | None
    take_profit_2: float | None
    sl_distance: float | None
    risk_reward_tp1: float | None
    risk_reward_tp2: float | None
    suggested_lots: float | None
    account_balance: float
    risk_pct: float
    invalidation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SignalResult:
    """Complete output for a single closed bar timestamp."""

    generated_at: str
    bar_time: str
    symbol: str
    broker_symbol: str
    broker_name: str
    timeframe: str
    source: str
    macro_source: str
    server_utc_offset_hours: float | None
    is_stale: bool
    stale_reason: str
    bar_age_minutes: float
    live_tick: LiveTick | None
    price: float
    action: Action
    raw_score: float  # [-1.0, +1.0]
    confidence: float  # [0.0, 1.0]
    ml_prob_up: float | None
    grade: Grade
    regime: RegimeResult
    session: str
    atr: float
    components: list[ComponentSignal]
    reasons: list[str]
    warnings: list[str]
    trade_plan: TradePlan
    key_levels: dict[str, float | None]

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "bar_time": self.bar_time,
            "symbol": self.symbol,
            "broker_symbol": self.broker_symbol,
            "broker_name": self.broker_name,
            "timeframe": self.timeframe,
            "source": self.source,
            "macro_source": self.macro_source,
            "server_utc_offset_hours": self.server_utc_offset_hours,
            "is_stale": self.is_stale,
            "stale_reason": self.stale_reason,
            "bar_age_minutes": round(self.bar_age_minutes, 1),
            "live_tick": self.live_tick.to_dict() if self.live_tick is not None else None,
            "price": round(self.price, 2),
            "action": self.action,
            "raw_score": round(self.raw_score, 4),
            "confidence": round(self.confidence, 4),
            "ml_prob_up": round(self.ml_prob_up, 4) if self.ml_prob_up is not None else None,
            "grade": self.grade,
            "regime": self.regime.to_dict(),
            "session": self.session,
            "atr": round(self.atr, 2),
            "components": [c.to_dict() for c in self.components],
            "reasons": self.reasons,
            "warnings": self.warnings,
            "trade_plan": self.trade_plan.to_dict(),
            "key_levels": {
                k: (round(v, 2) if v is not None else None)
                for k, v in self.key_levels.items()
            },
            "disclaimer": (
                "Probabilistic calculation and educational output only. "
                "Not financial advice. No engine can guarantee market direction."
            ),
        }


@dataclass(frozen=True)
class BacktestTrade:
    """Single simulated out-of-sample trade."""

    signal_time: str
    entry_time: str
    exit_time: str
    direction: Literal["BUY", "SELL"]
    regime: str
    entry_price: float
    stop_loss: float
    take_profit: float
    exit_price: float
    outcome: Literal["TP", "SL", "TIME"]
    r_multiple: float
    pnl_pct: float
    cost_usd: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BacktestSummary:
    """Out-of-sample walk-forward evaluation metrics."""

    bars_evaluated: int
    start_time: str
    end_time: str
    spread_slippage_usd: float
    horizon_bars: int
    total_signals_buy: int
    total_signals_sell: int
    total_signals_neutral: int
    total_trades: int
    wins: int
    losses: int
    timeouts: int
    win_rate_pct: float
    avg_r_multiple: float
    profit_factor: float | None
    total_return_pct: float
    buy_and_hold_return_pct: float
    max_drawdown_pct: float
    sharpe_approx: float
    directional_hit_rate_pct: float | None
    ml_brier_score: float | None
    by_regime: dict[str, dict[str, float | int]]
    equity_curve: list[dict[str, float | str]]
    recent_trades: list[BacktestTrade]

    def to_dict(self) -> dict[str, Any]:
        return {
            "bars_evaluated": self.bars_evaluated,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "spread_slippage_usd": self.spread_slippage_usd,
            "horizon_bars": self.horizon_bars,
            "total_signals_buy": self.total_signals_buy,
            "total_signals_sell": self.total_signals_sell,
            "total_signals_neutral": self.total_signals_neutral,
            "total_trades": self.total_trades,
            "wins": self.wins,
            "losses": self.losses,
            "timeouts": self.timeouts,
            "win_rate_pct": round(self.win_rate_pct, 2),
            "avg_r_multiple": round(self.avg_r_multiple, 3),
            "profit_factor": round(self.profit_factor, 3) if self.profit_factor is not None else None,
            "total_return_pct": round(self.total_return_pct, 2),
            "buy_and_hold_return_pct": round(self.buy_and_hold_return_pct, 2),
            "max_drawdown_pct": round(self.max_drawdown_pct, 2),
            "sharpe_approx": round(self.sharpe_approx, 2),
            "directional_hit_rate_pct": (
                round(self.directional_hit_rate_pct, 2)
                if self.directional_hit_rate_pct is not None
                else None
            ),
            "ml_brier_score": (
                round(self.ml_brier_score, 4) if self.ml_brier_score is not None else None
            ),
            "by_regime": self.by_regime,
            "equity_curve": self.equity_curve,
            "recent_trades": [t.to_dict() for t in self.recent_trades],
        }
