"""Strict MT5-first market data loader with closed-candle enforcement and server-time -> UTC conversion."""

from __future__ import annotations

import csv
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .models import Bar, LiveTick, MarketDataset

SYMBOL_ALIASES = {
    "GOLD": "XAUUSD",
    "XAU": "XAUUSD",
    "XAU/USD": "XAUUSD",
    "XAUUSDM": "XAUUSD",
    "XAUUSD.R": "XAUUSD",
    "XAUUSD.ECN": "XAUUSD",
    "GC=F": "XAUUSD",
}

MT5_GOLD_CANDIDATES = ("XAUUSD", "XAUUSDm", "XAUUSD.r", "XAUUSD.raw", "XAUUSD.pro", "XAUUSDc", "GOLD", "GOLDm")
MT5_DXY_CANDIDATES = ("USDX", "DXY", "DX", "USDOLLAR", "USDX.r", "DXY.cash")
MT5_US10Y_CANDIDATES = ("US10Y", "TNX", "TNOTE10", "UST10Y")

# Official ICE U.S. Dollar Index (DXY) basket constant & exponents
ICE_DXY_CONSTANT = 50.14348112
ICE_DXY_BASKET = (
    ("EURUSD", -0.576),
    ("USDJPY", 0.136),
    ("GBPUSD", -0.119),
    ("USDCAD", 0.091),
    ("USDSEK", 0.042),
    ("USDCHF", 0.036),
)


def compute_ice_dxy_value(quotes: dict[str, float]) -> float | None:
    """Compute the exact official ICE DXY index from the 6 live FX pair mid/close prices."""
    val = ICE_DXY_CONSTANT
    for pair, exp in ICE_DXY_BASKET:
        px = quotes.get(pair)
        if px is None or not math.isfinite(px) or px <= 0.0:
            return None
        val *= px ** exp
    return round(val, 3) if 70.0 <= val <= 150.0 else None


def _pair_candidates(pair: str, gold_symbol: str) -> list[str]:
    """Infer optional broker suffix (e.g. 'm', '.r', '.pro') from the chosen gold symbol."""
    cands = [pair]
    gs = gold_symbol or ""
    for prefix in ("XAUUSD", "GOLD"):
        if gs.upper().startswith(prefix) and len(gs) > len(prefix):
            suf = gs[len(prefix) :]
            cands.insert(0, f"{pair}{suf}")
            break
    return cands


def fetch_mt5_live_ice_dxy(mt5: object, gold_symbol: str = "XAUUSD") -> dict[str, object] | None:
    """Read live ICE DXY directly from the broker's 6 MT5 FX ticks (zero Yahoo delay)."""
    mids: dict[str, float] = {}
    for pair, _ in ICE_DXY_BASKET:
        sym = _pick_mt5_symbol(mt5, _pair_candidates(pair, gold_symbol))
        if sym is None:
            return None
        tick = mt5.symbol_info_tick(sym)  # type: ignore[attr-defined]
        if tick is None or float(tick.bid) <= 0.0:
            tick = _wait_for_tick(mt5, sym, timeout_s=1.5)
        if tick is None or float(tick.bid) <= 0.0:
            return None
        ask = float(tick.ask) if float(tick.ask) > 0.0 else float(tick.bid)
        mids[pair] = (float(tick.bid) + ask) / 2.0
    val = compute_ice_dxy_value(mids)
    if val is None:
        return None
    return {"value": val, "source": "mt5_ice_basket"}


