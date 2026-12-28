"""Market data loaders for Gold (XAUUSD / GC=F) and macro context (DXY, US10Y)."""

from __future__ import annotations

import csv
import json
import math
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

from .models import Bar, MarketDataset

SYMBOL_ALIASES = {
    "GOLD": "XAUUSD",
    "XAU": "XAUUSD",
    "XAU/USD": "XAUUSD",
    "XAUUSDM": "XAUUSD",
    "XAUUSD.R": "XAUUSD",
    "XAUUSD.ECN": "XAUUSD",
    "GC=F": "XAUUSD",
}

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
    "M15": 900,
    "M30": 1800,
    "H1": 3600,
    "H4": 14400,
    "D1": 86400,
}


def normalize_symbol(raw: str) -> str:
    """Normalize common gold broker suffixes to canonical XAUUSD."""
    s = raw.upper().strip()
    for suf in (".CASH", ".R", ".ECN", "_STD", ".STD"):
        if s.endswith(suf):
            s = s[: -len(suf)]
    if s in SYMBOL_ALIASES:
        return SYMBOL_ALIASES[s]
    if s.endswith("M") and s[:-1] in SYMBOL_ALIASES:
        return SYMBOL_ALIASES[s[:-1]]
    return s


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
        if any(
            v is None or not math.isfinite(v)
            for v in (b.open, b.high, b.low, b.close)
        ):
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
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            else:
                dt = dt.astimezone(timezone.utc)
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
    return _clean_bars(bars, max_bars)


def _fetch_yahoo_http(
    ticker: str, timeframe: str, max_bars: int, timeout: int = 15, period_override: str | None = None
) -> list[Bar]:
    """Dependency-free Yahoo Finance v8 chart fallback."""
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
        headers={"User-Agent": "Mozilla/5.0 (compatible; gold-signal-engine/0.1)"},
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
    return _clean_bars(bars, max_bars)


def _fetch_mt5(symbol: str, timeframe: str, max_bars: int) -> tuple[str, list[Bar]] | None:
    try:
        import MetaTrader5 as mt5  # type: ignore
    except ImportError:
        return None
    if not mt5.initialize():
        return None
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
            return None
        chosen = None
        for cand in ("XAUUSD", "XAUUSDm", "XAUUSD.r", "GOLD", symbol):
            info = mt5.symbol_info(cand)
            if info is not None:
                if not info.visible:
                    mt5.symbol_select(cand, True)
                chosen = cand
                break
        if chosen is None:
            return None
        rates = mt5.copy_rates_from_pos(chosen, mt5_tf, 0, max_bars)
        if rates is None or len(rates) == 0:
            return None
        bars = [
            Bar(
                time=datetime.fromtimestamp(int(r["time"]), tz=timezone.utc).isoformat(),
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                volume=float(r["tick_volume"]),
            )
            for r in rates
        ]
        return chosen, _clean_bars(bars, max_bars)
    finally:
        mt5.shutdown()


def fetch_yahoo_ticker(ticker: str, timeframe: str, max_bars: int) -> tuple[str, list[Bar]]:
    """Fetch ticker via yfinance library, falling back to shorter range and stdlib Yahoo HTTP."""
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


