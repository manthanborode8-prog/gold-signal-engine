"""Self-contained dark/gold HTML dashboard generator for GitHub Pages with live spot XAU updates."""

from __future__ import annotations

import html
import json
from pathlib import Path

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

    pad_l, pad_r, pad_t, pad_b = 14, 96, 22, 28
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
            f'<text x="{width - pad_r + 8}" y="{yy + 4:.1f}" fill="#8b95ad" font-size="11">{val:.1f}</text>'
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
                f'<rect x="{width - pad_r + 2:.1f}" y="{yy - 9:.1f}" width="90" height="18" rx="4" fill="{color}" opacity="0.18" stroke="{color}" stroke-width="0.8"/>'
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
    """Embed TradingView's free live XAUUSD chart widget (real-time ticks in browser)."""
    tf_map = {
        "M15": "15",
        "M30": "30",
        "H1": "60",
        "H4": "240",
        "D1": "D",
    }
    tv_interval = tf_map.get(timeframe.upper(), "240")
    return f"""
    <section class="card">
      <div class="section-head">
        <h2>TradingView Live XAUUSD Chart</h2>
        <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;">
          <a href="https://www.tradingview.com/chart/tmhe0OI3/?symbol=OANDA%3AXAUUSD" rel="noopener nofollow" target="_blank" style="display:inline-flex;align-items:center;gap:6px;padding:5px 12px;border-radius:8px;background:#eab308;color:#0b0f19;font-size:0.78rem;font-weight:700;text-decoration:none;">Open Your Saved Layout ↗</a>
          <span class="badge badge-info">OANDA:XAUUSD · IST</span>
        </div>
      </div>
      <div class="muted" style="margin-top:4px;">TradingView blocks embedding private saved layouts inside external sites, so the live public XAUUSD widget is embedded below and the button opens your layout (<code>tmhe0OI3</code>) directly on <code>XAUUSD</code>.</div>
      <div class="tradingview-widget-container" style="height:440px;width:100%;border-radius:10px;overflow:hidden;border:1px solid var(--border);background:#0d1320;margin-top:8px;">
        <div class="tradingview-widget-container__widget" style="height:calc(100% - 24px);width:100%;"></div>
        <div class="muted" style="font-size:0.72rem;text-align:right;padding:3px 8px;">
          <a href="https://www.tradingview.com/symbols/XAUUSD/" rel="noopener nofollow" target="_blank" style="color:#94a3b8;text-decoration:none;">XAUUSD Live Chart by TradingView</a>
        </div>
        <script type="text/javascript" src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js" async>
        {{
          "autosize": true,
          "symbol": "OANDA:XAUUSD",
          "interval": "{tv_interval}",
          "timezone": "Asia/Kolkata",
          "theme": "dark",
          "style": "1",
          "locale": "en",
          "backgroundColor": "rgba(13, 19, 32, 1)",
          "gridColor": "rgba(35, 41, 56, 0.7)",
          "allow_symbol_change": true,
          "calendar": false,
          "support_host": "https://www.tradingview.com"
        }}
        </script>
      </div>
    </section>
    """