def _build_mt5_ice_dxy_bars(
    mt5: object,
    mt5_tf: int,
    offset_s: int,
    bars: int,
    timeframe: str,
    gold_symbol: str,
) -> list[Bar]:
    """Build closed historical ICE DXY bars directly from the 6 MT5 FX pairs (aligned on UTC timestamps)."""
    by_pair: dict[str, dict[str, Bar]] = {}
    for pair, _ in ICE_DXY_BASKET:
        sym = _pick_mt5_symbol(mt5, _pair_candidates(pair, gold_symbol))
        if sym is None:
            return []
        rates = mt5.copy_rates_from_pos(sym, mt5_tf, 1, bars)  # type: ignore[attr-defined]
        if rates is None or len(rates) == 0:
            return []
        p_bars = drop_unclosed_bars(_mt5_rates_to_bars(rates, offset_s, bars), timeframe)
        if not p_bars:
            return []
        by_pair[pair] = {b.time: b for b in p_bars}
    common = sorted(set.intersection(*(set(m.keys()) for m in by_pair.values())))
    out: list[Bar] = []
    for t in common:
        o = compute_ice_dxy_value({p: by_pair[p][t].open for p, _ in ICE_DXY_BASKET})
        c = compute_ice_dxy_value({p: by_pair[p][t].close for p, _ in ICE_DXY_BASKET})
        if o is None or c is None:
            continue
        hi = max(o, c)
        lo = min(o, c)
        out.append(Bar(time=t, open=o, high=hi, low=lo, close=c, volume=0.0))
    return out[-bars:]

YF_MAP = {
    "XAUUSD": "GC=F",
    "DXY": "DX-Y.NYB",
    "US10Y": "^TNX",
}

YF_INTERVAL = {
    "M15": "15m",
    "M30": "30m",
    "H1": "1h",
    "H4": "1h",  # resampled to 4h
    "D1": "1d",
}

YF_RANGE = {
    "15m": "60d",
    "30m": "60d",
    "1h": "730d",
    "1d": "5y",
}

YF_RANGE_FALLBACK = {
    "15m": "30d",
    "30m": "30d",
    "1h": "60d",
    "1d": "2y",
}

BAR_SECONDS = {
    "M1": 60,
    "M5": 300,
    "M15": 900,
    "M30": 1800,
    "H1": 3600,
    "H4": 14400,
    "D1": 86400,
}


def normalize_symbol(raw: str) -> str:
    """Normalize common gold broker suffixes to canonical XAUUSD."""
    s = raw.upper().strip()
    for suf in (".CASH", ".R", ".RAW", ".PRO", ".ECN", "_STD", ".STD"):
        if s.endswith(suf):
            s = s[: -len(suf)]
    if s in SYMBOL_ALIASES:
        return SYMBOL_ALIASES[s]
    if s.endswith(("M", "C")) and s[:-1] in SYMBOL_ALIASES:
        s = s[:-1]
        return SYMBOL_ALIASES[s]
    return s


def compute_server_utc_offset_seconds(
    server_epoch: float,
    now_utc_epoch: float | None = None,
    explicit_offset_hours: float | None = None,
) -> int:
    """Compute MT5 broker server offset from UTC in seconds (whole-hour auto-detect with freshness guard).

    Example: broker server clock is UTC+2 (EET) -> returns +7200 so utc_ts = server_ts - 7200.
    Refuses to auto-detect from a stale/cached tick (e.g. right after PC wake-up) so a stale
    price can never masquerade as fresh (age_seconds=0, stale=False).
    """
    if explicit_offset_hours is not None:
        return int(round(explicit_offset_hours * 3600))
    now_ts = now_utc_epoch if now_utc_epoch is not None else datetime.now(timezone.utc).timestamp()
    raw_diff = server_epoch - now_ts
    rounded = int(round(raw_diff / 3600.0) * 3600)
    drift_from_hour = abs(raw_diff - rounded)
    if drift_from_hour > 180.0:
        raise ValueError(
            f"Cannot safely auto-detect MT5 broker server UTC offset (tick vs UTC diff={raw_diff / 3600:.2f}h, "
            f"off whole hour by {drift_from_hour:.0f}s — tick may be stale/cached). "
            "Pass --server-utc-offset explicitly (e.g. --server-utc-offset 2)."
        )
    if rounded < -5 * 3600 or rounded > 9 * 3600:
        raise ValueError(
            f"Detected MT5 server UTC offset {rounded / 3600:+.0f}h is outside expected broker range [-5, +9]. "
            "Pass --server-utc-offset explicitly."
        )
    return rounded