def generate_synthetic_gold_bars(
    n_bars: int = 720,
    timeframe: str = "H1",
    seed: int = 42,
    start_price: float = 2900.0,
) -> tuple[list[Bar], list[Bar], list[Bar]]:
    """Generate deterministic multi-regime synthetic gold, DXY, and US10Y bars for tests/demo."""
    import random

    rng = random.Random(seed)
    step_s = BAR_SECONDS.get(timeframe.upper(), 3600)
    # Start on a Monday morning UTC
    start_dt = datetime(2026, 9, 7, 0, 0, tzinfo=timezone.utc)
    dt = start_dt

    gold_bars: list[Bar] = []
    dxy_bars: list[Bar] = []
    us10y_bars: list[Bar] = []

    price = start_price
    dxy = 101.5
    tnx = 4.15

    # Regime schedule (trend up, range, volatile chop, pullback/trend down, quiet squeeze, breakout up)
    regimes = [
        (0.00045, 0.0022),  # steady uptrend
        (0.00000, 0.0018),  # ranging
        (-0.00042, 0.0026),  # downtrend
        (0.00005, 0.0046),  # high volatility chop
        (0.00002, 0.0009),  # quiet compression
        (0.00055, 0.0025),  # breakout uptrend
    ]
    seg_len = max(60, n_bars // len(regimes))

    for i in range(n_bars):
        # Skip weekend hours for realism
        while dt.weekday() >= 5:
            dt += timedelta(seconds=step_s)

        seg_idx = min(i // seg_len, len(regimes) - 1)
        drift, vol = regimes[seg_idx]

        # Session volatility multiplier (London/NY active vs Asian quiet)
        hour = dt.hour
        sess_mult = 1.35 if 12 <= hour <= 17 else (1.15 if 7 <= hour <= 20 else 0.72)

        macro_shock = rng.gauss(0.0, 1.0)
        dxy_ret = -0.35 * drift + 0.0009 * macro_shock + rng.gauss(0.0, 0.0006)
        tnx_ret = -0.25 * drift + 0.0015 * macro_shock + rng.gauss(0.0, 0.0012)

        # Gold reacts inversely to DXY shock plus its own trend/mean-reversion noise
        gold_ret = drift - 0.55 * dxy_ret + rng.gauss(0.0, vol * sess_mult)

        o = price
        c = max(500.0, o * (1.0 + gold_ret))
        wick_up = abs(rng.gauss(0.0, vol * sess_mult * 0.65)) * o
        wick_dn = abs(rng.gauss(0.0, vol * sess_mult * 0.65)) * o
        h = max(o, c) + wick_up
        l = max(500.0, min(o, c) - wick_dn)
        vol_qty = round((900 + abs(gold_ret) * 450000) * sess_mult * rng.uniform(0.7, 1.35))

        ts = dt.isoformat()
        gold_bars.append(Bar(ts, round(o, 2), round(h, 2), round(l, 2), round(c, 2), float(vol_qty)))

        dxy_o = dxy
        dxy_c = max(70.0, dxy_o * (1.0 + dxy_ret))
        dxy_bars.append(
            Bar(
                ts,
                round(dxy_o, 3),
                round(max(dxy_o, dxy_c) * 1.0005, 3),
                round(min(dxy_o, dxy_c) * 0.9995, 3),
                round(dxy_c, 3),
                1000.0,
            )
        )

        tnx_o = tnx
        tnx_c = max(0.5, tnx_o * (1.0 + tnx_ret))
        us10y_bars.append(
            Bar(
                ts,
                round(tnx_o, 3),
                round(max(tnx_o, tnx_c) * 1.001, 3),
                round(min(tnx_o, tnx_c) * 0.999, 3),
                round(tnx_c, 3),
                1000.0,
            )
        )

        price, dxy, tnx = c, dxy_c, tnx_c
        dt += timedelta(seconds=step_s)

    return gold_bars, dxy_bars, us10y_bars


def load_market_data(
    symbol: str = "XAUUSD",
    timeframe: str = "H1",
    bars: int = 600,
    source: str = "auto",
    csv_path: str | None = None,
    dxy_csv_path: str | None = None,
    us10y_csv_path: str | None = None,
    include_macro: bool = True,
) -> MarketDataset:
    """Load gold and optional macro OHLCV data according to requested source."""
    canon = normalize_symbol(symbol)
    tf = timeframe.upper()
    if tf not in YF_INTERVAL:
        raise ValueError(f"Unsupported timeframe '{timeframe}'. Choose from {sorted(YF_INTERVAL)}.")

    src = source.lower()
    if src == "demo":
        g, d, t = generate_synthetic_gold_bars(n_bars=bars, timeframe=tf)
        return MarketDataset(
            symbol=canon,
            broker_symbol="SYNTHETIC_DEMO",
            timeframe=tf,
            source="synthetic_demo",
            bars=g,
            dxy_bars=d if include_macro else [],
            us10y_bars=t if include_macro else [],
            note="Deterministic synthetic multi-regime data for offline testing/demo only.",
            is_synthetic=True,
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
            note=f"Loaded from local CSV ({Path(csv_path).name}).",
            is_synthetic="sample" in Path(csv_path).name.lower(),
        )

    if src in ("auto", "mt5"):
        mt5_res = _fetch_mt5(canon, tf, bars)
        if mt5_res is not None:
            broker_sym, gold_bars = mt5_res
            dxy_bars: list[Bar] = []
            us10y_bars: list[Bar] = []
            if include_macro:
                try:
                    _, dxy_bars = fetch_yahoo_ticker(YF_MAP["DXY"], tf, bars)
                except Exception:
                    dxy_bars = []
                try:
                    _, us10y_bars = fetch_yahoo_ticker(YF_MAP["US10Y"], tf, bars)
                except Exception:
                    us10y_bars = []
            return MarketDataset(
                symbol=canon,
                broker_symbol=broker_sym,
                timeframe=tf,
                source="mt5",
                bars=gold_bars,
                dxy_bars=dxy_bars,
                us10y_bars=us10y_bars,
                note="Broker-exact prices from local MetaTrader 5 terminal.",
            )
        if src == "mt5":
            raise RuntimeError("MT5 source requested, but MetaTrader5 is unavailable or not logged in.")

    if src in ("auto", "yfinance"):
        ticker = YF_MAP.get(canon, symbol)
        used_source, gold_bars = fetch_yahoo_ticker(ticker, tf, bars)
        dxy_bars = []
        us10y_bars = []
        if include_macro:
            try:
                _, dxy_bars = fetch_yahoo_ticker(YF_MAP["DXY"], tf, bars)
            except Exception:
                dxy_bars = []
            try:
                _, us10y_bars = fetch_yahoo_ticker(YF_MAP["US10Y"], tf, bars)
            except Exception:
                us10y_bars = []
        note = "Yahoo Finance futures proxy (GC=F); quotes may be ~15 min delayed and omit broker spread."
        return MarketDataset(
            symbol=canon,
            broker_symbol=ticker,
            timeframe=tf,
            source=used_source,
            bars=gold_bars,
            dxy_bars=dxy_bars,
            us10y_bars=us10y_bars,
            note=note,
        )

    raise ValueError(f"Unsupported source '{source}'. Choose from auto, yfinance, mt5, csv, demo.")
