"""Self-contained dark/gold HTML dashboard generator (MT5-only live ticks, STALE alerts, USD/INR switcher)."""

from __future__ import annotations

import html
import json
from pathlib import Path

from .desk_html import DESK_CSS, DESK_HTML, DESK_JS
from .models import BacktestSummary, Bar, SignalResult


def _build_price_svg(
    bars: list[Bar],
    signal: SignalResult,
    markers: list[dict[str, str | float]],
    width: int = 920,
    height: int = 340,
) -> str:
    """Server-rendered fallback SVG candlestick chart (enhanced live in-browser via JS)."""
    view_bars = bars[-110:]
    if len(view_bars) < 2:
        return "<p>Insufficient bars for chart.</p>"

    pad_l, pad_r, pad_t, pad_b = 14, 108, 22, 28
    cw = width - pad_l - pad_r
    ch = height - pad_t - pad_b

    prices = [b.low for b in view_bars] + [b.high for b in view_bars]
    tp = signal.trade_plan
    for extra in (tp.stop_loss, tp.take_profit_1):
        if extra is not None:
            prices.append(extra)
    p_min = min(prices)
    p_max = max(prices)
    if p_max <= p_min:
        p_max = p_min + 1.0
    margin = (p_max - p_min) * 0.08
    p_min -= margin
    p_max += margin

    def x_pos(i: int) -> float:
        return pad_l + (i / (len(view_bars) - 1)) * cw

    def y_pos(p: float) -> float:
        return pad_t + (1.0 - (p - p_min) / (p_max - p_min)) * ch

    parts = [
        f'<svg id="signal-chart" viewBox="0 0 {width} {height}" class="chart-svg" role="img" aria-label="Gold live signal chart">'
    ]

    for step in range(5):
        val = p_min + (p_max - p_min) * step / 4.0
        yy = y_pos(val)
        parts.append(
            f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width - pad_r}" y2="{yy:.1f}" stroke="#232938" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{width - pad_r + 8}" y="{yy + 4:.1f}" fill="#8b95ad" font-size="10">{val:.1f}</text>'
        )

    bar_w = max(2.0, min(7.0, cw / len(view_bars) * 0.62))
    time_to_idx: dict[str, int] = {}
    for i, b in enumerate(view_bars):
        time_to_idx[b.time] = i
        xx = x_pos(i)
        color = "#22c55e" if b.close >= b.open else "#ef4444"
        yo = y_pos(b.open)
        yc = y_pos(b.close)
        yh = y_pos(b.high)
        yl = y_pos(b.low)
        parts.append(
            f'<line x1="{xx:.1f}" y1="{yh:.1f}" x2="{xx:.1f}" y2="{yl:.1f}" stroke="{color}" stroke-width="1.1"/>'
        )
        top = min(yo, yc)
        bh = max(1.5, abs(yc - yo))
        parts.append(
            f'<rect x="{xx - bar_w / 2:.1f}" y="{top:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" fill="{color}" rx="0.6"/>'
        )

    for label, val, color, dash in (
        ("TP1", tp.take_profit_1, "#22c55e", "5,4"),
        ("ENT", tp.entry, "#eab308", "3,3"),
        ("SL", tp.stop_loss, "#ef4444", "5,4"),
    ):
        if val is not None:
            yy = y_pos(val)
            parts.append(
                f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width - pad_r}" y2="{yy:.1f}" '
                f'stroke="{color}" stroke-width="1.2" stroke-dasharray="{dash}" opacity="0.88"/>'
            )
            parts.append(
                f'<rect x="{width - pad_r + 2:.1f}" y="{yy - 9:.1f}" width="102" height="18" rx="4" fill="#0b1220" stroke="{color}" stroke-width="0.9"/>'
            )
            parts.append(
                f'<text x="{width - pad_r + 7:.1f}" y="{yy + 4:.1f}" fill="{color}" font-size="10" font-weight="700">{label} {val:.1f}</text>'
            )

    for m in markers:
        t = str(m.get("time", ""))
        if t not in time_to_idx:
            continue
        i = time_to_idx[t]
        xx = x_pos(i)
        act = m.get("action")
        if act == "BUY":
            yy = y_pos(view_bars[i].low) + 12
            parts.append(
                f'<polygon points="{xx:.1f},{yy - 7:.1f} {xx - 5:.1f},{yy + 2:.1f} {xx + 5:.1f},{yy + 2:.1f}" fill="#22c55e"/>'
            )
        elif act == "SELL":
            yy = y_pos(view_bars[i].high) - 12
            parts.append(
                f'<polygon points="{xx:.1f},{yy + 7:.1f} {xx - 5:.1f},{yy - 2:.1f} {xx + 5:.1f},{yy - 2:.1f}" fill="#ef4444"/>'
            )

    for idx in (0, len(view_bars) // 2, len(view_bars) - 1):
        xx = x_pos(idx)
        lbl = view_bars[idx].time[5:16].replace("T", " ")
        anchor = "start" if idx == 0 else ("end" if idx == len(view_bars) - 1 else "middle")
        parts.append(
            f'<text x="{xx:.1f}" y="{height - 8}" fill="#8b95ad" font-size="10" text-anchor="{anchor}">{lbl}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


def _build_equity_svg(bt: BacktestSummary, width: int = 920, height: int = 210) -> str:
    pts = bt.equity_curve
    if len(pts) < 2:
        return "<p>Insufficient backtest history for equity curve.</p>"

    pad_l, pad_r, pad_t, pad_b = 14, 62, 16, 24
    cw = width - pad_l - pad_r
    ch = height - pad_t - pad_b

    vals = [float(p["equity"]) for p in pts] + [float(p["buy_hold"]) for p in pts]
    vmin = min(vals)
    vmax = max(vals)
    if vmax <= vmin:
        vmax = vmin + 1.0
    m = (vmax - vmin) * 0.08
    vmin -= m
    vmax += m

    def x_pos(i: int) -> float:
        return pad_l + (i / (len(pts) - 1)) * cw

    def y_pos(v: float) -> float:
        return pad_t + (1.0 - (v - vmin) / (vmax - vmin)) * ch

    eq_line = " ".join(f"{x_pos(i):.1f},{y_pos(float(p['equity'])):.1f}" for i, p in enumerate(pts))
    bh_line = " ".join(f"{x_pos(i):.1f},{y_pos(float(p['buy_hold'])):.1f}" for i, p in enumerate(pts))

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="chart-svg" role="img" aria-label="Equity curve">',
    ]
    for step in range(4):
        val = vmin + (vmax - vmin) * step / 3.0
        yy = y_pos(val)
        parts.append(
            f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width - pad_r}" y2="{yy:.1f}" stroke="#232938" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{width - pad_r + 6}" y="{yy + 4:.1f}" fill="#8b95ad" font-size="11">{val:.1f}</text>'
        )

    parts.append(
        f'<polyline fill="none" stroke="#64748b" stroke-width="1.8" stroke-dasharray="4,3" points="{bh_line}"/>'
    )
    parts.append(f'<polyline fill="none" stroke="#eab308" stroke-width="2.4" points="{eq_line}"/>')
    parts.append(
        f'<text x="{pad_l + 6}" y="{pad_t + 12}" fill="#eab308" font-size="11" font-weight="600">Strategy (base 100)</text>'
    )
    parts.append(
        f'<text x="{pad_l + 135}" y="{pad_t + 12}" fill="#94a3b8" font-size="11">Buy &amp; Hold (base 100)</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def _build_tradingview_section(timeframe: str) -> str:
    """Embed TradingView's free live XAUUSD chart widget + direct link to user's saved layout."""
    tf_map = {
        "M15": "15",
        "M30": "30",
        "H1": "60",
        "H4": "240",
        "D1": "D",
    }
    tv_interval = tf_map.get(timeframe.upper(), "240")
    return f"""
    <section class="panel tv-card">
      <div class="section-head" style="margin-bottom:10px;">
        <div>
          <h2 style="margin:0;">External Reference — TradingView Chart</h2>
          <div class="muted" style="margin-top:2px;">Your broker's MT5 feed on <strong>Live Desk</strong> is the primary trading price. TradingView is reference only.</div>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span class="badge badge-info">OANDA:XAUUSD</span>
          <a href="https://www.tradingview.com/chart/tmhe0OI3/?symbol=OANDA%3AXAUUSD" rel="noopener nofollow" target="_blank" class="btn-amber">Open Saved Layout ↗</a>
        </div>
      </div>
      <div id="tv-lazy-mount" data-interval="{tv_interval}" style="height:560px;width:100%;border-radius:10px;overflow:hidden;border:1px solid var(--border);background:#09090b;display:grid;place-items:center;">
        <div class="muted" style="text-align:center;padding:20px;">TradingView chart loads when this tab is opened (keeps Live Desk fast).</div>
      </div>
    </section>
    """


def _build_live_chart_script(
    bars: list[Bar],
    signal: SignalResult,
    markers: list[dict[str, str | float]],
) -> str:
    """Client-side live XAU spot feed + USD/INR currency switcher + position-size calculator."""
    view_bars = bars[-110:]
    tp = signal.trade_plan
    chart_payload = {
        "bars": [
            {
                "t": b.time,
                "o": round(b.open, 2),
                "h": round(b.high, 2),
                "l": round(b.low, 2),
                "c": round(b.close, 2),
            }
            for b in view_bars
        ],
        "markers": [
            {"t": str(m.get("time", "")), "a": str(m.get("action", "")), "o": str(m.get("outcome", "")), "r": m.get("r_multiple")}
            for m in markers
        ],
        "action": signal.action,
        "entry": tp.entry,
        "sl": tp.stop_loss,
        "tp1": tp.take_profit_1,
        "tp2": tp.take_profit_2,
        "slDist": tp.sl_distance,
        "atr": round(signal.atr, 2),
        "atrPct": signal.regime.atr_pct,
        "defaultBalanceUsd": tp.account_balance,
        "defaultRiskPct": tp.risk_pct if tp.risk_pct > 0 else round(1.0 * signal.regime.position_size_mult, 2),
        "engineClose": round(signal.price, 2),
        "brokerSymbol": signal.broker_symbol,
        "brokerName": signal.broker_name,
        "source": signal.source,
        "macroSource": signal.macro_source,
        "serverUtcOffset": signal.server_utc_offset_hours,
        "barTime": signal.bar_time,
        "generatedAt": signal.generated_at,
        "timeframe": signal.timeframe,
        "mtfStamp": signal.bar_time,
        "isStale": signal.is_stale,
        "staleReason": signal.stale_reason,
        "liveTick": signal.live_tick.to_dict() if signal.live_tick is not None else None,
    }
    safe_json = json.dumps(chart_payload).replace("</", "<\\/")
    return f"""
<script>
(() => {{
  const DATA = {safe_json};
  const SVG_NS = "http://www.w3.org/2000/svg";
  const W = 920, H = 340, PAD_L = 14, PAD_R = 108, PAD_T = 22, PAD_B = 28;
  const CW = W - PAD_L - PAD_R, CH = H - PAD_T - PAD_B;
  const GRAMS_PER_TROY_OZ = 31.1034768;

  const svg = document.getElementById("signal-chart");
  const tooltip = document.getElementById("chart-tooltip");
  const liveHero = document.getElementById("live-hero-price");
  const heroSub = document.getElementById("hero-price-sub");
  const liveStatus = document.getElementById("live-feed-status");
  const liveTracker = document.getElementById("live-trade-tracker");
  const basisNote = document.getElementById("live-basis-note");
  const dot = document.getElementById("live-dot");
  const staleBanner = document.getElementById("stale-banner");
  const staleText = document.getElementById("stale-reason-text");
  const liveBadge = document.getElementById("live-feed-badge");
  const tickStrip = document.getElementById("mt5-tick-strip");

  const btnUsd = document.getElementById("btn-curr-usd");
  const btnInr = document.getElementById("btn-curr-inr");
  const balInput = document.getElementById("calc-balance");
  const balLabel = document.getElementById("calc-balance-label");
  const riskInput = document.getElementById("calc-risk-pct");
  const fxInput = document.getElementById("calc-fx-rate");
  const fxBadge = document.getElementById("fx-rate-status");
  const planHeading = document.getElementById("risk-plan-heading");
  const planUnitNote = document.getElementById("plan-unit-note");

  let currency = "USD";
  let fxRate = null; // fetched live from open.er-api.com / frankfurter.app (no hardcoded fake rate)
  let fxSource = "loading";
  let lastTick = DATA.liveTick;
  let lastSpot = lastTick ? Number(lastTick.mid) : null;
  let prevSpot = null;
  let liveBar = null;
  let lastLiveOkMs = 0;
  let balanceUsd = Number(DATA.defaultBalanceUsd) || 10000;

  try {{
    const savedCur = localStorage.getItem("gold_engine_currency");
    if (savedCur === "INR" || savedCur === "USD") currency = savedCur;
    const savedBal = Number(localStorage.getItem("gold_engine_balance_usd"));
    if (Number.isFinite(savedBal) && savedBal > 0) balanceUsd = savedBal;
    const savedRisk = Number(localStorage.getItem("gold_engine_risk_pct"));
    if (Number.isFinite(savedRisk) && savedRisk > 0 && savedRisk <= 10 && riskInput) riskInput.value = String(savedRisk);
  }} catch {{}}

  function el(tag, attrs, text) {{
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs || {{}})) node.setAttribute(k, String(v));
    if (text !== undefined) node.textContent = text;
    return node;
  }}

  function mult() {{
    return (currency === "INR" && fxRate !== null) ? fxRate : 1;
  }}

  function fmtMoney(usdVal, decimals = 2) {{
    if (usdVal === null || usdVal === undefined || !Number.isFinite(usdVal)) return "—";
    if (currency === "INR") {{
      if (fxRate === null) return "FX unavailable";
      const v = usdVal * fxRate;
      return "₹" + v.toLocaleString("en-IN", {{ minimumFractionDigits: 0, maximumFractionDigits: 0 }});
    }}
    return "$" + usdVal.toLocaleString("en-US", {{ minimumFractionDigits: decimals, maximumFractionDigits: decimals }});
  }}

  function fmtSignedMoney(usdDelta) {{
    if (currency === "INR" && fxRate === null) return "FX unavailable";
    const sign = usdDelta >= 0 ? "+" : "-";
    return sign + fmtMoney(Math.abs(usdDelta), 2);
  }}

  function fmtAxis(usdVal) {{
    if (currency === "INR" && fxRate !== null) {{
      return "₹" + Math.round(usdVal * fxRate).toLocaleString("en-IN");
    }}
    return usdVal.toFixed(1);
  }}

  function fmtIST(iso) {{
    try {{
      const d = new Date(iso);
      return d.toLocaleString("en-IN", {{
        timeZone: "Asia/Kolkata",
        day: "2-digit", month: "short",
        hour: "2-digit", minute: "2-digit",
        hour12: false
      }});
    }} catch {{
      return iso.slice(5, 16).replace("T", " ");
    }}
  }}

  function setText(id, txt) {{
    const node = document.getElementById(id);
    if (node) node.textContent = txt;
  }}

  function updateCurrencyButtons() {{
    if (btnUsd && btnInr) {{
      btnUsd.classList.toggle("active", currency === "USD");
      btnInr.classList.toggle("active", currency === "INR");
    }}
    if (balLabel) balLabel.textContent = currency === "INR" ? "Account Balance (₹)" : "Account Balance ($)";
    if (balInput) {{
      if (currency === "INR") {{
        balInput.value = fxRate !== null ? String(Math.round(balanceUsd * fxRate)) : "";
        balInput.placeholder = fxRate !== null ? "" : "Waiting for live FX rate";
      }} else {{
        balInput.value = String(Number(balanceUsd.toFixed(2)));
        balInput.placeholder = "";
      }}
    }}
    if (planUnitNote) {{
      planUnitNote.textContent = currency === "INR"
        ? (fxRate !== null
            ? `Displayed in INR @ 1 USD = ₹${{fxRate.toFixed(2)}} (${{fxSource}}). Gold spot conversion is per troy oz (31.10g); lot size stays XAUUSD standard (100 oz).`
            : "Waiting for live USD→INR FX rate (or enter your rate manually above).")
        : "Displayed in USD ($). Toggle INR (₹) at the top to convert all prices and enter your rupee capital.";
    }}
  }}

  function updateAllNumbers() {{
    const curPrice = lastSpot !== null ? lastSpot : DATA.engineClose;
    if (heroSub) {{
      heroSub.textContent = DATA.source === "mt5"
        ? `Broker MT5 (${{DATA.brokerSymbol}}) · Closed Bar: ${{fmtMoney(DATA.engineClose)}}`
        : `${{DATA.source.toUpperCase()}} (${{DATA.brokerSymbol}}, delayed) · Closed Bar: ${{fmtMoney(DATA.engineClose)}}`;
    }}
    if (tickStrip) {{
      if (lastTick && Number.isFinite(Number(lastTick.bid))) {{
        tickStrip.textContent = `MT5 Bid: ${{fmtMoney(Number(lastTick.bid))}} · Ask: ${{fmtMoney(Number(lastTick.ask))}} · Spread: $${{Number(lastTick.spread).toFixed(2)}} · Tick: ${{fmtIST(lastTick.time_utc || lastTick.time)}} IST`;
      }} else {{
        tickStrip.textContent = DATA.source === "mt5"
          ? "No live MT5 tick available — run 'gold-engine serve' on your Windows PC with MT5 logged in."
          : "External reference mode (not MT5). No broker bid/ask spread available.";
      }}
    }}
    if (liveHero) {{
      const col = prevSpot === null ? "#f3f4f6" : (curPrice > prevSpot ? "#4ade80" : (curPrice < prevSpot ? "#f87171" : "#f3f4f6"));
      const arrow = prevSpot === null ? "" : (curPrice > prevSpot ? " ▲" : (curPrice < prevSpot ? " ▼" : ""));
      liveHero.style.color = col;
      liveHero.textContent = fmtMoney(curPrice) + arrow;
    }}
    if (basisNote) {{
      if (currency === "INR" && fxRate !== null) {{
        const per10gInr = (curPrice * fxRate) / GRAMS_PER_TROY_OZ * 10;
        basisNote.textContent = `≈ ₹${{Math.round(per10gInr).toLocaleString("en-IN")}} / 10g (excl. duty/GST)`;
      }} else {{
        basisNote.textContent = fxRate !== null ? `1 USD = ₹${{fxRate.toFixed(2)}} (${{fxSource}})` : "ADX {signal.regime.adx:.1f} · ER {signal.regime.efficiency_ratio:.2f}";
      }}
    }}

    // Risk plan & lot calculator
    const riskPctVal = Math.max(0.1, Math.min(10, Number(riskInput ? riskInput.value : DATA.defaultRiskPct) || DATA.defaultRiskPct));
    const riskUsd = balanceUsd * (riskPctVal / 100);
    if (planHeading) {{
      planHeading.textContent = `Illustrative Risk Plan (${{riskPctVal.toFixed(2)}}% = ${{fmtMoney(riskUsd)}} on ${{fmtMoney(balanceUsd, 0)}})`;
    }}
    setText("plan-entry", fmtMoney(DATA.entry));
    setText("plan-sl", fmtMoney(DATA.sl));
    setText("plan-tp1", fmtMoney(DATA.tp1));
    setText("plan-tp2", fmtMoney(DATA.tp2));
    setText("plan-atr", `${{fmtMoney(DATA.atr)}} (${{DATA.atrPct.toFixed(2)}}%)`);
    if (DATA.entry !== null && DATA.slDist) {{
      const rawLots = riskUsd / (DATA.slDist * 100);
      const lots = Math.max(0, Math.floor(rawLots * 100) / 100);
      setText("plan-lots", `${{lots.toFixed(2)}}`);
      const p1r = DATA.action === "BUY" ? DATA.entry + DATA.slDist : DATA.entry - DATA.slDist;
      setText("plan-1r-note", `Book 50% at 1R (${{fmtMoney(p1r)}}), move SL to breakeven, runner targets TP2 (3R).`);
    }} else {{
      setText("plan-lots", "0.00");
    }}

    // Live trade tracker
    if (liveTracker && lastSpot !== null && DATA.entry !== null && DATA.slDist) {{
      const move = DATA.action === "BUY" ? (lastSpot - DATA.entry) : (DATA.entry - lastSpot);
      const r = move / DATA.slDist;
      let status = "ACTIVE", scol = "#eab308";
      if (DATA.action === "BUY") {{
        if (lastSpot >= DATA.tp1) {{ status = "TP1 REACHED"; scol = "#4ade80"; }}
        else if (lastSpot <= DATA.sl) {{ status = "SL REACHED"; scol = "#f87171"; }}
      }} else if (DATA.action === "SELL") {{
        if (lastSpot <= DATA.tp1) {{ status = "TP1 REACHED"; scol = "#4ade80"; }}
        else if (lastSpot >= DATA.sl) {{ status = "SL REACHED"; scol = "#f87171"; }}
      }}
      liveTracker.innerHTML =
        `<span style="color:${{scol}};font-weight:700">${{status}}</span> · ` +
        `Live move vs Entry: <strong style="color:${{move >= 0 ? "#4ade80" : "#f87171"}}">${{fmtSignedMoney(move)}} (${{r >= 0 ? "+" : ""}}${{r.toFixed(2)}}R)</strong> · ` +
        `Dist to SL: <strong>${{fmtMoney(Math.abs(lastSpot - DATA.sl))}}</strong> · Dist to TP1: <strong>${{fmtMoney(Math.abs(DATA.tp1 - lastSpot))}}</strong>`;
    }}

    // Convert history log prices
    document.querySelectorAll(".hist-price").forEach((cell) => {{
      const u = Number(cell.getAttribute("data-usd"));
      if (Number.isFinite(u)) cell.textContent = fmtMoney(u);
    }});

    renderChart(-1);
  }}

  function renderChart(hoverIdx = -1) {{
    if (!svg || DATA.bars.length < 2) return;
    const bars = liveBar ? [...DATA.bars, liveBar] : DATA.bars;
    const prices = [];
    for (const b of bars) {{ prices.push(b.l, b.h); }}
    for (const extra of [DATA.sl, DATA.tp1, DATA.entry, lastSpot]) {{
      if (extra !== null && extra !== undefined && Math.abs(extra - DATA.engineClose) / DATA.engineClose < 0.08) {{
        prices.push(extra);
      }}
    }}
    let pMin = Math.min(...prices), pMax = Math.max(...prices);
    if (pMax <= pMin) pMax = pMin + 1;
    const m = (pMax - pMin) * 0.08;
    pMin -= m; pMax += m;

    const xPos = i => PAD_L + (i / (bars.length - 1)) * CW;
    const yPos = p => PAD_T + (1 - (p - pMin) / (pMax - pMin)) * CH;

    while (svg.firstChild) svg.removeChild(svg.firstChild);

    for (let s = 0; s <= 4; s++) {{
      const val = pMin + (pMax - pMin) * s / 4;
      const yy = yPos(val);
      svg.appendChild(el("line", {{ x1: PAD_L, y1: yy, x2: W - PAD_R, y2: yy, stroke: "#232938", "stroke-width": 1 }}));
      svg.appendChild(el("text", {{ x: W - PAD_R + 8, y: yy + 4, fill: "#64748b", "font-size": 10 }}, fmtAxis(val)));
    }}

    const barW = Math.max(2, Math.min(7, (CW / bars.length) * 0.62));
    const idxByTime = new Map();
    bars.forEach((b, i) => {{
      idxByTime.set(b.t, i);
      const isLiveCandle = liveBar && i === bars.length - 1;
      const xx = xPos(i);
      const col = b.c >= b.o ? "#22c55e" : "#ef4444";
      svg.appendChild(el("line", {{
        x1: xx, y1: yPos(b.h), x2: xx, y2: yPos(b.l),
        stroke: col, "stroke-width": isLiveCandle ? 1.5 : 1.1
      }}));
      const top = Math.min(yPos(b.o), yPos(b.c));
      const bh = Math.max(1.8, Math.abs(yPos(b.c) - yPos(b.o)));
      svg.appendChild(el("rect", {{
        x: xx - barW / 2, y: top, width: barW, height: bh,
        fill: col, rx: 0.7,
        stroke: isLiveCandle ? "#f8fafc" : "none",
        "stroke-width": isLiveCandle ? 0.8 : 0
      }}));
    }});

    for (const mk of DATA.markers) {{
      if (!idxByTime.has(mk.t)) continue;
      const i = idxByTime.get(mk.t);
      const xx = xPos(i);
      const b = bars[i];
      if (mk.a === "BUY") {{
        const yy = yPos(b.l) + 12;
        svg.appendChild(el("polygon", {{ points: `${{xx}},${{yy - 7}} ${{xx - 5}},${{yy + 2}} ${{xx + 5}},${{yy + 2}}`, fill: "#22c55e" }}));
      }} else if (mk.a === "SELL") {{
        const yy = yPos(b.h) - 12;
        svg.appendChild(el("polygon", {{ points: `${{xx}},${{yy + 7}} ${{xx - 5}},${{yy - 2}} ${{xx + 5}},${{yy - 2}}`, fill: "#ef4444" }}));
      }}
    }}

    const levels = [];
    for (const [label, val, color, dash, solidBg] of [
      ["TP1", DATA.tp1, "#22c55e", "5,4", false],
      ["ENT", DATA.entry, "#eab308", "3,3", false],
      ["SL", DATA.sl, "#ef4444", "5,4", false],
      ["LIVE", lastSpot, "#38bdf8", "2,2", true],
    ]) {{
      if (val === null || val === undefined || val < pMin || val > pMax) continue;
      levels.push({{ label, val, color, dash, solidBg, yy: yPos(val), pillY: yPos(val) }});
    }}
    levels.sort((a, b) => a.pillY - b.pillY);
    for (let i = 1; i < levels.length; i++) {{
      if (levels[i].pillY - levels[i - 1].pillY < 19) levels[i].pillY = levels[i - 1].pillY + 19;
    }}
    for (const lv of levels) {{
      svg.appendChild(el("line", {{
        x1: PAD_L, y1: lv.yy, x2: W - PAD_R, y2: lv.yy,
        stroke: lv.color, "stroke-width": lv.solidBg ? 1.5 : 1.15,
        "stroke-dasharray": lv.dash, opacity: lv.solidBg ? 0.95 : 0.85
      }}));
      svg.appendChild(el("rect", {{
        x: W - PAD_R + 2, y: lv.pillY - 9, width: 102, height: 18, rx: 4,
        fill: lv.solidBg ? "#0c4a6e" : "#0b1220",
        stroke: lv.color, "stroke-width": lv.solidBg ? 1.2 : 0.9
      }}));
      svg.appendChild(el("text", {{
        x: W - PAD_R + 6, y: lv.pillY + 4,
        fill: lv.solidBg ? "#7dd3fc" : lv.color,
        "font-size": 9.5, "font-weight": 700
      }}, `${{lv.label}} ${{fmtAxis(lv.val)}}`));
    }}

    if (hoverIdx >= 0 && hoverIdx < bars.length) {{
      const xx = xPos(hoverIdx);
      const b = bars[hoverIdx];
      svg.appendChild(el("line", {{
        x1: xx, y1: PAD_T, x2: xx, y2: H - PAD_B,
        stroke: "#94a3b8", "stroke-width": 0.9, "stroke-dasharray": "3,3", opacity: 0.7
      }}));
      svg.appendChild(el("circle", {{
        cx: xx, cy: yPos(b.c), r: 3.5, fill: "#f8fafc", stroke: "#0b0f19", "stroke-width": 1
      }}));
    }}

    for (const idx of [0, Math.floor(bars.length / 2), bars.length - 1]) {{
      const xx = xPos(idx);
      const anchor = idx === 0 ? "start" : (idx === bars.length - 1 ? "end" : "middle");
      const lbl = (liveBar && idx === bars.length - 1) ? "LIVE" : fmtIST(bars[idx].t);
      svg.appendChild(el("text", {{
        x: xx, y: H - 8,
        fill: lbl === "LIVE" ? "#38bdf8" : "#8b95ad",
        "font-size": 10, "font-weight": lbl === "LIVE" ? 700 : 400,
        "text-anchor": anchor
      }}, lbl));
    }}
  }}

  function bindControls() {{
    if (btnUsd) btnUsd.addEventListener("click", () => {{
      currency = "USD";
      try {{ localStorage.setItem("gold_engine_currency", "USD"); }} catch {{}}
      updateCurrencyButtons();
      updateAllNumbers();
    }});
    if (btnInr) btnInr.addEventListener("click", () => {{
      currency = "INR";
      try {{ localStorage.setItem("gold_engine_currency", "INR"); }} catch {{}}
      updateCurrencyButtons();
      updateAllNumbers();
    }});
    if (balInput) balInput.addEventListener("input", () => {{
      const v = Number(balInput.value);
      if (Number.isFinite(v) && v > 0) {{
        if (currency === "INR" && fxRate === null) return;
        balanceUsd = currency === "INR" ? (v / fxRate) : v;
        try {{ localStorage.setItem("gold_engine_balance_usd", String(balanceUsd)); }} catch {{}}
        updateAllNumbers();
      }}
    }});
    if (riskInput) riskInput.addEventListener("input", () => {{
      const v = Number(riskInput.value);
      if (Number.isFinite(v) && v > 0) {{
        try {{ localStorage.setItem("gold_engine_risk_pct", String(v)); }} catch {{}}
        updateAllNumbers();
      }}
    }});
    if (fxInput) fxInput.addEventListener("input", () => {{
      const v = Number(fxInput.value);
      if (Number.isFinite(v) && v > 10 && v < 500) {{
        fxRate = v;
        fxSource = "manual";
        if (fxBadge) fxBadge.textContent = `1 USD = ₹${{fxRate.toFixed(2)}} (manual)`;
        updateAllNumbers();
      }}
    }});
  }}

  function bindHover() {{
    if (!svg || !tooltip) return;
    svg.addEventListener("mousemove", (ev) => {{
      const bars = liveBar ? [...DATA.bars, liveBar] : DATA.bars;
      const rect = svg.getBoundingClientRect();
      const sx = ((ev.clientX - rect.left) / rect.width) * W;
      const frac = Math.max(0, Math.min(1, (sx - PAD_L) / CW));
      const idx = Math.round(frac * (bars.length - 1));
      const b = bars[idx];
      const isLive = liveBar && idx === bars.length - 1;
      const mk = DATA.markers.find(m => m.t === b.t);
      let extra = mk ? ` · <strong style="color:${{mk.a === "BUY" ? "#4ade80" : "#f87171"}}">${{mk.a}} (${{mk.o}}, ${{mk.r >= 0 ? "+" : ""}}${{mk.r}}R)</strong>` : "";
      tooltip.innerHTML = `${{isLive ? "<strong style='color:#38bdf8'>LIVE</strong>" : fmtIST(b.t)}} IST · O:${{fmtMoney(b.o)}} H:${{fmtMoney(b.h)}} L:${{fmtMoney(b.l)}} C:<strong>${{fmtMoney(b.c)}}</strong>${{extra}}`;
      renderChart(idx);
    }});
    svg.addEventListener("mouseleave", () => {{
      tooltip.textContent = "Hover any candle to inspect IST timestamp, OHLC, and signal markers.";
      renderChart(-1);
    }});
  }}

  async function fetchFxRate() {{
    const urls = [
      ["https://open.er-api.com/v6/latest/USD", "live FX"],
      ["https://api.frankfurter.app/latest?from=USD&to=INR", "live ECB FX"],
    ];
    for (const [url, label] of urls) {{
      try {{
        const res = await fetch(url, {{ cache: "no-store" }});
        if (!res.ok) continue;
        const j = await res.json();
        const r = Number(j && j.rates && j.rates.INR);
        if (Number.isFinite(r) && r > 40 && r < 250) {{
          fxRate = r;
          fxSource = label;
          if (fxInput) fxInput.value = r.toFixed(2);
          if (fxBadge) fxBadge.textContent = `1 USD = ₹${{r.toFixed(2)}} (${{label}})`;
          updateCurrencyButtons();
          updateAllNumbers();
          return;
        }}
      }} catch {{}}
    }}
    if (fxBadge) fxBadge.textContent = "FX unavailable — enter rate";
  }}

  function setStaleState(isStale, reason, label) {{
    if (staleBanner) staleBanner.style.display = isStale ? "block" : "none";
    if (staleText && reason) staleText.textContent = reason;
    if (liveBadge) {{
      liveBadge.className = isStale ? "badge badge-stale" : "badge badge-live";
    }}
    if (dot) dot.style.background = isStale ? "#ef4444" : "#22c55e";
    if (liveStatus && label) liveStatus.textContent = label;
  }}

  function evaluateClientStaleness() {{
    const now = Date.now();
    const barCloseMs = Date.parse(DATA.barTime) + (({{M15:900,M30:1800,H1:3600,H4:14400,D1:86400}}[DATA.timeframe] || 14400) * 1000);
    const barAgeHrs = Math.max(0, (now - barCloseMs) / 3600000);
    const maxHrs = Math.max((({{M15:0.25,M30:0.5,H1:1,H4:4,D1:24}}[DATA.timeframe] || 4) * 2 + 0.25), 0.75);
    const tickStale = lastLiveOkMs === 0 || (now - lastLiveOkMs) > 120000;
    if (DATA.isStale) {{
      setStaleState(true, DATA.staleReason || `STALE: Last closed bar is ${{barAgeHrs.toFixed(1)}}h old.`, `STALE · ${{barAgeHrs.toFixed(1)}}h old`);
    }} else if (barAgeHrs > maxHrs) {{
      setStaleState(true, `STALE: Last closed ${{DATA.timeframe}} bar is ${{barAgeHrs.toFixed(1)}}h old — MT5 or script has not updated.`, `STALE · ${{barAgeHrs.toFixed(1)}}h old`);
    }} else if (tickStale && window.location.protocol !== "file:") {{
      setStaleState(true, "STALE: Live MT5 /api/live feed unreachable — showing last closed snapshot only (no external gold price substituted).", "STALE · MT5 OFFLINE");
    }}
  }}

  async function pollMt5Live() {{
    // Only poll our OWN local MT5 /api/live endpoint — never substitute an external gold feed!
    if (window.location.protocol === "file:") {{
      setStaleState(true, "Snapshot opened directly as file:// — start 'gold-engine serve' on your PC for live MT5 ticks.", "SNAPSHOT (STATIC)");
      return;
    }}
    try {{
      const res = await fetch("/api/live", {{ cache: "no-store" }});
      const json = await res.json();
      if (!res.ok || json.error) throw new Error(json.error || `HTTP ${{res.status}}`);
      const p = Number(json.mid);
      if (!Number.isFinite(p) || p <= 100) throw new Error("Invalid MT5 tick price");
      prevSpot = lastSpot;
      lastSpot = p;
      lastTick = json;
      if (json.stale) {{
        setStaleState(true, `STALE: MT5 tick is ${{Number(json.age_seconds).toFixed(0)}}s old. Check MT5 terminal connection / market hours.`, `STALE · MT5 ${{Number(json.age_seconds).toFixed(0)}}s`);
      }} else {{
        lastLiveOkMs = Date.now();
        const ts = new Date().toLocaleTimeString("en-IN", {{ timeZone: "Asia/Kolkata", hour12: false }});
        setStaleState(false, "", `LIVE MT5 · ${{ts}} IST`);
      }}
      if (!liveBar) {{
        const lastC = DATA.bars[DATA.bars.length - 1].c;
        liveBar = {{ t: json.time_utc || new Date().toISOString(), o: lastC, h: Math.max(lastC, p), l: Math.min(lastC, p), c: p }};
      }} else {{
        liveBar.t = json.time_utc || new Date().toISOString();
        liveBar.c = p;
        liveBar.h = Math.max(liveBar.h, p);
        liveBar.l = Math.min(liveBar.l, p);
      }}
      updateAllNumbers();
    }} catch {{
      evaluateClientStaleness();
    }}
  }}

  bindControls();
  bindHover();
  updateCurrencyButtons();
  updateAllNumbers();
  fetchFxRate();
  pollMt5Live();
  setInterval(pollMt5Live, 2000);
  setInterval(evaluateClientStaleness, 5000);
  async function checkNewBar() {{
    if (window.location.protocol === "file:") return;
    try {{
      const res = await fetch("/api/state", {{ cache: "no-store" }});
      if (!res.ok) return;
      const st = await res.json();
      if (st && st.generated_at && st.generated_at !== DATA.generatedAt) {{
        window.location.reload();
      }}
    }} catch {{}}
  }}
  setInterval(checkNewBar, 20000);
}})();
</script>
"""


def _build_mtf_section(mtf_overview: list[dict[str, object]] | None) -> str:
    """Render compact H1 / H4 / D1 indicator bias + strict signal status strip."""
    if not mtf_overview:
        return ""
    cards = []
    for item in mtf_overview:
        tf = html.escape(str(item.get("timeframe", "")))
        bias = str(item.get("bias", "MIXED"))
        action = str(item.get("action", "NEUTRAL"))
        price = float(item.get("price", 0.0))
        ema50 = float(item.get("ema_50", 0.0)) if item.get("ema_50") is not None else None
        rsi_v = float(item.get("rsi", 50.0))
        adx_v = float(item.get("adx", 0.0))
        er_v = float(item.get("er", 0.0))
        bar_t = html.escape(str(item.get("bar_time", ""))[:16].replace("T", " "))
        reason = html.escape(str(item.get("reason", "")))
        bias_col = "#22c55e" if bias == "BULLISH" else ("#ef4444" if bias == "BEARISH" else "#eab308")
        act_col = "#22c55e" if action == "BUY" else ("#ef4444" if action == "SELL" else "#94a3b8")
        act_lbl = action if action in ("BUY", "SELL") else "WAIT (CHOP)"
        er_mark = "✓" if er_v >= 0.25 else "✗"
        adx_mark = "✓" if adx_v >= 22.0 else "✗"
        ema_txt = f"${ema50:.2f}" if ema50 is not None else "—"
        cards.append(
            f"""
            <div class="metric" style="border-top:3px solid {bias_col};gap:4px;">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <strong style="font-size:0.98rem;margin:0;">{tf}</strong>
                <span style="font-size:0.72rem;font-weight:700;color:{bias_col};">{html.escape(bias)} BIAS</span>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:baseline;">
                <span style="font-size:1.05rem;font-weight:800;color:{act_col};">{act_lbl}</span>
                <span class="muted">${price:.2f}</span>
              </div>
              <div class="muted" style="font-size:0.75rem;">EMA50 {ema_txt} · RSI {rsi_v:.1f} · ADX {adx_v:.1f}{adx_mark} · ER {er_v:.2f}{er_mark}</div>
              <div class="muted" style="font-size:0.71rem;">{bar_t} UTC · {reason}</div>
            </div>
            """
        )
    return f"""
    <section class="card">
      <div class="section-head">
        <h2>Multi-Timeframe Live Indicators (H1 / H4 / D1)</h2>
        <span class="muted">Bias = EMA12/26/50 stack · Entry = strict ER≥0.25 &amp; ADX≥22 (62.3% H4 win rate)</span>
      </div>
      <div class="grid-3">{''.join(cards)}</div>
    </section>
    """


def render_dashboard_html(
    bars: list[Bar],
    signal: SignalResult,
    backtest: BacktestSummary | None,
    markers: list[dict[str, str | float]],
    history_rows: list[dict[str, str]] | None = None,
    mtf_overview: list[dict[str, object]] | None = None,
) -> str:
    """Render a complete standalone HTML page for GitHub Pages."""
    action_color = {
        "BUY": "#22c55e",
        "SELL": "#ef4444",
        "NEUTRAL": "#eab308",
    }[signal.action]
    trend_comp = next((c for c in signal.components if c.name == "trend"), None)
    if trend_comp is not None:
        e12_v = trend_comp.metrics.get("ema_12")
        e26_v = trend_comp.metrics.get("ema_26")
        e50_v = trend_comp.metrics.get("ema_50")
        if e12_v is not None and e26_v is not None and e50_v is not None and e12_v > e26_v > e50_v:
            bias_label, bias_color, bias_arrow = "BULLISH BIAS", "#22c55e", "▲"
        elif e12_v is not None and e26_v is not None and e50_v is not None and e12_v < e26_v < e50_v:
            bias_label, bias_color, bias_arrow = "BEARISH BIAS", "#ef4444", "▼"
        else:
            bias_label, bias_color, bias_arrow = "MIXED BIAS", "#eab308", "◆"
    else:
        bias_label, bias_color, bias_arrow = "MIXED BIAS", "#eab308", "◆"
    entry_label = signal.action if signal.action in ("BUY", "SELL") else "WAIT · NO TRADE"
    entry_reason = html.escape(signal.reasons[0]) if signal.reasons else ""
    source_badge = (
        f'<span class="badge badge-live">MT5: {html.escape(signal.broker_symbol)}</span>'
        if signal.source == "mt5"
        else f'<span class="badge badge-warn">{html.escape(signal.source.upper())} (DELAYED — NOT MT5)</span>'
    )
    macro_badge = (
        '<span class="badge badge-live" title="DXY computed live from 6 MT5 FX pairs using official ICE formula">DXY: LIVE MT5</span>'
        '<span class="badge badge-warn" title="Broker MT5 has no spot US10Y yield symbol; US10Y uses delayed Yahoo">US10Y: DELAYED</span>'
        if signal.macro_source == "mt5_dxy_yahoo_us10y"
        else (
            '<span class="badge badge-warn">MACRO: DELAYED YAHOO</span>'
            if signal.macro_source == "yahoo_delayed"
            else (
                '<span class="badge badge-live">MACRO: MT5</span>'
                if signal.macro_source == "mt5"
                else '<span class="badge badge-info">MACRO: N/A</span>'
            )
        )
    )
    stale_display = "block" if signal.is_stale else "none"
    stale_msg = html.escape(signal.stale_reason) if signal.stale_reason else "Data feed stale — do not treat this snapshot as live."
    offset_label = (
        f"Server {signal.server_utc_offset_hours:+.2f}h → UTC"
        if signal.server_utc_offset_hours is not None
        else "UTC"
    )
    initial_tick_text = (
        f"MT5 Bid: ${signal.live_tick.bid:.2f} · Ask: ${signal.live_tick.ask:.2f} · Spread: ${signal.live_tick.spread:.2f}"
        if signal.live_tick is not None
        else "No live MT5 tick — start 'gold-engine serve' on Windows PC with MT5 logged in."
    )

    comp_rows = []
    for c in signal.components:
        pct = min(100, int(abs(c.score) * 100))
        color = "#22c55e" if c.score > 0 else ("#ef4444" if c.score < 0 else "#64748b")
        align = "margin-left:50%;" if c.score >= 0 else f"margin-left:{50 - pct / 2:.1f}%;"
        bar_w = f"{pct / 2:.1f}%"
        comp_rows.append(
            f"""
            <div class="comp-row">
              <div class="comp-meta">
                <strong>{html.escape(c.name.replace('_', ' ').title())}</strong>
                <span class="muted">w={c.weight * 100:.0f}% · {c.score:+.2f}</span>
              </div>
              <div class="comp-track"><div class="comp-fill" style="width:{bar_w};{align}background:{color};"></div></div>
              <div class="comp-desc muted">{html.escape(c.summary)}</div>
            </div>
            """
        )

    reasons_html = "".join(f"<li>{html.escape(r)}</li>" for r in signal.reasons)
    warnings_html = "".join(f"<li>{html.escape(w)}</li>" for w in signal.warnings)

    tp = signal.trade_plan
    plan_cells = [
        ("Entry", "plan-entry", f"${tp.entry:.2f}" if tp.entry is not None else "—"),
        ("Stop Loss", "plan-sl", f"${tp.stop_loss:.2f}" if tp.stop_loss is not None else "—"),
        ("Take Profit 1 (2R)", "plan-tp1", f"${tp.take_profit_1:.2f}" if tp.take_profit_1 is not None else "—"),
        ("Take Profit 2 (3R)", "plan-tp2", f"${tp.take_profit_2:.2f}" if tp.take_profit_2 is not None else "—"),
        ("Suggested Lots", "plan-lots", f"{tp.suggested_lots:.2f}" if tp.suggested_lots is not None else "0.00"),
        ("ATR (14)", "plan-atr", f"${signal.atr:.2f} ({signal.regime.atr_pct:.2f}%)"),
    ]
    plan_html = "".join(
        f'<div class="metric"><span class="muted">{label}</span><strong id="{cid}">{val}</strong></div>'
        for label, cid, val in plan_cells
    )

    tv_section = _build_tradingview_section(signal.timeframe)
    live_script = _build_live_chart_script(bars, signal, markers)
    mtf_section = _build_mtf_section(mtf_overview)

    if backtest is not None:
        pf_text = f"{backtest.profit_factor:.2f}" if backtest.profit_factor is not None else "N/A"
        hit_text = (
            f"{backtest.directional_hit_rate_pct:.1f}%"
            if backtest.directional_hit_rate_pct is not None
            else "N/A"
        )
        brier_text = f"{backtest.ml_brier_score:.4f}" if backtest.ml_brier_score is not None else "N/A"
        eq_svg = _build_equity_svg(backtest)
        bt_section = f"""
        <section class="card">
          <div class="section-head">
            <h2>Walk-Forward Out-of-Sample Backtest</h2>
            <span class="muted">{backtest.bars_evaluated} bars · spread/slippage ${backtest.spread_slippage_usd:.2f}</span>
          </div>
          <div class="grid-4">
            <div class="metric"><span class="muted">Strategy Return</span><strong>{backtest.total_return_pct:+.2f}%</strong></div>
            <div class="metric"><span class="muted">Buy &amp; Hold</span><strong>{backtest.buy_and_hold_return_pct:+.2f}%</strong></div>
            <div class="metric"><span class="muted">Win Rate ({backtest.total_trades} trades)</span><strong>{backtest.win_rate_pct:.1f}%</strong></div>
            <div class="metric"><span class="muted">Profit Factor</span><strong>{pf_text}</strong></div>
            <div class="metric"><span class="muted">Max Drawdown</span><strong>{backtest.max_drawdown_pct:.2f}%</strong></div>
            <div class="metric"><span class="muted">Avg R / Trade</span><strong>{backtest.avg_r_multiple:+.2f}R</strong></div>
            <div class="metric"><span class="muted">Directional Hit ({backtest.horizon_bars}b)</span><strong>{hit_text}</strong></div>
            <div class="metric"><span class="muted">ML Brier Score</span><strong>{brier_text}</strong></div>
          </div>
          {eq_svg}
        </section>
        """
    else:
        bt_section = ""

    hist_rows_html = ""
    if history_rows:
        trs = []
        for row in reversed(history_rows[-12:]):
            act = row.get("action", "NEUTRAL")
            col = "#22c55e" if act == "BUY" else ("#ef4444" if act == "SELL" else "#eab308")
            raw_p = row.get("price", "")
            trs.append(
                f"<tr><td>{html.escape(row.get('bar_time', '')[:16].replace('T', ' '))}</td>"
                f"<td style='color:{col};font-weight:700'>{html.escape(act)}</td>"
                f"<td class='hist-price' data-usd='{html.escape(raw_p)}'>${html.escape(raw_p)}</td>"
                f"<td>{html.escape(row.get('raw_score', ''))}</td>"
                f"<td>{html.escape(row.get('confidence', ''))}</td>"
                f"<td>{html.escape(row.get('regime', ''))}</td>"
                f"<td>{html.escape(row.get('source', ''))}</td></tr>"
            )
        hist_rows_html = f"""
        <section class="card">
          <h2>Recent Signal Log</h2>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Bar Time (UTC)</th><th>Signal</th><th>Price</th><th>Score</th><th>Conf</th><th>Regime</th><th>Source</th></tr></thead>
              <tbody>{''.join(trs)}</tbody>
            </table>
          </div>
        </section>
        """

    ml_txt = f"{signal.ml_prob_up * 100:.1f}%" if signal.ml_prob_up is not None else "Warming up"
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <title>GOLD TERMINAL — Gold (XAUUSD) MT5 Signal Engine</title>
  <style>
    :root {{
      --bg: #09090b;
      --card: #111114;
      --surface: #0c0c0f;
      --elev: #18181b;
      --border: #27272a;
      --border-strong: #3f3f46;
      --text: #f4f4f5;
      --muted: #a1a1aa;
      --amber: #f59e0b;
      --amber-soft: rgba(245, 158, 11, 0.14);
      --green: #10b981;
      --red: #f43f5e;
      --cyan: #0ea5e9;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
      background:
        radial-gradient(ellipse 70% 28% at 50% -6%, rgba(245, 158, 11, 0.08), transparent 70%),
        var(--bg);
      color: var(--text);
      line-height: 1.48;
      min-height: 100vh;
      font-variant-numeric: tabular-nums;
      -webkit-font-smoothing: antialiased;
    }}
    /* App shell */
    .shell {{ max-width: 1340px; margin: 0 auto; padding: 12px 16px 40px; }}
    header.appbar {{
      position: sticky; top: 0; z-index: 60;
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px;
      padding: 10px 14px; margin-bottom: 10px;
      background: rgba(9, 9, 11, 0.90);
      backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
      border: 1px solid var(--border); border-radius: 12px;
    }}
    .brand {{ display: flex; align-items: center; gap: 10px; }}
    .brand-mark {{
      width: 32px; height: 32px; border-radius: 8px; flex-shrink: 0;
      display: grid; place-items: center;
      background: linear-gradient(135deg, #fbbf24 0%, #d97706 100%);
      color: #09090b; font-weight: 900; font-size: 0.78rem; letter-spacing: -0.04em;
      box-shadow: 0 2px 12px rgba(245, 158, 11, 0.35);
    }}
    .brand-title {{ font-size: 1.02rem; font-weight: 800; letter-spacing: -0.02em; color: #fafafa; margin: 0; line-height: 1.1; }}
    .brand-sub {{ font-size: 0.71rem; color: #71717a; margin-top: 1px; }}
    .app-nav {{
      display: inline-flex; flex-wrap: wrap; gap: 3px; padding: 3px;
      background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
    }}
    .nav-tab {{
      border: 0; background: transparent; color: #a1a1aa; font-size: 0.78rem; font-weight: 600;
      padding: 6px 13px; border-radius: 7px; cursor: pointer; transition: all 0.14s ease;
      white-space: nowrap;
    }}
    .nav-tab:hover {{ color: #fafafa; background: rgba(255,255,255,0.04); }}
    .nav-tab.active {{ background: #fafafa; color: #09090b; font-weight: 700; }}
    .tab-pane {{ display: none; }}
    .tab-pane.active {{ display: block; animation: paneIn 0.28s cubic-bezier(0.22, 1, 0.36, 1) both; }}
    @keyframes paneIn {{
      from {{ opacity: 0; transform: translateY(8px); }}
      to {{ opacity: 1; transform: translateY(0); }}
    }}
    @keyframes cardRise {{
      from {{ opacity: 0; transform: translateY(10px) scale(0.992); }}
      to {{ opacity: 1; transform: translateY(0) scale(1); }}
    }}
    @keyframes flashUp {{
      0% {{ text-shadow: 0 0 18px rgba(16,185,129,0.9); color: #34d399; transform: scale(1.03); }}
      100% {{ text-shadow: none; transform: scale(1); }}
    }}
    @keyframes flashDown {{
      0% {{ text-shadow: 0 0 18px rgba(244,63,94,0.9); color: #fb7185; transform: scale(1.03); }}
      100% {{ text-shadow: none; transform: scale(1); }}
    }}
    @keyframes shimmer {{
      0% {{ transform: translateX(-100%); }}
      100% {{ transform: translateX(220%); }}
    }}
    @keyframes brandGlow {{
      0%, 100% {{ box-shadow: 0 2px 12px rgba(245, 158, 11, 0.32); }}
      50% {{ box-shadow: 0 2px 22px rgba(245, 158, 11, 0.58); }}
    }}
    .tick-up {{ animation: flashUp 0.55s cubic-bezier(0.22, 1, 0.36, 1); }}
    .tick-dn {{ animation: flashDown 0.55s cubic-bezier(0.22, 1, 0.36, 1); }}
    .brand-mark {{ animation: brandGlow 3.6s ease-in-out infinite; }}
    .nav-tab:active, .curr-btn:active, .btn-amber:active {{ transform: scale(0.96); }}
    .btn-amber {{ transition: transform 0.14s ease, background 0.14s ease, box-shadow 0.18s ease; }}
    .btn-amber:hover {{ transform: translateY(-1px); box-shadow: 0 4px 14px rgba(245,158,11,0.35); }}
    .card, .panel {{
      animation: cardRise 0.42s cubic-bezier(0.22, 1, 0.36, 1) both;
      transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }}
    .card:hover, .panel:hover {{ border-color: #3f3f46; }}
    .metric {{ transition: transform 0.16s ease, border-color 0.18s ease, background 0.18s ease; }}
    .metric:hover {{ transform: translateY(-2px); border-color: #3f3f46; background: #141418; }}
    .comp-fill {{ transition: width 0.55s cubic-bezier(0.22, 1, 0.36, 1); }}
    @media (prefers-reduced-motion: reduce) {{
      *, *::before, *::after {{ animation: none !important; transition: none !important; }}
    }}
    .bar-right {{ display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }}
    h2 {{ margin: 0 0 8px; font-size: 0.96rem; font-weight: 700; letter-spacing: -0.01em; color: #fafafa; }}
    .badge {{
      display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; border-radius: 6px;
      font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; white-space: nowrap;
    }}
    .badge-live {{ background: rgba(16,185,129,0.14); color: #34d399; border: 1px solid rgba(16,185,129,0.35); }}
    .badge-warn {{ background: rgba(245,158,11,0.14); color: #fbbf24; border: 1px solid rgba(245,158,11,0.35); }}
    .badge-stale {{ background: rgba(244,63,94,0.16); color: #fb7185; border: 1px solid rgba(244,63,94,0.45); }}
    .badge-info {{ background: var(--elev); color: #d4d4d8; border: 1px solid var(--border); }}
    .btn-amber {{
      display: inline-flex; align-items: center; gap: 5px; padding: 6px 12px; border-radius: 8px;
      background: var(--amber); color: #09090b; font-size: 0.76rem; font-weight: 800; text-decoration: none;
    }}
    .btn-amber:hover {{ background: #fbbf24; }}
    .stale-banner {{
      background: rgba(136,19,55,0.45); border: 1px solid rgba(244,63,94,0.65); color: #fecdd3;
      border-radius: 10px; padding: 10px 14px; margin-bottom: 12px; font-weight: 600; font-size: 0.84rem;
    }}
    .ist-clock {{
      display: inline-flex; flex-direction: column; align-items: flex-end; justify-content: center;
      padding: 4px 10px; border-radius: 8px;
      background: #0c0c0f; border: 1px solid #27272a;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      line-height: 1.1; min-width: 118px;
      box-shadow: inset 0 1px 0 rgba(255,255,255,0.04);
    }}
    .ist-time {{
      font-size: 0.92rem; font-weight: 800; color: #fbbf24; letter-spacing: 0.06em;
      font-variant-numeric: tabular-nums;
      text-shadow: 0 0 10px rgba(245, 158, 11, 0.35);
    }}
    .ist-date {{
      font-size: 0.58rem; font-weight: 700; color: #a1a1aa; letter-spacing: 0.06em;
      text-transform: uppercase; margin-top: 2px;
    }}
    .curr-toggle {{
      display: inline-flex; background: var(--surface); border: 1px solid var(--border);
      border-radius: 8px; padding: 2px;
    }}
    .curr-btn {{
      border: 0; background: transparent; color: #a1a1aa; font-size: 0.71rem; font-weight: 700;
      padding: 4px 9px; border-radius: 6px; cursor: pointer;
    }}
    .curr-btn.active {{ background: var(--amber); color: #09090b; }}
    .pulse-dot {{
      width: 6px; height: 6px; border-radius: 50%; background: #38bdf8;
      animation: pulse 1.8s infinite;
    }}
    @keyframes pulse {{
      0% {{ box-shadow: 0 0 0 0 rgba(16,185,129,0.65); }}
      70% {{ box-shadow: 0 0 0 5px rgba(16,185,129,0); }}
      100% {{ box-shadow: 0 0 0 0 rgba(16,185,129,0); }}
    }}
    /* Panels & cards */
    .card, .panel {{
      background: var(--card); border: 1px solid var(--border); border-radius: 12px;
      padding: 15px 17px; margin-bottom: 12px;
    }}
    .hero {{
      padding: 0; overflow: hidden;
      border-left: 3px solid {action_color};
      background: linear-gradient(90deg, rgba(24,24,27,0.96) 0%, #111114 55%);
    }}
    .hero-main {{
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 14px;
      padding: 14px 18px;
    }}
    .hero-foot {{
      padding: 7px 18px; background: var(--surface); border-top: 1px solid var(--border);
      font-size: 0.75rem; display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px;
    }}
    .meta-chips {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }}
    .meta-chip {{
      font-size: 0.71rem; padding: 2px 8px; border-radius: 5px;
      background: var(--elev); border: 1px solid var(--border); color: #d4d4d8;
    }}
    .signal-word {{ font-size: 1.7rem; font-weight: 800; color: {action_color}; line-height: 1.05; letter-spacing: -0.025em; }}
    .calc-bar {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 10px;
      margin: 10px 0 12px; padding: 12px; border-radius: 10px; background: var(--surface); border: 1px solid var(--border);
    }}
    .calc-field {{ display: flex; flex-direction: column; gap: 4px; }}
    .calc-field label {{ color: #a1a1aa; font-size: 0.69rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; }}
    .calc-field input {{
      background: var(--elev); color: #fafafa; border: 1px solid var(--border-strong); border-radius: 7px;
      padding: 8px 10px; font-size: 0.9rem; font-weight: 700; outline: none;
    }}
    .calc-field input:focus {{ border-color: var(--amber); }}
    .grid-3 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 9px; margin-top: 10px; }}
    .grid-4 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 9px; margin-bottom: 12px; }}
    .two-col {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 12px; }}
    .metric {{
      background: var(--surface); border: 1px solid var(--border); border-radius: 9px;
      padding: 10px 12px; display: flex; flex-direction: column;
    }}
    .metric strong {{ font-size: 1.02rem; margin-top: 2px; color: #fafafa; }}
    .muted {{ color: var(--muted); font-size: 0.79rem; }}
    .chart-svg {{ width: 100%; height: auto; display: block; margin-top: 8px; background: var(--surface); border-radius: 9px; border: 1px solid var(--border); }}
    .comp-row {{ margin-bottom: 11px; }}
    .comp-meta {{ display: flex; justify-content: space-between; font-size: 0.8rem; margin-bottom: 4px; }}
    .comp-track {{ height: 6px; background: #27272a; border-radius: 99px; overflow: hidden; }}
    .comp-fill {{ height: 100%; border-radius: 99px; }}
    .comp-desc {{ font-size: 0.73rem; margin-top: 2px; color: #a1a1aa; }}
    .section-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; }}
    ul {{ margin: 6px 0 0; padding-left: 18px; font-size: 0.83rem; color: #d4d4d8; }}
    li {{ margin-bottom: 5px; }}
    .table-wrap {{ overflow-x: auto; border: 1px solid var(--border); border-radius: 9px; background: var(--surface); }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.79rem; }}
    th, td {{ padding: 8px 11px; border-bottom: 1px solid #1f1f23; text-align: left; white-space: nowrap; }}
    th {{ color: #a1a1aa; font-weight: 700; font-size: 0.69rem; text-transform: uppercase; letter-spacing: 0.06em; background: var(--elev); }}
    tbody tr:hover {{ background: rgba(255,255,255,0.03); }}
    tbody tr:last-child td {{ border-bottom: 0; }}
    .live-strip {{
      margin-top: 10px; padding: 8px 12px; border-radius: 8px;
      background: var(--surface); border: 1px solid var(--border); font-size: 0.77rem;
      display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px;
    }}
    {DESK_CSS}
    footer {{
      color: #71717a; font-size: 0.72rem; text-align: center; margin-top: 18px;
      padding: 12px; border-top: 1px solid var(--border); line-height: 1.55;
    }}
  </style>
</head>
<body>
  <div class="shell">
    <header class="appbar">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">Au</div>
        <div>
          <div class="brand-title">GOLD TERMINAL</div>
          <div class="brand-sub">{html.escape(signal.broker_symbol)} · {html.escape(signal.timeframe)} · {html.escape(offset_label)}</div>
        </div>
      </div>

      <nav class="app-nav" role="tablist" aria-label="Terminal workspace views">
        <button type="button" class="nav-tab active" role="tab" aria-selected="true" data-tab="desk">Live Desk</button>
        <button type="button" class="nav-tab" role="tab" aria-selected="false" data-tab="analysis">Analysis &amp; Risk</button>
        <button type="button" class="nav-tab" role="tab" aria-selected="false" data-tab="backtest">Backtest &amp; Log</button>
        <button type="button" class="nav-tab" role="tab" aria-selected="false" data-tab="tv">TradingView</button>
      </nav>

      <div class="bar-right">
        <div id="ist-digital-clock" class="ist-clock" aria-label="Indian Standard Time digital clock">
          <div id="ist-clock-time" class="ist-time">--:--:-- --</div>
          <div id="ist-clock-date" class="ist-date">IST · ---</div>
        </div>
        <div class="curr-toggle" role="group" aria-label="Currency selector">
          <button id="btn-curr-usd" type="button" class="curr-btn active">USD</button>
          <button id="btn-curr-inr" type="button" class="curr-btn">INR</button>
        </div>
        <span id="live-feed-badge" class="badge {'badge-stale' if signal.is_stale else 'badge-info'}"><span id="live-dot" class="pulse-dot"></span><span id="live-feed-status">{'STALE' if signal.is_stale else 'MT5...'}</span></span>
        {source_badge}
        {macro_badge}
        <span class="badge badge-info">{html.escape(signal.regime.regime.upper())}</span>
      </div>
    </header>

    <div id="stale-banner" class="stale-banner" style="display:{stale_display};">
      ⚠️ <span id="stale-reason-text">{stale_msg}</span>
    </div>

    <div id="pane-desk" class="tab-pane active" role="tabpanel">
      {DESK_HTML}
      <section class="card hero">
        <div class="hero-main">
          <div>
            <div class="muted" style="font-size:0.68rem;text-transform:uppercase;letter-spacing:0.08em;font-weight:700;">Swing Engine Bias &amp; Entry Gate ({html.escape(signal.timeframe)})</div>
            <div style="display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:4px 0;">
              <span class="signal-word" style="color:{bias_color};">{bias_label} {bias_arrow}</span>
              <span style="padding:4px 10px;border-radius:6px;font-size:0.75rem;font-weight:800;letter-spacing:0.04em;border:1px solid {action_color};color:{action_color};background:#09090b;">ENTRY: {entry_label}</span>
            </div>
            <div class="meta-chips">
              <span class="meta-chip">Grade: <strong>{signal.grade}</strong></span>
              <span class="meta-chip">Score: <strong>{signal.raw_score:+.3f}</strong></span>
              <span class="meta-chip">Conf: <strong>{signal.confidence * 100:.0f}%</strong></span>
              <span class="meta-chip">ML P(up): <strong>{ml_txt}</strong></span>
              <span class="meta-chip">{entry_reason}</span>
            </div>
          </div>
          <div style="text-align:right;min-width:190px;">
            <div id="hero-price-sub" class="muted" style="font-size:0.72rem;">{html.escape(signal.source.upper())} ({html.escape(signal.broker_symbol)}) · Closed Bar: ${signal.price:.2f}</div>
            <div id="live-hero-price" style="font-size:2.05rem;font-weight:800;letter-spacing:-0.03em;line-height:1.15;transition:color 0.25s">${signal.price:.2f}</div>
            <div id="live-basis-note" class="muted" style="font-size:0.73rem;">ADX {signal.regime.adx:.1f} · ER {signal.regime.efficiency_ratio:.2f}</div>
          </div>
        </div>
        <div id="mt5-tick-strip" class="hero-foot muted">{html.escape(initial_tick_text)}</div>
      </section>
    </div>

    <div id="pane-analysis" class="tab-pane" role="tabpanel">
      {mtf_section}

      <section class="card">
        <div class="section-head">
          <h2 id="risk-plan-heading">Illustrative Risk Plan ({tp.risk_pct:.2f}% risk on ${tp.account_balance:,.0f})</h2>
          <span id="fx-rate-status" class="badge badge-info">FX loading...</span>
        </div>
        <div class="calc-bar">
          <div class="calc-field">
            <label id="calc-balance-label" for="calc-balance">Account Balance ($)</label>
            <input id="calc-balance" type="number" min="1" step="any" value="{tp.account_balance:.0f}"/>
          </div>
          <div class="calc-field">
            <label for="calc-risk-pct">Risk per Trade (%)</label>
            <input id="calc-risk-pct" type="number" min="0.1" max="10" step="0.1" value="{tp.risk_pct if tp.risk_pct > 0 else round(1.0 * signal.regime.position_size_mult, 2):.2f}"/>
          </div>
          <div class="calc-field">
            <label for="calc-fx-rate">USD → INR Rate (live / editable)</label>
            <input id="calc-fx-rate" type="number" min="40" max="250" step="0.01" placeholder="Live FX..."/>
          </div>
        </div>
        <div id="plan-unit-note" class="muted">Displayed in USD ($). Toggle INR (₹) at the top to convert all prices and enter your rupee capital.</div>
        <div class="grid-3">{plan_html}</div>
        <div id="live-trade-tracker" class="live-strip muted">Waiting for live spot tick to calculate distance to SL / TP1...</div>
        <p id="plan-1r-note" class="muted" style="margin:8px 0 0"><strong>Management:</strong> Book 50% at 1R, move SL to breakeven, let runner target TP2 (3R).</p>
        <p class="muted" style="margin:4px 0 0"><strong>Invalidation:</strong> {html.escape(tp.invalidation)}</p>
      </section>

      <div class="two-col">
        <section class="card">
          <h2>Ensemble Component Breakdown</h2>
          {''.join(comp_rows)}
        </section>
        <section class="card">
          <h2>Key Drivers</h2>
          <ul>{reasons_html}</ul>
          <h2 style="margin-top:16px">Risk Gates &amp; Warnings</h2>
          <ul>{warnings_html}</ul>
        </section>
      </div>
    </div>

    <div id="pane-backtest" class="tab-pane" role="tabpanel">
      {bt_section}
      {hist_rows_html}
    </div>

    <div id="pane-tv" class="tab-pane" role="tabpanel">
      {tv_section}
    </div>

    <footer>
      Primary price &amp; closed candles come strictly from your broker's <strong>MetaTrader 5</strong> terminal via local <code>/api/live</code> (no silent Yahoo or third-party spot substitution). DXY/US10Y fall back to Yahoo Finance only if missing in MT5 and are labelled <strong>delayed</strong>. FX display uses <code>open.er-api.com</code>. Closed Bar: {html.escape(signal.bar_time[:16].replace('T', ' '))} UTC · Updated {html.escape(signal.generated_at[:19].replace('T', ' '))} UTC. Educational research only — not financial advice.
    </footer>
  </div>
  {live_script}
  {DESK_JS}
  <script>
  (() => {{
    const tabs = document.querySelectorAll(".nav-tab[data-tab]");
    const panes = {{
      desk: document.getElementById("pane-desk"),
      analysis: document.getElementById("pane-analysis"),
      backtest: document.getElementById("pane-backtest"),
      tv: document.getElementById("pane-tv"),
    }};
    let tvMounted = false;
    function mountTvIfNeeded() {{
      if (tvMounted) return;
      const host = document.getElementById("tv-lazy-mount");
      if (!host) return;
      tvMounted = true;
      const interval = host.getAttribute("data-interval") || "240";
      host.style.display = "block";
      host.innerHTML = '<div class="tradingview-widget-container" style="height:100%;width:100%;"><div class="tradingview-widget-container__widget" style="height:calc(100% - 22px);width:100%;"></div><div class="muted" style="font-size:0.7rem;text-align:right;padding:2px 8px;"><a href="https://www.tradingview.com/symbols/XAUUSD/" rel="noopener nofollow" target="_blank" style="color:#a1a1aa;text-decoration:none;">XAUUSD by TradingView</a></div></div>';
      const sc = document.createElement("script");
      sc.type = "text/javascript";
      sc.src = "https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js";
      sc.async = true;
      sc.textContent = JSON.stringify({{
        autosize: true, symbol: "OANDA:XAUUSD", interval,
        timezone: "Asia/Kolkata", theme: "dark", style: "1", locale: "en",
        backgroundColor: "rgba(9, 9, 11, 1)", gridColor: "rgba(39, 39, 42, 0.7)",
        allow_symbol_change: true, calendar: false, support_host: "https://www.tradingview.com"
      }});
      host.querySelector(".tradingview-widget-container").appendChild(sc);
    }}
    function activate(key) {{
      if (!panes[key]) key = "desk";
      tabs.forEach(t => {{
        const on = t.getAttribute("data-tab") === key;
        t.classList.toggle("active", on);
        t.setAttribute("aria-selected", String(on));
      }});
      Object.entries(panes).forEach(([k, el]) => {{ if (el) el.classList.toggle("active", k === key); }});
      if (key === "tv") mountTvIfNeeded();
      if (panes[key]) {{
        panes[key].querySelectorAll(".card, .panel, .sig-card").forEach((el, idx) => {{
          el.style.animation = "none";
          void el.offsetWidth;
          el.style.animation = "";
          el.style.animationDelay = `${{Math.min(idx * 45, 220)}}ms`;
        }});
      }}
      try {{ localStorage.setItem("gold_terminal_tab", key); }} catch {{}}
    }}
    tabs.forEach(t => t.addEventListener("click", () => activate(t.getAttribute("data-tab"))));
    let startTab = "desk";
    try {{ const s = localStorage.getItem("gold_terminal_tab"); if (s && panes[s]) startTab = s; }} catch {{}}
    activate(startTab);

    function updateIstClock() {{
      const tEl = document.getElementById("ist-clock-time");
      const dEl = document.getElementById("ist-clock-date");
      if (!tEl || !dEl) return;
      const now = new Date();
      tEl.textContent = now.toLocaleTimeString("en-IN", {{
        timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true
      }}).toUpperCase();
      const dateStr = now.toLocaleDateString("en-IN", {{
        timeZone: "Asia/Kolkata", weekday: "short", day: "2-digit", month: "short"
      }});
      dEl.textContent = `IST · ${{dateStr}}`;
    }}
    updateIstClock();
    setInterval(updateIstClock, 1000);
  }})();
  </script>
</body>
</html>
"""


def write_dashboard(
    output_path: str | Path,
    bars: list[Bar],
    signal: SignalResult,
    backtest: BacktestSummary | None,
    markers: list[dict[str, str | float]],
    history_rows: list[dict[str, str]] | None = None,
    mtf_overview: list[dict[str, object]] | None = None,
) -> Path:
    p = Path(output_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        render_dashboard_html(bars, signal, backtest, markers, history_rows, mtf_overview=mtf_overview),
        encoding="utf-8",
    )
    return p