def server_epoch_to_utc_iso(server_epoch: float, offset_seconds: int) -> str:
    """Convert an MT5 broker-server Unix timestamp to a true UTC ISO-8601 string."""
    return datetime.fromtimestamp(float(server_epoch) - offset_seconds, tz=timezone.utc).isoformat()


def drop_unclosed_bars(bars: list[Bar], timeframe: str, now_utc: datetime | None = None) -> list[Bar]:
    """Drop any trailing candle whose close time has not yet passed in UTC."""
    if not bars:
        return []
    now = now_utc if now_utc is not None else datetime.now(timezone.utc)
    bar_s = BAR_SECONDS.get(timeframe.upper(), 3600)
    closed: list[Bar] = []
    for b in bars:
        open_dt = datetime.fromisoformat(b.time.replace("Z", "+00:00")).astimezone(timezone.utc)
        if open_dt.timestamp() + bar_s <= now.timestamp():
            closed.append(b)
    return closed


def resample_h4(bars: list[Bar]) -> list[Bar]:
    """Resample UTC hourly bars into 4-hour buckets (00, 04, 08, 12, 16, 20 UTC)."""
    if not bars:
        return []
    buckets: dict[str, list[Bar]] = {}
    for b in bars:
        dt = datetime.fromisoformat(b.time.replace("Z", "+00:00")).astimezone(timezone.utc)
        bucket_hour = (dt.hour // 4) * 4
        key_dt = dt.replace(hour=bucket_hour, minute=0, second=0, microsecond=0)
        key = key_dt.isoformat()
        buckets.setdefault(key, []).append(b)
    out: list[Bar] = []
    for key in sorted(buckets):
        chunk = buckets[key]
        out.append(
            Bar(
                time=key,
                open=chunk[0].open,
                high=max(x.high for x in chunk),
                low=min(x.low for x in chunk),
                close=chunk[-1].close,
                volume=sum(x.volume for x in chunk),
            )
        )
    return out


def _clean_bars(bars: Iterable[Bar], max_bars: int) -> list[Bar]:
    dedup: dict[str, Bar] = {}
    for b in bars:
        if any(v is None or not math.isfinite(v) for v in (b.open, b.high, b.low, b.close)):
            continue
        if b.high < b.low or b.close <= 0:
            continue
        dedup[b.time] = b
    ordered = [dedup[k] for k in sorted(dedup)]
    return ordered[-max_bars:] if max_bars > 0 else ordered


def load_csv(path: str | Path, max_bars: int = 1000) -> list[Bar]:
    """Load OHLCV CSV (columns: time/date/timestamp, open, high, low, close, [volume])."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"CSV file not found: {p}")
    bars: list[Bar] = []
    with p.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"CSV file has no header: {p}")
        cols = {c.strip().lower(): c for c in reader.fieldnames}
        t_col = cols.get("time") or cols.get("date") or cols.get("timestamp") or cols.get("datetime")
        if not t_col:
            raise ValueError(f"CSV must contain a time/date/timestamp column: {reader.fieldnames}")
        for req in ("open", "high", "low", "close"):
            if req not in cols:
                raise ValueError(f"CSV missing required column '{req}': {reader.fieldnames}")
        v_col = cols.get("volume") or cols.get("tick_volume")
        for row in reader:
            raw_t = row[t_col].strip()
            dt = datetime.fromisoformat(raw_t.replace("Z", "+00:00"))
            dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
            vol = float(row[v_col]) if v_col and row[v_col] not in (None, "") else 0.0
            bars.append(
                Bar(
                    time=dt.isoformat(),
                    open=float(row[cols["open"]]),
                    high=float(row[cols["high"]]),
                    low=float(row[cols["low"]]),
                    close=float(row[cols["close"]]),
                    volume=vol,
                )
            )
    return _clean_bars(bars, max_bars)


def save_csv(bars: list[Bar], path: str | Path) -> None:
    """Write OHLCV bars to CSV."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["time", "open", "high", "low", "close", "volume"])
        for b in bars:
            writer.writerow(
                [b.time, f"{b.open:.2f}", f"{b.high:.2f}", f"{b.low:.2f}", f"{b.close:.2f}", f"{b.volume:.0f}"]
            )


def _fetch_yfinance_lib(ticker: str, timeframe: str, max_bars: int, period_override: str | None = None) -> list[Bar]:
    import pandas as pd  # type: ignore
    import yfinance as yf  # type: ignore

    tf = timeframe.upper()
    interval = YF_INTERVAL[tf]
    period = period_override or YF_RANGE[interval]
    df = yf.download(
        ticker,
        period=period,
        interval=interval,
        progress=False,
        auto_adjust=False,
        prepost=False,
    )
    if df is None or df.empty:
        return []
    if hasattr(df.columns, "nlevels") and df.columns.nlevels > 1:
        df.columns = df.columns.get_level_values(0)
    bars: list[Bar] = []
    for idx, row in df.iterrows():
        t = idx.tz_localize("UTC") if idx.tzinfo is None else idx.tz_convert("UTC")
        vol_raw = row.get("Volume", 0.0)
        vol = 0.0 if pd.isna(vol_raw) else float(vol_raw)
        bars.append(
            Bar(
                time=t.isoformat(),
                open=float(row["Open"]),
                high=float(row["High"]),
                low=float(row["Low"]),
                close=float(row["Close"]),
                volume=vol,
            )
        )
    if tf == "H4":
        bars = resample_h4(bars)
    return drop_unclosed_bars(_clean_bars(bars, max_bars + 2), tf)[-max_bars:]


def _fetch_yahoo_http(
    ticker: str, timeframe: str, max_bars: int, timeout: int = 15, period_override: str | None = None
) -> list[Bar]:
    """Dependency-free Yahoo Finance v8 chart fallback for delayed macro feeds or explicit yfinance mode."""
    tf = timeframe.upper()
    interval = YF_INTERVAL[tf]
    range_str = period_override or YF_RANGE[interval]
    encoded = urllib.parse.quote(ticker, safe="")
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}"
        f"?interval={interval}&range={range_str}&includePrePost=false"
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; gold-signal-engine/0.2)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    results = (payload.get("chart") or {}).get("result") or []
    if not results:
        return []
    res = results[0]
    timestamps = res.get("timestamp") or []
    quote_list = (res.get("indicators") or {}).get("quote") or []
    if not timestamps or not quote_list:
        return []
    q = quote_list[0]
    opens = q.get("open") or []
    highs = q.get("high") or []
    lows = q.get("low") or []
    closes = q.get("close") or []
    volumes = q.get("volume") or []
    bars: list[Bar] = []
    for i, ts in enumerate(timestamps):
        o = opens[i] if i < len(opens) else None
        h = highs[i] if i < len(highs) else None
        l = lows[i] if i < len(lows) else None
        c = closes[i] if i < len(closes) else None
        if None in (o, h, l, c):
            continue
        v = volumes[i] if i < len(volumes) and volumes[i] is not None else 0.0
        dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
        bars.append(Bar(time=dt.isoformat(), open=float(o), high=float(h), low=float(l), close=float(c), volume=float(v)))
    if tf == "H4":
        bars = resample_h4(bars)
    return drop_unclosed_bars(_clean_bars(bars, max_bars + 2), tf)[-max_bars:]