def _build_live_chart_script(
    bars: list[Bar],
    signal: SignalResult,
    markers: list[dict[str, str | float]],
) -> str:
    """Client-side live updater for the signal candlestick chart via CORS-free gold-api.com."""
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
        "slDist": tp.sl_distance,
        "engineClose": round(signal.price, 2),
        "brokerSymbol": signal.broker_symbol,
        "isSynthetic": signal.is_synthetic,
    }
    safe_json = json.dumps(chart_payload).replace("</", "<\\/")
    return f"""
<script>
(() => {{
  const DATA = {safe_json};
  const SVG_NS = "http://www.w3.org/2000/svg";
  const W = 920, H = 340, PAD_L = 14, PAD_R = 96, PAD_T = 22, PAD_B = 28;
  const CW = W - PAD_L - PAD_R, CH = H - PAD_T - PAD_B;

  const svg = document.getElementById("signal-chart");
  const tooltip = document.getElementById("chart-tooltip");
  const liveHero = document.getElementById("live-hero-price");
  const liveStatus = document.getElementById("live-feed-status");
  const liveTracker = document.getElementById("live-trade-tracker");
  const basisNote = document.getElementById("live-basis-note");
  const dot = document.getElementById("live-dot");

  let lastSpot = null;
  let liveBar = null;

  function el(tag, attrs, text) {{
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs || {{}})) node.setAttribute(k, String(v));
    if (text !== undefined) node.textContent = text;
    return node;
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

    // Horizontal grid + axis labels
    for (let s = 0; s <= 4; s++) {{
      const val = pMin + (pMax - pMin) * s / 4;
      const yy = yPos(val);
      svg.appendChild(el("line", {{ x1: PAD_L, y1: yy, x2: W - PAD_R, y2: yy, stroke: "#232938", "stroke-width": 1 }}));
      svg.appendChild(el("text", {{ x: W - PAD_R + 8, y: yy + 4, fill: "#64748b", "font-size": 10 }}, val.toFixed(1)));
    }}

    // Candles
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

    // Signal BUY/SELL markers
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

    // Reference level pills (avoid vertical overlap)
    const levels = [];
    for (const [label, val, color, dash, solidBg] of [
      ["TP1", DATA.tp1, "#22c55e", "5,4", false],
      ["ENT", DATA.entry, "#eab308", "3,3", false],
      ["SL", DATA.sl, "#ef4444", "5,4", false],
      ["LIVE", lastSpot, "#38bdf8", "2,2", true],
    ]) {{
      if (val === null || val === undefined) continue;
      if (val < pMin || val > pMax) continue;
      levels.push({{ label, val, color, dash, solidBg, yy: yPos(val), pillY: yPos(val) }});
    }}
    levels.sort((a, b) => a.pillY - b.pillY);
    for (let i = 1; i < levels.length; i++) {{
      if (levels[i].pillY - levels[i - 1].pillY < 19) {{
        levels[i].pillY = levels[i - 1].pillY + 19;
      }}
    }}
    for (const lv of levels) {{
      svg.appendChild(el("line", {{
        x1: PAD_L, y1: lv.yy, x2: W - PAD_R, y2: lv.yy,
        stroke: lv.color, "stroke-width": lv.solidBg ? 1.5 : 1.15,
        "stroke-dasharray": lv.dash, opacity: lv.solidBg ? 0.95 : 0.85
      }}));
      svg.appendChild(el("rect", {{
        x: W - PAD_R + 2, y: lv.pillY - 9, width: 90, height: 18, rx: 4,
        fill: lv.solidBg ? "#0c4a6e" : "#0b1220",
        stroke: lv.color, "stroke-width": lv.solidBg ? 1.2 : 0.9
      }}));
      svg.appendChild(el("text", {{
        x: W - PAD_R + 7, y: lv.pillY + 4,
        fill: lv.solidBg ? "#7dd3fc" : lv.color,
        "font-size": 10, "font-weight": 700
      }}, `${{lv.label}} ${{lv.val.toFixed(1)}}`));
    }}

    // Hover crosshair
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

    // X-axis IST labels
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
      tooltip.innerHTML = `${{isLive ? "<strong style='color:#38bdf8'>LIVE</strong>" : fmtIST(b.t)}} IST · O:${{b.o.toFixed(2)}} H:${{b.h.toFixed(2)}} L:${{b.l.toFixed(2)}} C:<strong>${{b.c.toFixed(2)}}</strong>${{extra}}`;
      renderChart(idx);
    }});
    svg.addEventListener("mouseleave", () => {{
      tooltip.textContent = "Hover any candle to inspect IST timestamp, OHLC, and signal markers.";
      renderChart(-1);
    }});
  }}

  function updateLiveUI(price, updatedIso) {{
    const prev = lastSpot;
    lastSpot = price;
    if (!liveBar) {{
      const lastC = DATA.bars[DATA.bars.length - 1].c;
      liveBar = {{
        t: updatedIso || new Date().toISOString(),
        o: lastC,
        h: Math.max(lastC, price),
        l: Math.min(lastC, price),
        c: price,
      }};
    }} else {{
      liveBar.t = updatedIso || new Date().toISOString();
      liveBar.c = price;
      liveBar.h = Math.max(liveBar.h, price);
      liveBar.l = Math.min(liveBar.l, price);
    }}

    if (liveHero) {{
      const col = prev === null ? "#f3f4f6" : (price > prev ? "#4ade80" : (price < prev ? "#f87171" : "#f3f4f6"));
      const arrow = prev === null ? "" : (price > prev ? " ▲" : (price < prev ? " ▼" : ""));
      liveHero.style.color = col;
      liveHero.textContent = `$${{price.toFixed(2)}}${{arrow}}`;
    }}
    if (dot) {{
      dot.style.background = "#22c55e";
    }}
    if (liveStatus) {{
      const ts = new Date().toLocaleTimeString("en-IN", {{ timeZone: "Asia/Kolkata", hour12: false }});
      liveStatus.textContent = `LIVE XAU SPOT · ${{ts}} IST`;
    }}
    if (basisNote) {{
      const diff = price - DATA.engineClose;
      if (Math.abs(diff) > 2.0) {{
        basisNote.textContent = `Spot XAU vs ${{DATA.brokerSymbol}} snapshot diff: ${{diff >= 0 ? "+" : ""}}$${{diff.toFixed(2)}}`;
      }} else {{
        basisNote.textContent = "";
      }}
    }}
    if (liveTracker && DATA.entry !== null && DATA.slDist) {{
      const move = DATA.action === "BUY" ? (price - DATA.entry) : (DATA.entry - price);
      const r = move / DATA.slDist;
      let status = "ACTIVE";
      let scol = "#eab308";
      if (DATA.action === "BUY") {{
        if (price >= DATA.tp1) {{ status = "TP1 REACHED"; scol = "#4ade80"; }}
        else if (price <= DATA.sl) {{ status = "SL REACHED"; scol = "#f87171"; }}
      }} else if (DATA.action === "SELL") {{
        if (price <= DATA.tp1) {{ status = "TP1 REACHED"; scol = "#4ade80"; }}
        else if (price >= DATA.sl) {{ status = "SL REACHED"; scol = "#f87171"; }}
      }}
      const toSl = Math.abs(price - DATA.sl);
      const toTp = Math.abs(DATA.tp1 - price);
      liveTracker.innerHTML =
        `<span style="color:${{scol}};font-weight:700">${{status}}</span> · ` +
        `Live move vs Entry: <strong style="color:${{move >= 0 ? "#4ade80" : "#f87171"}}">${{move >= 0 ? "+" : ""}}$${{move.toFixed(2)}} (${{r >= 0 ? "+" : ""}}${{r.toFixed(2)}}R)</strong> · ` +
        `Dist to SL: <strong>$${{toSl.toFixed(2)}}</strong> · Dist to TP1: <strong>$${{toTp.toFixed(2)}}</strong>`;
    }}
    renderChart(-1);
  }}

  async function pollSpot() {{
    if (DATA.isSynthetic) {{
      if (liveStatus) liveStatus.textContent = "SYNTHETIC DEMO (live feed paused)";
      return;
    }}
    try {{
      const res = await fetch("https://api.gold-api.com/price/XAU", {{ cache: "no-store" }});
      if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
      const json = await res.json();
      const p = Number(json.price);
      if (Number.isFinite(p) && p > 100) {{
        updateLiveUI(p, json.updatedAt);
      }}
    }} catch (err) {{
      if (dot) dot.style.background = "#eab308";
      if (liveStatus) liveStatus.textContent = "LIVE FEED RETRYING (showing snapshot)";
    }}
  }}

  renderChart(-1);
  bindHover();
  pollSpot();
  setInterval(pollSpot, 10000);
}})();
</script>
"""


