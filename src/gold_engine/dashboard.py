"""Self-contained dark/gold HTML dashboard generator for GitHub Pages."""

from __future__ import annotations

import html
from pathlib import Path

from .models import BacktestSummary, Bar, SignalResult


def _build_price_svg(
    bars: list[Bar],
    signal: SignalResult,
    markers: list[dict[str, str | float]],
    width: int = 920,
    height: int = 300,
) -> str:
    view_bars = bars[-110:]
    if len(view_bars) < 2:
        return "<p>Insufficient bars for chart.</p>"

    pad_l, pad_r, pad_t, pad_b = 14, 72, 20, 26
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
    margin = (p_max - p_min) * 0.06
    p_min -= margin
    p_max += margin

    def x_pos(i: int) -> float:
        return pad_l + (i / (len(view_bars) - 1)) * cw

    def y_pos(p: float) -> float:
        return pad_t + (1.0 - (p - p_min) / (p_max - p_min)) * ch

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="chart-svg" role="img" aria-label="Gold price chart">'
    ]

    # Grid lines
    for step in range(5):
        val = p_min + (p_max - p_min) * step / 4.0
        yy = y_pos(val)
        parts.append(
            f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width - pad_r}" y2="{yy:.1f}" stroke="#232938" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{width - pad_r + 6}" y="{yy + 4:.1f}" fill="#8b95ad" font-size="11">{val:.1f}</text>'
        )

    # Candlesticks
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

    # Optional SL / TP1 / Entry reference lines
    for label, val, color, dash in (
        ("TP1", tp.take_profit_1, "#22c55e", "5,4"),
        ("ENT", tp.entry, "#eab308", "3,3"),
        ("SL", tp.stop_loss, "#ef4444", "5,4"),
    ):
        if val is not None:
            yy = y_pos(val)
            parts.append(
                f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width - pad_r}" y2="{yy:.1f}" '
                f'stroke="{color}" stroke-width="1.2" stroke-dasharray="{dash}" opacity="0.85"/>'
            )
            parts.append(
                f'<text x="{pad_l + 4}" y="{yy - 4:.1f}" fill="{color}" font-size="10" font-weight="600">{label} {val:.2f}</text>'
            )

    # Signal markers from backtest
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

    # X axis labels
    for idx in (0, len(view_bars) // 2, len(view_bars) - 1):
        xx = x_pos(idx)
        lbl = view_bars[idx].time[5:16].replace("T", " ")
        anchor = "start" if idx == 0 else ("end" if idx == len(view_bars) - 1 else "middle")
        parts.append(
            f'<text x="{xx:.1f}" y="{height - 7}" fill="#8b95ad" font-size="10" text-anchor="{anchor}">{lbl}</text>'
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
        <h2>Live XAUUSD Chart (Real-Time)</h2>
        <span class="badge badge-live">LIVE TICK · TRADINGVIEW</span>
      </div>
      <div class="muted" style="margin-bottom:8px;">Real-time spot gold chart in your browser (IST timezone). Engine signal above updates every 4h Mon–Fri via GitHub Actions on <code>GC=F</code>.</div>
      <div class="tradingview-widget-container" style="height:460px;width:100%;border-radius:10px;overflow:hidden;border:1px solid var(--border);background:#0d1320;">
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
        else f'<span class="badge badge-live">SOURCE: {html.escape(signal.source.upper())}</span>'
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
  <title>Gold (XAUUSD) Signal Engine</title>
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
    h2 {{ margin: 0 0 12px; font-size: 1.05rem; }}
    .badge {{
      display: inline-block; padding: 4px 10px; border-radius: 999px; font-size: 0.72rem;
      font-weight: 700; letter-spacing: 0.04em;
    }}
    .badge-live {{ background: rgba(34,197,94,0.16); color: #4ade80; border: 1px solid rgba(34,197,94,0.35); }}
    .badge-warn {{ background: rgba(234,179,8,0.16); color: #facc15; border: 1px solid rgba(234,179,8,0.35); }}
    .badge-info {{ background: rgba(148,163,184,0.14); color: #cbd5e1; border: 1px solid #334155; }}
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
    .chart-svg {{ width: 100%; height: auto; display: block; margin-top: 8px; background: #0d1320; border-radius: 10px; border: 1px solid var(--border); }}
    .comp-row {{ margin-bottom: 11px; }}
    .comp-meta {{ display: flex; justify-content: space-between; font-size: 0.85rem; margin-bottom: 4px; }}
    .comp-track {{ height: 8px; background: #1e293b; border-radius: 99px; overflow: hidden; }}
    .comp-fill {{ height: 100%; border-radius: 99px; }}
    .comp-desc {{ font-size: 0.78rem; margin-top: 2px; }}
    .section-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 8px; }}
    ul {{ margin: 6px 0 0; padding-left: 18px; font-size: 0.88rem; }}
    li {{ margin-bottom: 4px; }}
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.82rem; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; white-space: nowrap; }}
    th {{ color: var(--muted); font-weight: 600; }}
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
        {source_badge}
        <span class="badge badge-info">{html.escape(signal.regime.regime.upper())}</span>
        <span class="badge badge-info">{html.escape(signal.session)}</span>
      </div>
    </header>

    <section class="card hero">
      <div>
        <div class="muted">Latest Engine Guess (Not Financial Advice)</div>
        <div class="signal-word">{signal.action}</div>
        <div class="muted">Grade: <strong>{signal.grade}</strong> · Score: <strong>{signal.raw_score:+.3f}</strong> · Confidence: <strong>{signal.confidence * 100:.0f}%</strong> · ML P(up): <strong>{ml_txt}</strong></div>
      </div>
      <div style="text-align:right">
        <div class="muted">{html.escape(signal.symbol)} ({html.escape(signal.broker_symbol)})</div>
        <div style="font-size:1.9rem;font-weight:700">${signal.price:.2f}</div>
        <div class="muted">ADX {signal.regime.adx:.1f} · ER {signal.regime.efficiency_ratio:.2f}</div>
      </div>
    </section>

    <section class="card">
      <h2>Illustrative Risk Plan ({tp.risk_pct:.2f}% risk on ${tp.account_balance:,.0f})</h2>
      <div class="grid-3">{plan_html}</div>
      <p class="muted" style="margin:10px 0 0"><strong>Invalidation:</strong> {html.escape(tp.invalidation)}</p>
    </section>

    {tv_section}

    <section class="card">
      <div class="section-head">
        <h2>Engine Snapshot &amp; Out-of-Sample Signals (Last 110 {html.escape(signal.timeframe)} Bars)</h2>
        <span class="muted">Static {html.escape(signal.broker_symbol)} snapshot · Green ▲ = BUY · Red ▼ = SELL</span>
      </div>
      {price_svg}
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

    {bt_section}
    {hist_rows_html}

    <footer>
      Probabilistic research &amp; educational tool powered by GitHub Actions. No model can guarantee gold price direction. Always manage risk independently.
    </footer>
  </div>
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