def fetch_yahoo_ticker(ticker: str, timeframe: str, max_bars: int) -> tuple[str, list[Bar]]:
    """Fetch closed bars via yfinance library, falling back to shorter range and stdlib Yahoo HTTP."""
    errors: list[str] = []
    interval = YF_INTERVAL[timeframe.upper()]
    periods = [YF_RANGE[interval]]
    fb = YF_RANGE_FALLBACK.get(interval)
    if fb and fb not in periods:
        periods.append(fb)
    for period in periods:
        try:
            bars = _fetch_yfinance_lib(ticker, timeframe, max_bars, period_override=period)
            if bars:
                return "yfinance", bars
        except Exception as exc:
            errors.append(f"yfinance({period}): {exc}")
        try:
            bars = _fetch_yahoo_http(ticker, timeframe, max_bars, period_override=period)
            if bars:
                return "yahoo_http", bars
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError) as exc:
            errors.append(f"yahoo_http({period}): {exc}")
    detail = "; ".join(errors) if errors else "empty response"
    raise RuntimeError(f"Failed to fetch {ticker} ({timeframe}): {detail}")


def _wait_for_tick(mt5: object, symbol: str, timeout_s: float = 5.0):
    """Wait briefly after symbol_select() for MT5 to populate the initial tick."""
    deadline = time.monotonic() + timeout_s
    tick = mt5.symbol_info_tick(symbol)  # type: ignore[attr-defined]
    while (tick is None or float(tick.time) <= 0.0 or float(tick.bid) <= 0.0) and time.monotonic() < deadline:
        time.sleep(0.25)
        tick = mt5.symbol_info_tick(symbol)  # type: ignore[attr-defined]
    return tick