def render_dashboard_html(
    bars: list[Bar],
    signal: SignalResult,
    backtest: BacktestSummary | None,
    markers: list[dict[str, str | float]],
    history_rows: list[dict[str, str]] | None = None,
) -> str:
    """Render a complete standalone HTML page for GitHub Pages."""
    action_color = {
        "BUY": "#22c55e",
        "SELL": "#ef4444",
        "NEUTRAL": "#eab308",
    }[signal.action]
    source_badge = (
        '<span class="badge badge-warn">SYNTHETIC DEMO DATA</span>'
        if signal.is_synthetic
        else f'<span class="badge badge-live">ENGINE: {html.escape(signal.source.upper())}</span>'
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
        ("Entry", f"${tp.entry:.2f}" if tp.entry is not None else "—"),
        ("Stop Loss", f"${tp.stop_loss:.2f}" if tp.stop_loss is not None else "—"),
        ("Take Profit 1 (2R)", f"${tp.take_profit_1:.2f}" if tp.take_profit_1 is not None else "—"),
        ("Take Profit 2 (3R)", f"${tp.take_profit_2:.2f}" if tp.take_profit_2 is not None else "—"),
        ("Suggested Lots", f"{tp.suggested_lots:.2f}" if tp.suggested_lots is not None else "0.00"),
        ("ATR (14)", f"${signal.atr:.2f} ({signal.regime.atr_pct:.2f}%)"),
    ]
    plan_html = "".join(
        f'<div class="metric"><span class="muted">{label}</span><strong>{val}</strong></div>'
        for label, val in plan_cells
    )

    price_svg = _build_price_svg(bars, signal, markers)
    tv_section = _build_tradingview_section(signal.timeframe)
    live_script = _build_live_chart_script(bars, signal, markers)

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
            trs.append(
                f"<tr><td>{html.escape(row.get('bar_time', '')[:16].replace('T', ' '))}</td>"
                f"<td style='color:{col};font-weight:700'>{html.escape(act)}</td>"
                f"<td>{html.escape(row.get('price', ''))}</td>"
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
  <title>Gold (XAUUSD) Live Signal Engine</title>
  <style>
    :root {{
      --bg: #0b0f19; --card: #111827; --border: #1f2937;
      --text: #f3f4f6; --muted: #94a3b8; --gold: #eab308;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg); color: var(--text); line-height: 1.5;
    }}
    .wrap {{ max-width: 1020px; margin: 0 auto; padding: 24px 16px 48px; }}
    header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 18px; }}
    h1 {{ margin: 0; font-size: 1.45rem; letter-spacing: -0.02em; }}
    h2 {{ margin: 0 0 8px; font-size: 1.05rem; }}
    .badge {{
      display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px; font-size: 0.72rem;
      font-weight: 700; letter-spacing: 0.04em;
    }}
    .badge-live {{ background: rgba(34,197,94,0.16); color: #4ade80; border: 1px solid rgba(34,197,94,0.35); }}
    .badge-warn {{ background: rgba(234,179,8,0.16); color: #facc15; border: 1px solid rgba(234,179,8,0.35); }}
    .badge-info {{ background: rgba(148,163,184,0.14); color: #cbd5e1; border: 1px solid #334155; }}
    .pulse-dot {{
      width: 8px; height: 8px; border-radius: 50%; background: #38bdf8;
      box-shadow: 0 0 0 0 rgba(34,197,94,0.7); animation: pulse 1.8s infinite;
    }}
    @keyframes pulse {{
      0% {{ box-shadow: 0 0 0 0 rgba(34,197,94,0.65); }}
      70% {{ box-shadow: 0 0 0 7px rgba(34,197,94,0); }}
      100% {{ box-shadow: 0 0 0 0 rgba(34,197,94,0); }}
    }}
    .card {{
      background: var(--card); border: 1px solid var(--border); border-radius: 14px;
      padding: 18px 20px; margin-bottom: 16px;
    }}
    .hero {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; border-left: 5px solid {action_color}; }}
    .signal-word {{ font-size: 2.3rem; font-weight: 800; color: {action_color}; line-height: 1.1; }}
    .grid-3 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; margin-top: 14px; }}
    .grid-4 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-bottom: 14px; }}
    .two-col {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 16px; }}
    .metric {{ background: #0d1320; border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; display: flex; flex-direction: column; }}
    .metric strong {{ font-size: 1.05rem; margin-top: 2px; }}
    .muted {{ color: var(--muted); font-size: 0.82rem; }}
    .chart-svg {{ width: 100%; height: auto; display: block; margin-top: 8px; background: #0d1320; border-radius: 10px; border: 1px solid var(--border); cursor: crosshair; }}
    .comp-row {{ margin-bottom: 11px; }}
    .comp-meta {{ display: flex; justify-content: space-between; font-size: 0.85rem; margin-bottom: 4px; }}
    .comp-track {{ height: 8px; background: #1e293b; border-radius: 99px; overflow: hidden; }}
    .comp-fill {{ height: 100%; border-radius: 99px; }}
    .comp-desc {{ font-size: 0.78rem; margin-top: 2px; }}
    .section-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; }}
    ul {{ margin: 6px 0 0; padding-left: 18px; font-size: 0.88rem; }}
    li {{ margin-bottom: 4px; }}
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.82rem; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; white-space: nowrap; }}
    th {{ color: var(--muted); font-weight: 600; }}
    .live-strip {{
      margin-top: 8px; padding: 7px 11px; border-radius: 8px;
      background: #0d1320; border: 1px solid var(--border); font-size: 0.8rem;
      display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px;
    }}
    footer {{ color: var(--muted); font-size: 0.78rem; text-align: center; margin-top: 22px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>Gold (XAUUSD) Probabilistic Signal Engine</h1>
        <div class="muted">Updated {html.escape(signal.generated_at[:19].replace('T', ' '))} UTC · Bar {html.escape(signal.bar_time[:16].replace('T', ' '))} UTC · {html.escape(signal.timeframe)}</div>
      </div>
      <div>
        <span class="badge badge-live"><span id="live-dot" class="pulse-dot"></span><span id="live-feed-status">CONNECTING LIVE SPOT...</span></span>
        {source_badge}
        <span class="badge badge-info">{html.escape(signal.regime.regime.upper())}</span>
      </div>
    </header>

    <section class="card hero">
      <div>
        <div class="muted">Latest Engine Guess (Not Financial Advice)</div>
        <div class="signal-word">{signal.action}</div>
        <div class="muted">Grade: <strong>{signal.grade}</strong> · Score: <strong>{signal.raw_score:+.3f}</strong> · Confidence: <strong>{signal.confidence * 100:.0f}%</strong> · ML P(up): <strong>{ml_txt}</strong></div>
      </div>
      <div style="text-align:right">
        <div class="muted">Live Spot XAU/USD (Engine {html.escape(signal.broker_symbol)}: ${signal.price:.2f})</div>
        <div id="live-hero-price" style="font-size:1.9rem;font-weight:700;transition:color 0.25s">${signal.price:.2f}</div>
        <div id="live-basis-note" class="muted">ADX {signal.regime.adx:.1f} · ER {signal.regime.efficiency_ratio:.2f}</div>
      </div>
    </section>

    <section class="card">
      <h2>Illustrative Risk Plan ({tp.risk_pct:.2f}% risk on ${tp.account_balance:,.0f})</h2>
      <div class="grid-3">{plan_html}</div>
      <div id="live-trade-tracker" class="live-strip muted">Waiting for live spot tick to calculate distance to SL / TP1...</div>
      <p class="muted" style="margin:8px 0 0"><strong>Invalidation:</strong> {html.escape(tp.invalidation)}</p>
    </section>

    <section class="card">
      <div class="section-head">
        <h2>Price Action &amp; Out-of-Sample Signals (Live Candle + Last 110 {html.escape(signal.timeframe)} Bars)</h2>
        <span class="muted">Green ▲ = BUY · Red ▼ = SELL · Blue dashed = LIVE XAU Spot</span>
      </div>
      {price_svg}
      <div id="chart-tooltip" class="muted" style="margin-top:6px;">Hover any candle to inspect IST timestamp, OHLC, and signal markers.</div>
    </section>

    {tv_section}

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

    {bt_section}
    {hist_rows_html}

    <footer>
      Live spot price updates every 10s via <code>api.gold-api.com/price/XAU</code> (browser-side); engine signals &amp; backtest refresh every 4h Mon–Fri via GitHub Actions on <code>GC=F</code>. Educational research only — not financial advice.
    </footer>
  </div>
  {live_script}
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
) -> Path:
    p = Path(output_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(render_dashboard_html(bars, signal, backtest, markers, history_rows), encoding="utf-8")
    return p