def _pick_mt5_symbol(mt5: object, candidates: Iterable[str]) -> str | None:
    for cand in candidates:
        if not cand:
            continue
        info = mt5.symbol_info(cand)  # type: ignore[attr-defined]
        if info is None:
            continue
        if not info.visible:
            mt5.symbol_select(cand, True)  # type: ignore[attr-defined]
        return cand
    return None


def _mt5_rates_to_bars(rates: object, offset_seconds: int, max_bars: int) -> list[Bar]:
    bars = [
        Bar(
            time=server_epoch_to_utc_iso(int(r["time"]), offset_seconds),  # type: ignore[index]
            open=float(r["open"]),  # type: ignore[index]
            high=float(r["high"]),  # type: ignore[index]
            low=float(r["low"]),  # type: ignore[index]
            close=float(r["close"]),  # type: ignore[index]
            volume=float(r["tick_volume"]),  # type: ignore[index]
        )
        for r in rates  # type: ignore[attr-defined]
    ]
    return _clean_bars(bars, max_bars)


def fetch_mt5_live_tick(
    mt5_symbol: str | None = None,
    server_utc_offset_hours: float | None = None,
) -> dict[str, object]:
    """Read a single live tick directly from a logged-in MetaTrader 5 terminal (UTC-normalized)."""
    try:
        import MetaTrader5 as mt5  # type: ignore
    except ImportError as exc:
        raise RuntimeError("MetaTrader5 package not installed. Run: pip install MetaTrader5") from exc
    if not mt5.initialize():
        raise RuntimeError(f"MT5 initialize() failed: {mt5.last_error()}")
    try:
        candidates = ([mt5_symbol] if mt5_symbol else []) + list(MT5_GOLD_CANDIDATES)
        chosen = _pick_mt5_symbol(mt5, candidates)
        if chosen is None:
            raise RuntimeError(f"Gold symbol not found in MT5 Market Watch. Tried: {candidates}")
        tick = _wait_for_tick(mt5, chosen)
        if tick is None or float(tick.time) <= 0.0:
            raise RuntimeError(f"No live tick returned by MT5 for {chosen}.")
        acct = mt5.account_info()
        broker_name = str(acct.company) if acct is not None and getattr(acct, "company", "") else ""
        offset_s = compute_server_utc_offset_seconds(float(tick.time), explicit_offset_hours=server_utc_offset_hours)
        tick_utc = datetime.fromtimestamp(float(tick.time) - offset_s, tz=timezone.utc)
        bid = float(tick.bid)
        ask = float(tick.ask)
        mid = (bid + ask) / 2.0
        age_s = max(0.0, (datetime.now(timezone.utc) - tick_utc).total_seconds())
        return {
            "source": "mt5",
            "broker_name": broker_name,
            "symbol": chosen,
            "bid": round(bid, 2),
            "ask": round(ask, 2),
            "mid": round(mid, 2),
            "spread": round(ask - bid, 2),
            "time_utc": tick_utc.isoformat(),
            "server_utc_offset_hours": round(offset_s / 3600.0, 2),
            "age_seconds": round(age_s, 1),
            "stale": age_s > 120.0,
        }
    finally:
        mt5.shutdown()


def _fetch_mt5_dataset(
    symbol: str,
    timeframe: str,
    bars: int,
    mt5_symbol: str | None = None,
    server_utc_offset_hours: float | None = None,
    include_macro: bool = True,
) -> MarketDataset:
    """Strictly load CLOSED candles + live tick from MT5; raise loudly on any failure."""
    try:
        import MetaTrader5 as mt5  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "MT5 is required (--source mt5), but the MetaTrader5 package is not installed. "
            "Install it on Windows with: pip install MetaTrader5"
        ) from exc

    if not mt5.initialize():
        raise RuntimeError(
            f"MT5 initialize() failed ({mt5.last_error()}). "
            "Open your broker's MetaTrader 5 terminal, log in to your account (demo is fine), and retry. "
            "Refusing to fall back silently to Yahoo futures."
        )

    try:
        tf_map = {
            "M15": mt5.TIMEFRAME_M15,
            "M30": mt5.TIMEFRAME_M30,
            "H1": mt5.TIMEFRAME_H1,
            "H4": mt5.TIMEFRAME_H4,
            "D1": mt5.TIMEFRAME_D1,
        }
        mt5_tf = tf_map.get(timeframe.upper())
        if mt5_tf is None:
            raise ValueError(f"Unsupported timeframe for MT5: {timeframe}")

        # Explicit user symbol takes strict priority; otherwise try common gold variants
        gold_candidates = [mt5_symbol] if mt5_symbol else list(MT5_GOLD_CANDIDATES)
        if not mt5_symbol and symbol not in gold_candidates:
            gold_candidates.insert(0, symbol)
        chosen = _pick_mt5_symbol(mt5, gold_candidates)
        if chosen is None:
            raise RuntimeError(
                f"Gold symbol not found in MT5 Market Watch (tried: {gold_candidates}). "
                "Enable it in Market Watch and pass --mt5-symbol <EXACT_SYMBOL>."
            )

        tick = _wait_for_tick(mt5, chosen)
        if tick is None or float(tick.time) <= 0.0:
            raise RuntimeError(f"MT5 returned no live tick for '{chosen}'. Check Market Watch / connection.")
        if float(tick.bid) < 500.0:
            raise RuntimeError(
                f"MT5 symbol '{chosen}' price is {tick.bid} (< 500) — looks like a stock (e.g. Barrick GOLD), "
                "not spot XAUUSD. Pass --mt5-symbol XAUUSD (or your broker's exact gold symbol)."
            )

        offset_s = compute_server_utc_offset_seconds(
            float(tick.time), explicit_offset_hours=server_utc_offset_hours
        )
        offset_hrs = round(offset_s / 3600.0, 2)

        # CRITICAL: start_pos=1 skips the currently forming (unclosed) candle!
        rates = mt5.copy_rates_from_pos(chosen, mt5_tf, 1, bars)
        if rates is None or len(rates) == 0:
            raise RuntimeError(f"MT5 returned zero closed {timeframe} bars for '{chosen}'.")
        gold_bars = _mt5_rates_to_bars(rates, offset_s, bars)
        gold_bars = drop_unclosed_bars(gold_bars, timeframe)
        if not gold_bars:
            raise RuntimeError(f"No closed UTC-validated {timeframe} bars available for '{chosen}'.")

        acct = mt5.account_info()
        broker_name = str(acct.company) if acct is not None and getattr(acct, "company", "") else ""

        tick_utc = server_epoch_to_utc_iso(float(tick.time), offset_s)
        live_tick = LiveTick(
            time=tick_utc,
            bid=round(float(tick.bid), 2),
            ask=round(float(tick.ask), 2),
            mid=round((float(tick.bid) + float(tick.ask)) / 2.0, 2),
            spread=round(float(tick.ask) - float(tick.bid), 2),
        )

        # Macro: try broker MT5 first; only use Yahoo for missing macro and label as delayed!
        dxy_bars: list[Bar] = []
        dxy_source = "unavailable"
        us10y_bars: list[Bar] = []
        us10y_source = "unavailable"
        if include_macro:
            dxy_sym = _pick_mt5_symbol(mt5, MT5_DXY_CANDIDATES)
            if dxy_sym is not None:
                d_rates = mt5.copy_rates_from_pos(dxy_sym, mt5_tf, 1, bars)
                if d_rates is not None and len(d_rates) > 0:
                    cand_bars = drop_unclosed_bars(_mt5_rates_to_bars(d_rates, offset_s, bars), timeframe)
                    # Reject equity tickers sharing the name USDX/DX (real DXY sits in ~70..150)
                    if cand_bars and 70.0 <= cand_bars[-1].close <= 150.0:
                        dxy_bars = cand_bars
                        dxy_source = "mt5"
            if not dxy_bars:
                ice_bars = _build_mt5_ice_dxy_bars(mt5, mt5_tf, offset_s, bars, timeframe, chosen)
                if ice_bars:
                    dxy_bars = ice_bars
                    dxy_source = "mt5_ice_basket"
            if not dxy_bars:
                try:
                    _, dxy_bars = fetch_yahoo_ticker(YF_MAP["DXY"], timeframe, bars)
                    if dxy_bars:
                        dxy_source = "yahoo_delayed"
                except Exception:
                    dxy_bars = []

            tnx_sym = _pick_mt5_symbol(mt5, MT5_US10Y_CANDIDATES)
            if tnx_sym is not None:
                t_rates = mt5.copy_rates_from_pos(tnx_sym, mt5_tf, 1, bars)
                if t_rates is not None and len(t_rates) > 0:
                    cand_bars = drop_unclosed_bars(_mt5_rates_to_bars(t_rates, offset_s, bars), timeframe)
                    # Sanity check yield value (0.1% .. 20%)
                    if cand_bars and 0.1 <= cand_bars[-1].close <= 20.0:
                        us10y_bars = cand_bars
                        us10y_source = "mt5"
            if not us10y_bars:
                try:
                    _, us10y_bars = fetch_yahoo_ticker(YF_MAP["US10Y"], timeframe, bars)
                    if us10y_bars:
                        us10y_source = "yahoo_delayed"
                except Exception:
                    us10y_bars = []

        dxy_is_live = dxy_source in ("mt5", "mt5_ice_basket")
        if dxy_is_live and us10y_source == "mt5":
            macro_source = "mt5"
        elif dxy_is_live and us10y_source == "yahoo_delayed":
            macro_source = "mt5_dxy_yahoo_us10y"
        elif "yahoo_delayed" in (dxy_source, us10y_source):
            macro_source = "yahoo_delayed"
        elif dxy_is_live or us10y_source == "mt5":
            macro_source = "mt5"
        else:
            macro_source = "unavailable"

        return MarketDataset(
            symbol=normalize_symbol(symbol),
            broker_symbol=chosen,
            broker_name=broker_name,
            timeframe=timeframe.upper(),
            source="mt5",
            bars=gold_bars,
            dxy_bars=dxy_bars,
            us10y_bars=us10y_bars,
            server_utc_offset_hours=offset_hrs,
            macro_source=macro_source,
            dxy_source=dxy_source,
            us10y_source=us10y_source,
            live_tick=live_tick,
            note=f"Closed MT5 candles from {broker_name or 'broker'} ({chosen}), server offset {offset_hrs:+.2f}h -> UTC.",
        )
    finally:
        mt5.shutdown()


def load_market_data(
    symbol: str = "XAUUSD",
    timeframe: str = "H4",
    bars: int = 1400,
    source: str = "mt5",
    csv_path: str | None = None,
    dxy_csv_path: str | None = None,
    us10y_csv_path: str | None = None,
    include_macro: bool = True,
    mt5_symbol: str | None = None,
    server_utc_offset_hours: float | None = None,
) -> MarketDataset:
    """Load real market data strictly without silent cross-source fallbacks.

    - "mt5" (default): requires live MT5 terminal; raises loudly if unavailable.
    - "yfinance": explicit Yahoo Finance GC=F futures proxy (delayed; for research/CI only).
    - "csv": explicit user-provided CSV file.
    """
    canon = normalize_symbol(symbol)
    tf = timeframe.upper()
    if tf not in YF_INTERVAL:
        raise ValueError(f"Unsupported timeframe '{timeframe}'. Choose from {sorted(YF_INTERVAL)}.")

    src = source.lower()
    if src == "mt5":
        return _fetch_mt5_dataset(
            canon,
            tf,
            bars,
            mt5_symbol=mt5_symbol,
            server_utc_offset_hours=server_utc_offset_hours,
            include_macro=include_macro,
        )

    if src == "yfinance":
        ticker = YF_MAP.get(canon, symbol)
        used_source, gold_bars = fetch_yahoo_ticker(ticker, tf, bars)
        dxy_bars: list[Bar] = []
        us10y_bars: list[Bar] = []
        dxy_src = "unavailable"
        tnx_src = "unavailable"
        if include_macro:
            try:
                _, dxy_bars = fetch_yahoo_ticker(YF_MAP["DXY"], tf, bars)
                if dxy_bars:
                    dxy_src = "yahoo_delayed"
            except Exception:
                dxy_bars = []
            try:
                _, us10y_bars = fetch_yahoo_ticker(YF_MAP["US10Y"], tf, bars)
                if us10y_bars:
                    tnx_src = "yahoo_delayed"
            except Exception:
                us10y_bars = []
        return MarketDataset(
            symbol=canon,
            broker_symbol=ticker,
            timeframe=tf,
            source=used_source,
            bars=gold_bars,
            dxy_bars=dxy_bars,
            us10y_bars=us10y_bars,
            macro_source="yahoo_delayed" if (dxy_bars or us10y_bars) else "unavailable",
            dxy_source=dxy_src,
            us10y_source=tnx_src,
            note="EXPLICIT Yahoo Finance futures proxy (GC=F) — delayed, NOT broker MT5 spot.",
        )

    if src == "csv":
        if not csv_path:
            raise ValueError("--csv is required when --source csv")
        gold_bars = load_csv(csv_path, max_bars=bars)
        dxy_bars = load_csv(dxy_csv_path, max_bars=bars) if (include_macro and dxy_csv_path) else []
        us10y_bars = load_csv(us10y_csv_path, max_bars=bars) if (include_macro and us10y_csv_path) else []
        return MarketDataset(
            symbol=canon,
            broker_symbol=Path(csv_path).name,
            timeframe=tf,
            source="csv",
            bars=gold_bars,
            dxy_bars=dxy_bars,
            us10y_bars=us10y_bars,
            macro_source="csv" if (dxy_bars or us10y_bars) else "unavailable",
            dxy_source="csv" if dxy_bars else "unavailable",
            us10y_source="csv" if us10y_bars else "unavailable",
            note=f"Loaded from user-provided CSV ({Path(csv_path).name}).",
        )

    raise ValueError(
        f"Unsupported source '{source}'. Choose strictly from: mt5 (default), yfinance, csv. "
        "Silent fallback from MT5 to Yahoo is intentionally disabled."
    )
