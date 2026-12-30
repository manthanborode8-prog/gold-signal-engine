"""Pro Live Desk HTML/CSS/JS component: zoom/pan/fit/expand chart, keyboard & a11y controls, M1..D1 matrix, EMA9/21/50, TP1/2/3."""

from __future__ import annotations

DESK_CSS = """
    .desk-ribbon {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;
      background: #111114; border: 1px solid var(--border); border-radius: 10px;
      padding: 7px 13px; margin-bottom: 10px; font-size: 0.74rem;
    }
    .rib-group { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
    .rib-item { display: inline-flex; align-items: baseline; gap: 4px; padding-right: 12px; border-right: 1px solid var(--border); }
    .rib-item:last-child { padding-right: 0; border-right: 0; }
    .rib-item strong { color: #fafafa; font-weight: 700; }
    .rib-lbl { color: #71717a; text-transform: uppercase; letter-spacing: 0.06em; font-size: 0.63rem; font-weight: 700; }
    .desk-grid {
      display: grid; grid-template-columns: minmax(0, 1fr) 292px; gap: 12px; align-items: stretch;
    }
    @media (max-width: 960px) { .desk-grid { grid-template-columns: 1fr; } }
    .desk-chart-wrap {
      background: #09090b; border: 1px solid var(--border); border-radius: 10px;
      padding: 10px; display: flex; flex-direction: column; gap: 8px; min-width: 0; overflow: hidden;
    }
    .desk-chart-wrap.is-expanded {
      position: fixed; inset: 14px; z-index: 10000; background: #09090b;
      border: 2px solid #f59e0b; border-radius: 14px;
      box-shadow: 0 24px 70px rgba(0,0,0,0.92);
      padding: 16px; overflow: auto;
      animation: expandIn 0.2s cubic-bezier(0.22, 1, 0.36, 1) backwards;
    }
    @keyframes expandIn {
      from { opacity: 0; transform: scale(0.97); }
      to { opacity: 1; transform: none; }
    }
    @keyframes liveRing {
      0% { opacity: 0.9; transform: scale(1); }
      100% { opacity: 0; transform: scale(3.1); }
    }
    @keyframes urgencyPulse {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.55; transform: scale(1.06); }
    }
    .live-pulse-ring {
      transform-box: fill-box; transform-origin: center;
      animation: liveRing 1.7s cubic-bezier(0.16, 1, 0.3, 1) infinite;
    }
    .cd-urgent { animation: urgencyPulse 0.9s ease-in-out infinite; }
    .tf-btn, .ind-btn { transition: transform 0.12s ease, border-color 0.15s ease, background 0.15s ease, color 0.15s ease; }
    .tf-btn:active, .ind-btn:active { transform: scale(0.94); }
    .sig-card {
      transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.2s ease;
    }
    .sig-card:hover { transform: translateY(-2px); border-color: #3f3f46; box-shadow: 0 8px 24px rgba(0,0,0,0.45); }
    .sig-trig, .sig-t-tile, .sig-item {
      transition: transform 0.15s ease, border-color 0.15s ease, background 0.15s ease;
    }
    .sig-trig:hover, .sig-t-tile:hover { transform: translateY(-1px); background: #18181b; }
    .sig-item:hover { background: #18181b; }
    .flow-track, .range-track { position: relative; }
    .flow-fill, .range-fill { position: relative; overflow: hidden; }
    .flow-fill::after, .range-fill::after {
      content: ""; position: absolute; inset: 0; width: 42%;
      background: linear-gradient(90deg, transparent, rgba(255,255,255,0.28), transparent);
      animation: shimmer 2.8s ease-in-out infinite;
    }
    .desk-chart-wrap.is-expanded #desk-svg { flex: 1 1 auto; min-height: 70vh; max-height: 78vh; }
    .desk-backdrop {
      display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.82); z-index: 9990;
      backdrop-filter: blur(4px); -webkit-backdrop-filter: blur(4px);
    }
    .desk-backdrop.open { display: block; }
    .desk-toolbar {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px;
    }
    .tf-bar, .ctrl-bar { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
    .tf-btn, .ind-btn, .mx-row {
      outline: none;
    }
    .tf-btn:focus-visible, .ind-btn:focus-visible, .mx-row:focus-visible, #desk-svg:focus-visible {
      outline: 2px solid #facc15; outline-offset: 2px;
    }
    .tf-btn {
      background: #18181b; color: #a1a1aa; border: 1px solid #27272a; border-radius: 6px;
      padding: 4px 9px; font-size: 0.74rem; font-weight: 700; cursor: pointer;
    }
    .tf-btn.active { background: #f59e0b; color: #09090b; border-color: #f59e0b; }
    .ind-btn {
      background: #18181b; color: #a1a1aa; border: 1px solid #27272a; border-radius: 6px;
      padding: 3px 8px; font-size: 0.71rem; font-weight: 700; cursor: pointer;
    }
    .ind-btn:hover, .tf-btn:hover { border-color: #52525b; color: #fafafa; }
    .ind-btn.on-e9 { color: #facc15; border-color: #facc15; background: rgba(250,204,21,0.1); }
    .ind-btn.on-e21 { color: #38bdf8; border-color: #38bdf8; background: rgba(56,189,248,0.1); }
    .ind-btn.on-e50 { color: #c084fc; border-color: #c084fc; background: rgba(192,132,252,0.1); }
    .ind-btn.on-e200 { color: #f8fafc; border-color: #94a3b8; background: rgba(148,163,184,0.18); }
    .ind-btn.on-lv { color: #7dd3fc; border-color: #38bdf8; background: rgba(56,189,248,0.16); }
    .ind-btn.on-fl { color: #4ade80; border-color: #22c55e; background: rgba(34,197,94,0.14); }
    .ind-btn.on-hc { color: #38bdf8; border-color: #f97316; background: rgba(249,115,22,0.14); }
    .nl-box {
      border-top: 1px solid #1e293b; margin-top: 4px; padding-top: 6px; font-size: 0.72rem;
    }
    .nl-tri {
      display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 4px; margin: 5px 0 6px;
      text-align: center;
    }
    .nl-cell { background: #111114; border: 1px solid #27272a; border-radius: 6px; padding: 4px 2px; }
    .nl-cell .k { font-size: 0.6rem; color: #a1a1aa; font-weight: 700; letter-spacing: 0.04em; }
    .nl-cell .v { font-size: 0.74rem; font-weight: 800; color: #fafafa; font-variant-numeric: tabular-nums; }
    .nl-row { display: flex; justify-content: space-between; align-items: baseline; padding: 3px 6px; border-radius: 6px; background: #111114; border: 1px solid #27272a; margin-bottom: 4px; }
    .nl-row strong { font-variant-numeric: tabular-nums; color: #7dd3fc; font-size: 0.74rem; }
    #desk-svg {
      width: 100%; height: auto; display: block; cursor: grab; background: #09090b;
      border-radius: 8px; touch-action: none; user-select: none;
    }
    #desk-svg.is-panning { cursor: grabbing; }
    .desk-help {
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 6px;
      font-size: 0.73rem; color: #94a3b8;
    }
    .sr-only {
      position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px;
      overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0;
    }
    .desk-matrix {
      background: #09090b; border: 1px solid var(--border); border-radius: 10px;
      padding: 11px 12px; display: flex; flex-direction: column; gap: 5px; min-width: 0;
    }
    .mx-title { font-size: 0.67rem; font-weight: 800; letter-spacing: 0.08em; color: #71717a; text-transform: uppercase; border-bottom: 1px solid var(--border); padding-bottom: 5px; margin-bottom: 2px; }
    .mx-row {
      display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 0.76rem;
      padding: 3px 6px; border-radius: 6px; cursor: pointer; background: transparent; border: 0; color: inherit; width: 100%; min-width: 0;
      transition: background 0.12s;
    }
    .mx-row:hover { background: #18181b; }
    .desk-proof summary {
      list-style: none; cursor: pointer; font-size: 0.72rem; color: #a1a1aa; padding: 6px 2px 0;
      display: inline-flex; align-items: center; gap: 6px; user-select: none;
    }
    .desk-proof summary::-webkit-details-marker { display: none; }
    .desk-proof summary:hover { color: #fbbf24; }
    .desk-proof-body {
      margin-top: 6px; padding: 8px 10px; border-radius: 8px;
      background: #09090b; border: 1px solid var(--border);
      font-size: 0.72rem; color: #a1a1aa; line-height: 1.55;
    }
    .mx-pill {
      padding: 2px 9px; border-radius: 5px; font-size: 0.7rem; font-weight: 700; min-width: 64px; text-align: center;
      white-space: nowrap; flex-shrink: 0;
    }
    .gate-grid { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }
    .gate-chip { font-size: 0.65rem; font-weight: 700; padding: 2px 6px; border-radius: 4px; white-space: nowrap; }
    .gate-ok { background: rgba(34,197,94,0.16); color: #4ade80; border: 1px solid rgba(34,197,94,0.4); }
    .gate-no { background: rgba(239,68,68,0.16); color: #fca5a5; border: 1px solid rgba(239,68,68,0.4); }
    .pill-bull { background: rgba(34,197,94,0.22); color: #4ade80; border: 1px solid rgba(34,197,94,0.45); }
    .pill-bear { background: rgba(239,68,68,0.22); color: #f87171; border: 1px solid rgba(239,68,68,0.45); }
    .pill-neut { background: rgba(234,179,8,0.18); color: #facc15; border: 1px solid rgba(234,179,8,0.35); }
    .desk-hc .pill-bull { background: rgba(56,189,248,0.25); color: #7dd3fc; border-color: #38bdf8; }
    .desk-hc .pill-bear { background: rgba(249,115,22,0.25); color: #fdba74; border-color: #f97316; }
    .mx-setup-box {
      margin-top: auto; padding: 9px 10px; border-radius: 8px; background: #111114;
      border: 1px solid var(--border); font-size: 0.73rem; line-height: 1.45;
    }
    .sig-panel {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 10px;
      margin-top: 10px;
    }
    .sig-card {
      background: #09090b; border: 1px solid var(--border); border-radius: 10px;
      padding: 11px 12px; display: flex; flex-direction: column; gap: 7px;
    }
    .sig-head {
      display: flex; justify-content: space-between; align-items: center;
      font-size: 0.67rem; font-weight: 800; letter-spacing: 0.08em; color: #71717a; text-transform: uppercase;
    }
    .sig-trig {
      display: flex; justify-content: space-between; align-items: center;
      padding: 8px 10px; border-radius: 8px; background: #111114; border: 1px solid var(--border);
    }
    .sig-trig.buy { border-left: 3px solid #10b981; }
    .sig-trig.sell { border-left: 3px solid #f43f5e; }
    .sig-trig-p { font-size: 1.2rem; font-weight: 800; color: #fafafa; line-height: 1.1; }
    .sig-trig-lbl { font-size: 0.72rem; font-weight: 700; }
    .sig-trig-d { font-size: 0.7rem; color: #a1a1aa; text-align: right; }
    .sig-list { display: flex; flex-direction: column; gap: 5px; }
    .sig-item {
      display: flex; justify-content: space-between; align-items: center; gap: 6px;
      padding: 4px 7px; border-radius: 6px; background: #111114; font-size: 0.74rem;
    }
    .sig-trend-row { display: grid; grid-template-columns: repeat(5, 1fr); gap: 5px; }
    .sig-t-tile {
      display: flex; flex-direction: column; align-items: center; gap: 2px; cursor: pointer;
      padding: 7px 2px; border-radius: 7px; background: #111114; border: 1px solid var(--border);
      color: #d4d4d8; font-size: 0.68rem; font-weight: 800;
    }
    .sig-t-tile:hover { border-color: #f59e0b; }
    .flow-lbl { display: flex; justify-content: space-between; font-size: 0.74rem; font-weight: 700; margin-bottom: 3px; }
    .flow-track { height: 7px; border-radius: 99px; background: #27272a; overflow: hidden; }
    .flow-fill { height: 100%; background: linear-gradient(90deg, #10b981, #34d399); border-radius: 99px; transition: width 0.35s ease; }
    .cd-row {
      display: flex; justify-content: space-between; align-items: baseline; margin-top: 2px;
      padding-top: 7px; border-top: 1px solid var(--border);
    }
    .cd-time { font-size: 1.15rem; font-weight: 800; color: #f43f5e; font-variant-numeric: tabular-nums; }
    .market-map {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px;
      margin-top: 10px; padding: 11px 14px; border-radius: 10px;
      background: #09090b; border: 1px solid var(--border);
    }
    .mm-lbl { color: #64748b; font-size: 0.66rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; }
    .mm-val { font-size: 1.08rem; font-weight: 800; margin-top: 2px; letter-spacing: -0.01em; }
    .range-track { height: 6px; background: #1e293b; border-radius: 99px; overflow: hidden; margin-top: 7px; }
    .range-fill { height: 100%; background: linear-gradient(90deg, #22c55e, #eab308, #ef4444); border-radius: 99px; transition: width 0.35s ease; }
"""

DESK_HTML = """
    <div id="desk-backdrop" class="desk-backdrop" aria-hidden="true"></div>
    <div class="desk-ribbon" role="region" aria-label="Gold market session and key levels">
      <div class="rib-group">
        <span class="rib-item"><span class="rib-lbl">London</span><strong id="rib-london">—</strong></span>
        <span class="rib-item"><span class="rib-lbl">Prev Day</span><strong id="rib-pd">—</strong></span>
        <span class="rib-item"><span class="rib-lbl">Prev Week</span><strong id="rib-pw">—</strong></span>
        <span class="rib-item"><span class="rib-lbl">24H Range</span><strong id="rib-24h">—</strong></span>
        <span class="rib-item"><span class="rib-lbl">DXY Live</span><strong id="rib-dxy" style="color:#34d399;">—</strong></span>
      </div>
      <div class="rib-group">
        <span id="rib-session" class="badge badge-info">—</span>
        <span id="rib-countdown" class="muted" style="font-variant-numeric:tabular-nums;font-size:0.74rem;font-weight:700;color:#cbd5e1;">—</span>
        <span id="rib-clock" style="font-variant-numeric:tabular-nums;color:#f8fafc;font-weight:700;">—</span>
      </div>
    </div>

    <section id="desk-section" class="card" style="padding:14px;" aria-label="Live MT5 Pro Desk">
      <div class="section-head" style="margin-bottom:10px;">
        <h2>Live MT5 Pro Desk — Chart, EMA 9/21/50 &amp; TP1/TP2/TP3 Levels</h2>
        <span id="desk-ind-strip" class="muted">Connecting to local MT5 /api/candles...</span>
      </div>
      <div class="desk-grid">
        <div id="desk-chart-wrap" class="desk-chart-wrap">
          <div class="desk-toolbar">
            <div class="tf-bar" id="desk-tf-bar" role="tablist" aria-label="Chart timeframe">
              <button type="button" class="tf-btn" role="tab" aria-selected="false" data-tf="M1">M1</button>
              <button type="button" class="tf-btn active" role="tab" aria-selected="true" data-tf="M5">M5</button>
              <button type="button" class="tf-btn" role="tab" aria-selected="false" data-tf="M15">M15</button>
              <button type="button" class="tf-btn" role="tab" aria-selected="false" data-tf="M30">M30</button>
              <button type="button" class="tf-btn" role="tab" aria-selected="false" data-tf="H1">H1</button>
              <button type="button" class="tf-btn" role="tab" aria-selected="false" data-tf="H4">H4</button>
              <button type="button" class="tf-btn" role="tab" aria-selected="false" data-tf="D1">D1</button>
            </div>
            <div class="ctrl-bar" aria-label="Chart indicators and view controls">
              <button type="button" id="tog-e9" class="ind-btn on-e9" aria-pressed="true" title="Toggle EMA 9">EMA 9</button>
              <button type="button" id="tog-e21" class="ind-btn on-e21" aria-pressed="true" title="Toggle EMA 21">EMA 21</button>
              <button type="button" id="tog-e50" class="ind-btn on-e50" aria-pressed="true" title="Toggle EMA 50">EMA 50</button>
              <button type="button" id="tog-e200" class="ind-btn on-e200" aria-pressed="true" title="Toggle EMA 200 trend gate">EMA 200</button>
              <button type="button" id="tog-lv" class="ind-btn on-lv" aria-pressed="true" title="Show nearest ABOVE / BELOW liquidity levels">Nearest Lvls</button>
              <button type="button" id="tog-fl" class="ind-btn on-fl" aria-pressed="true" title="Show Bullish / Bearish trend-state flip tags">Flips</button>
              <button type="button" id="tog-hc" class="ind-btn" aria-pressed="false" title="Colorblind-safe blue/amber palette">CB Mode</button>
              <span id="desk-live-badge" class="badge badge-info" style="font-size:0.66rem;padding:2px 7px;">MT5</span>
            </div>
          </div>
          <div class="desk-toolbar" style="justify-content:space-between;">
            <div class="ctrl-bar" aria-label="Zoom and navigation">
              <button type="button" id="desk-zoom-in" class="ind-btn" aria-label="Zoom in" title="Zoom in (+)">Zoom +</button>
              <button type="button" id="desk-zoom-out" class="ind-btn" aria-label="Zoom out" title="Zoom out (-)">Zoom −</button>
              <button type="button" id="desk-pan-left" class="ind-btn" aria-label="Pan earlier" title="Pan left (Shift+←)">◀</button>
              <button type="button" id="desk-pan-right" class="ind-btn" aria-label="Pan newer" title="Pan right (Shift+→)">▶</button>
              <button type="button" id="desk-fit-setup" class="ind-btn" aria-label="Zoom to active trade setup" title="Zoom tightly to active Entry/SL/TP1-3 (F)">Fit Setup</button>
              <button type="button" id="desk-reset" class="ind-btn" aria-label="Reset zoom and return to live candle" title="Reset view (R)">Reset</button>
            </div>
            <div class="ctrl-bar">
              <span id="desk-view-info" class="muted" style="font-size:0.71rem;font-variant-numeric:tabular-nums;">—</span>
              <button type="button" id="desk-expand" class="ind-btn" aria-pressed="false" aria-label="Expand chart" title="Expand / collapse chart (E or Esc)">⛶ Expand</button>
            </div>
          </div>
          <svg id="desk-svg" viewBox="0 0 820 400" tabindex="0" role="img" aria-label="Interactive live MT5 XAUUSD candlestick chart. Use wheel or plus/minus to zoom, drag or Shift+arrows to pan, arrows to inspect candles, F to fit setup, R to reset, E to expand."></svg>
          <div class="desk-help">
            <div id="desk-tooltip" style="min-height:18px;color:#cbd5e1;">Hover or focus chart + use ←/→ for IST time, OHLC, EMA 9/21/50 · Wheel to zoom · Drag to pan.</div>
            <div class="muted" style="font-size:0.69rem;">Keys: <strong>+/−</strong> zoom · <strong>←/→</strong> inspect · <strong>Shift+←/→</strong> pan · <strong>F</strong> fit · <strong>R</strong> reset · <strong>E/Esc</strong> expand</div>
          </div>
          <div id="desk-a11y-status" class="sr-only" aria-live="polite"></div>
        </div>

        <aside class="desk-matrix" aria-label="Multi-timeframe trend matrix">
          <div class="mx-title">MTF Trend Matrix</div>
          <div class="mx-row" style="cursor:default;"><span style="color:#cbd5e1;font-weight:700;">Current Position</span><span id="mx-cur-pos" class="mx-pill pill-neut">—</span></div>
          <div class="mx-row" style="cursor:default;border-bottom:1px solid #1e293b;padding-bottom:6px;margin-bottom:2px;"><span style="color:#cbd5e1;font-weight:700;">Current Trend</span><span id="mx-cur-trend" class="mx-pill pill-neut">—</span></div>
          <div id="mx-rows" style="display:flex;flex-direction:column;gap:4px;"></div>
          <div class="nl-box" aria-label="Nearest structural levels">
            <div class="mx-title" style="border:0;padding:0;margin-bottom:2px;color:#7dd3fc;">Nearest Levels</div>
            <div class="nl-tri">
              <div class="nl-cell"><div class="k">ABOVE</div><div id="nl-above-p" class="v">—</div></div>
              <div class="nl-cell"><div class="k">BELOW</div><div id="nl-below-p" class="v">—</div></div>
              <div class="nl-cell"><div class="k">GAP</div><div id="nl-gap" class="v">—</div></div>
            </div>
            <div class="nl-row"><span id="nl-above-l" style="color:#cbd5e1;font-size:0.69rem;">Above</span><strong id="nl-above-d">—</strong></div>
            <div class="nl-row"><span id="nl-below-l" style="color:#cbd5e1;font-size:0.69rem;">Below</span><strong id="nl-below-d">—</strong></div>
            <div class="nl-row" style="margin-bottom:0;"><span style="color:#94a3b8;font-size:0.68rem;">24H / 15D med</span><strong id="nl-med" style="color:#facc15;">—</strong></div>
          </div>
          <div id="mx-setup-box" class="mx-setup-box muted">Loading latest causal Entry / SL / TP1 / TP2 / TP3 setup...</div>
        </aside>
      </div>

      <div id="desk-signal-panel" class="sig-panel" role="region" aria-label="Next signal triggers, recent signals, trend tiles, and flow">
        <div class="sig-card">
          <div class="sig-head"><span>Next Signal (M5 12b)</span><span style="color:#f59e0b;">Breakout</span></div>
          <div class="sig-trig buy">
            <div>
              <div class="sig-trig-lbl" style="color:#10b981;">▲ Buy above</div>
              <div id="sig-buy-above" class="sig-trig-p">—</div>
            </div>
            <div id="sig-buy-dist" class="sig-trig-d">—</div>
          </div>
          <div class="sig-trig sell">
            <div>
              <div class="sig-trig-lbl" style="color:#f43f5e;">▼ Sell below</div>
              <div id="sig-sell-below" class="sig-trig-p">—</div>
            </div>
            <div id="sig-sell-dist" class="sig-trig-d">—</div>
          </div>
        </div>

        <div class="sig-card">
          <div class="sig-head"><span>Last Signals (NEW_C M5)</span><span>Outcome</span></div>
          <div id="sig-last-list" class="sig-list"><div class="muted" style="font-size:0.72rem;">Loading real closed-candle setups...</div></div>
        </div>

        <div class="sig-card">
          <div class="sig-head"><span>Gold Trend</span><span>Click TF</span></div>
          <div id="sig-trend-strip" class="sig-trend-row"></div>
          <div class="cd-row">
            <div>
              <div style="font-size:0.76rem;font-weight:700;color:#fafafa;">Next M5 Close</div>
              <div class="muted" style="font-size:0.66rem;">Closed candle confirmation</div>
            </div>
            <div id="sig-m5-cd" class="cd-time">—:—</div>
          </div>
        </div>

        <div class="sig-card">
          <div class="sig-head"><span>Buyers / Sellers</span><span>Tick-Vol Flow</span></div>
          <div>
            <div class="flow-lbl"><span id="sig-b15" style="color:#10b981;">—% Buy</span><span style="color:#71717a;font-size:0.64rem;">15m</span><span id="sig-s15" style="color:#f43f5e;">—% Sell</span></div>
            <div class="flow-track"><div id="sig-flow-15m" class="flow-fill" style="width:50%;"></div></div>
          </div>
          <div style="margin-top:4px;">
            <div class="flow-lbl"><span id="sig-b1h" style="color:#10b981;">—% Buy</span><span style="color:#71717a;font-size:0.64rem;">1H</span><span id="sig-s1h" style="color:#f43f5e;">—% Sell</span></div>
            <div class="flow-track"><div id="sig-flow-1h" class="flow-fill" style="width:50%;"></div></div>
          </div>
          <div class="muted" style="font-size:0.64rem;line-height:1.35;">Computed from real MT5 tick-volume × close location (no fake retail Long/Short %).</div>
        </div>
      </div>

      <div class="market-map" role="region" aria-label="24-hour market map">
        <div>
          <div class="mm-lbl">Support (24H Low)</div>
          <div id="mm-sup" class="mm-val" style="color:#4ade80;">—</div>
          <div id="mm-sup-d" class="muted" style="font-size:0.72rem;">—</div>
        </div>
        <div>
          <div class="mm-lbl">Live MT5 Spot (Bid / Ask)</div>
          <div id="mm-spot" class="mm-val" style="color:#f8fafc;">—</div>
          <div id="mm-spread" class="muted" style="font-size:0.72rem;">—</div>
        </div>
        <div>
          <div class="mm-lbl">Resistance (24H High)</div>
          <div id="mm-res" class="mm-val" style="color:#facc15;">—</div>
          <div id="mm-res-d" class="muted" style="font-size:0.72rem;">—</div>
        </div>
        <div>
          <div class="mm-lbl">24H Range Position</div>
          <div id="mm-rpos" class="mm-val" style="color:#cbd5e1;">—</div>
          <div class="range-track"><div id="mm-rfill" class="range-fill" style="width:0%;"></div></div>
        </div>
      </div>
      <details class="desk-proof">
        <summary>▸ Verified Holdout Proof &amp; Rule Details (<code>NEW_C</code> · zero fake signals)</summary>
        <div class="desk-proof-body">
          Strict <code>NEW_C</code> rule (<code>+DI/-DI + EMA200 + ER≥0.25 + ADX≥22 + HTF + ATR≥6×cost, SL=2×ATR</code>) — real MT5 60/40 holdout (<code>$0.40/oz</code> cost): <strong>M5</strong> OOS 68.2% / PF 2.17 (n=22, DD 4.4R) · <strong>H1</strong> OOS 57.1% / PF 1.59 (n=21, DD 4.1R) · <strong>H4</strong> OOS 72.7% / PF 3.54 (n=11, DD 2.0R) · <strong>M1 blocked</strong> (50k bars 4-TF pullback OOS PF 0.60–1.06). Swing benchmark: <strong>H4 trend_precision</strong> below (n=115, 61.7% / PF 1.94). No repainting.
        </div>
      </details>
    </section>
"""

DESK_JS = """
<script>
(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const W = 820, H = 400, PL = 12, PR = 112, PT = 18, PB = 28;
  const CW = W - PL - PR, CH = H - PT - PB;
  const FETCH_BARS = 320, MIN_VIEW = 24, DEFAULT_VIEW = 110;

  const svg = document.getElementById("desk-svg");
  if (!svg) return;
  const wrap = document.getElementById("desk-chart-wrap");
  const backdrop = document.getElementById("desk-backdrop");
  const section = document.getElementById("desk-section");
  const tip = document.getElementById("desk-tooltip");
  const a11y = document.getElementById("desk-a11y-status");
  const indStrip = document.getElementById("desk-ind-strip");
  const viewInfo = document.getElementById("desk-view-info");
  const mxRows = document.getElementById("mx-rows");
  const mxSetup = document.getElementById("mx-setup-box");
  const badge = document.getElementById("desk-live-badge");

  let activeTf = "M5";
  let showE9 = true, showE21 = true, showE50 = true, showE200 = true, showLevels = true, showFlips = true, cbMode = false, expanded = false;
  let viewCount = DEFAULT_VIEW;
  let panOffset = 0; // 0 = pinned to live right edge
  let fitSetupOnly = false;
  let hoverIdx = -1; // index within visible slice
  let hoverPrice = null;
  let lastData = null;
  let lastDesk = null;
  let isDragging = false, dragStartX = 0, dragStartOffset = 0;
  let lastPMin = 0, lastPMax = 1, lastDeskMid = null;
  const flashPrice = (id, cur, prev) => {
    const node = document.getElementById(id);
    if (!node || prev === null || cur === prev) return;
    node.classList.remove("tick-up", "tick-dn");
    void node.offsetWidth;
    node.classList.add(cur > prev ? "tick-up" : "tick-dn");
  };

  try {
    cbMode = localStorage.getItem("desk_cb_mode") === "1";
    const lvSaved = localStorage.getItem("desk_show_nearest_v2");
    if (lvSaved !== null) showLevels = lvSaved === "1";
    const flSaved = localStorage.getItem("desk_show_flips");
    if (flSaved !== null) showFlips = flSaved === "1";
  } catch {}

  const el = (t, a, txt) => {
    const n = document.createElementNS(SVG_NS, t);
    for (const [k, v] of Object.entries(a || {})) n.setAttribute(k, String(v));
    if (txt !== undefined) n.textContent = txt;
    return n;
  };
  const pillCls = t => t === "Bullish" ? "pill-bull" : (t === "Bearish" ? "pill-bear" : "pill-neut");
  const upCol = () => cbMode ? "#38bdf8" : "#10b981";
  const dnCol = () => cbMode ? "#f97316" : "#f43f5e";
  const tpBg = () => cbMode ? "#082f49" : "#064e3b";
  const slBg = () => cbMode ? "#431407" : "#4c0519";
  const fmtP = v => (v === null || v === undefined || !Number.isFinite(Number(v))) ? "—" : Number(v).toFixed(2);
  const fmtIST = iso => {
    try {
      return new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
    } catch { return String(iso || "").slice(11, 16); }
  };
  const announce = msg => { if (a11y) a11y.textContent = msg; };

  function applyThemeButtons() {
    if (section) section.classList.toggle("desk-hc", cbMode);
    const bHc = document.getElementById("tog-hc");
    if (bHc) { bHc.classList.toggle("on-hc", cbMode); bHc.setAttribute("aria-pressed", String(cbMode)); }
    const bLv = document.getElementById("tog-lv");
    if (bLv) { bLv.classList.toggle("on-lv", showLevels); bLv.setAttribute("aria-pressed", String(showLevels)); }
    const bFl = document.getElementById("tog-fl");
    if (bFl) { bFl.classList.toggle("on-fl", showFlips); bFl.setAttribute("aria-pressed", String(showFlips)); }
    const bEx = document.getElementById("desk-expand");
    if (bEx) {
      bEx.setAttribute("aria-pressed", String(expanded));
      bEx.textContent = expanded ? "✕ Close" : "⛶ Expand";
    }
    if (wrap) wrap.classList.toggle("is-expanded", expanded);
    if (backdrop) backdrop.classList.toggle("open", expanded);
  }

  function tickClock() {
    const clk = document.getElementById("rib-clock");
    if (clk) {
      const now = new Date();
      const ist = now.toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false });
      const utc = now.toISOString().slice(11, 19);
      clk.textContent = `${ist} IST · ${utc} UTC`;
    }
    const cd = document.getElementById("rib-countdown");
    if (cd && lastDesk && lastDesk.levels && lastDesk.levels.next_session_utc) {
      const remS = Math.max(0, Math.floor((Date.parse(lastDesk.levels.next_session_utc) - Date.now()) / 1000));
      const hh = String(Math.floor(remS / 3600)).padStart(2, "0");
      const mm = String(Math.floor((remS % 3600) / 60)).padStart(2, "0");
      const ss = String(remS % 60).padStart(2, "0");
      cd.textContent = `${lastDesk.levels.next_session_label || "CLOSE"} ~${hh}:${mm}:${ss}`;
    }
    const m5cd = document.getElementById("sig-m5-cd");
    if (m5cd) {
      const nowS = Math.floor(Date.now() / 1000);
      const rem5 = 300 - (nowS % 300);
      const m = String(Math.floor(rem5 / 60));
      const s = String(rem5 % 60).padStart(2, "0");
      m5cd.textContent = `${m}:${s}`;
      m5cd.classList.toggle("cd-urgent", rem5 <= 30);
    }
  }

  function getVisibleSlice(allCs) {
    const total = allCs.length;
    const cnt = Math.max(MIN_VIEW, Math.min(total, viewCount));
    const maxOff = Math.max(0, total - cnt);
    panOffset = Math.max(0, Math.min(maxOff, Math.round(panOffset)));
    const end = total - panOffset;
    const start = Math.max(0, end - cnt);
    return { cs: allCs.slice(start, end), start, end, total, cnt };
  }

  function updateTipForIndex(cs, idx) {
    if (!tip || idx < 0 || idx >= cs.length) return;
    const c = cs[idx];
    const dir = c.c >= c.o ? "Bull" : "Bear";
    const tTxt = c.live ? "LIVE" : `${fmtIST(c.t)} IST`;
    tip.innerHTML = `${c.live ? '<strong style="color:#38bdf8">LIVE</strong>' : fmtIST(c.t) + " IST"} (${dir}) · O:${c.o.toFixed(2)} H:${c.h.toFixed(2)} L:${c.l.toFixed(2)} C:<strong>${c.c.toFixed(2)}</strong> · E9:${fmtP(c.ema9)} E21:${fmtP(c.ema21)} E50:${fmtP(c.ema50)}`;
    announce(`${activeTf} ${tTxt}, ${dir}, open ${c.o.toFixed(2)}, high ${c.h.toFixed(2)}, low ${c.l.toFixed(2)}, close ${c.c.toFixed(2)}`);
  }

  function drawChart(data) {
    if (!data || !data.candles || data.candles.length < 5) return;
    const slice = getVisibleSlice(data.candles);
    const cs = slice.cs;
    const setup = data.setup;
    const tickMid = data.tick ? Number(data.tick.mid) : null;
    if (viewInfo) {
      viewInfo.textContent = `${slice.cnt} bars${panOffset > 0 ? ` · -${panOffset} back` : " · LIVE"}`;
    }

    const vals = [];
    if (fitSetupOnly && setup) {
      for (const lv of [setup.entry, setup.sl, setup.tp1, setup.tp2, setup.tp3]) {
        if (lv !== null && lv !== undefined && Number.isFinite(Number(lv))) vals.push(Number(lv));
      }
      cs.slice(-30).forEach(c => vals.push(c.l, c.h));
    } else {
      cs.forEach(c => { vals.push(c.l, c.h); });
      if (setup) {
        const ref = cs[cs.length - 1].c;
        for (const lv of [setup.entry, setup.sl, setup.tp1, setup.tp2, setup.tp3]) {
          if (lv !== null && lv !== undefined && Math.abs(lv - ref) / ref < 0.04) vals.push(lv);
        }
      }
    }
    if (tickMid !== null && Number.isFinite(tickMid) && panOffset === 0) vals.push(tickMid);
    // Include nearest above / below levels softly when close (< 1.2% from spot) so glowing cyan bands stay visible
    if (showLevels && !fitSetupOnly && lastDesk && lastDesk.levels && panOffset === 0) {
      const refC = cs[cs.length - 1].c;
      for (const nlv of [lastDesk.levels.nearest_above, lastDesk.levels.nearest_below]) {
        if (nlv && Number.isFinite(Number(nlv.price)) && Math.abs(nlv.price - refC) / refC < 0.012) {
          vals.push(Number(nlv.price));
        }
      }
    }
    let pMin = Math.min(...vals), pMax = Math.max(...vals);
    if (pMax <= pMin) pMax = pMin + 1;
    const pad = (pMax - pMin) * 0.09;
    pMin -= pad; pMax += pad;
    lastPMin = pMin; lastPMax = pMax;

    const rightSlots = panOffset === 0 ? 4 : 0;
    const xp = i => PL + (i / Math.max(1, cs.length - 1 + rightSlots)) * CW;
    const yp = p => PT + (1 - (p - pMin) / (pMax - pMin)) * CH;

    while (svg.firstChild) svg.removeChild(svg.firstChild);

    // Clip path + cyan glow filter for Nearest Levels bands
    const defs = el("defs", {});
    const clip = el("clipPath", { id: "desk-plot-clip" });
    clip.appendChild(el("rect", { x: PL, y: PT - 4, width: CW + 2, height: CH + 8 }));
    defs.appendChild(clip);
    const glow = el("filter", { id: "cyan-glow", x: "-10%", y: "-50%", width: "120%", height: "200%" });
    glow.appendChild(el("feGaussianBlur", { stdDeviation: "2.2", result: "blur" }));
    const mg = el("feMerge", {});
    mg.appendChild(el("feMergeNode", { in: "blur" }));
    mg.appendChild(el("feMergeNode", { in: "SourceGraphic" }));
    glow.appendChild(mg);
    defs.appendChild(glow);
    svg.appendChild(defs);

    // Grid
    for (let s = 0; s <= 5; s++) {
      const v = pMin + (pMax - pMin) * s / 5;
      const y = yp(v);
      svg.appendChild(el("line", { x1: PL, y1: y, x2: W - PR, y2: y, stroke: "#1c1c21", "stroke-width": 1 }));
      svg.appendChild(el("text", { x: W - PR + 7, y: y + 3.8, fill: "#94a3b8", "font-size": 10.2 }, v.toFixed(1)));
    }

    const plotG = el("g", { "clip-path": "url(#desk-plot-clip)" });
    svg.appendChild(plotG);

    // Glowing cyan NEAREST ABOVE / BELOW structural bands + subtle secondary levels
    if (showLevels && lastDesk && lastDesk.levels) {
      const lv = lastDesk.levels;
      const nAbove = lv.nearest_above;
      const nBelow = lv.nearest_below;
      const nearPrices = new Set([nAbove && nAbove.price, nBelow && nBelow.price].filter(Boolean));
      if (Array.isArray(lv.all_levels)) {
        for (const kl of lv.all_levels) {
          if (nearPrices.has(kl.price) || kl.price < pMin || kl.price > pMax) continue;
          const y = yp(kl.price);
          plotG.appendChild(el("line", { x1: PL, y1: y, x2: W - PR, y2: y, stroke: "#38bdf8", "stroke-width": 0.75, "stroke-dasharray": "5,5", opacity: 0.30 }));
          plotG.appendChild(el("text", { x: PL + 4, y: y - 3, fill: "#7dd3fc", "font-size": 8.8, "font-weight": 600, opacity: 0.55 }, `${kl.label} ${Number(kl.price).toFixed(2)}`));
        }
      }
      for (const nlv of [nAbove, nBelow]) {
        if (!nlv || nlv.price < pMin || nlv.price > pMax) continue;
        const y = yp(nlv.price);
        plotG.appendChild(el("rect", { x: PL, y: y - 3.5, width: CW, height: 7, fill: "#0ea5e9", opacity: 0.14 }));
        plotG.appendChild(el("line", { x1: PL, y1: y, x2: W - PR, y2: y, stroke: "#38bdf8", "stroke-width": 2.1, filter: "url(#cyan-glow)" }));
        const shortLbl = `${nlv.label.replace(" so far", "")} ${Number(nlv.price).toFixed(2)}`;
        const pillW = Math.min(176, Math.max(96, shortLbl.length * 6.5 + 18));
        // Anchor left so glowing cyan pill never covers the live right-edge candles
        const px = PL + 6;
        plotG.appendChild(el("rect", { x: px, y: y - 10, width: pillW, height: 20, rx: 10, fill: "#0284c7", stroke: "#7dd3fc", "stroke-width": 1.1, opacity: 0.94, filter: "url(#cyan-glow)" }));
        plotG.appendChild(el("text", { x: px + pillW / 2, y: y + 3.6, fill: "#f8fafc", "font-size": 9.8, "font-weight": 800, "text-anchor": "middle" }, shortLbl));
      }
    }

    // Index timestamps before drawing shaded R:R zone box underneath candles
    const bw = Math.max(2, Math.min(11, (CW / Math.max(1, cs.length + rightSlots)) * 0.66));
    const idxByT = new Map();
    cs.forEach((c, i) => { idxByT.set(c.t, i); });

    // Shaded Risk/Reward Zone Box (SL red, TP1-TP3 green) + active setup lines
    const pills = [];
    if (setup) {
      const cUp = upCol(), cDn = dnCol();
      const boxStartIdx = idxByT.has(setup.signal_time) ? idxByT.get(setup.signal_time) : 0;
      let boxEndIdx = cs.length - 1;
      if (Array.isArray(setup.hits) && setup.hits.length > 0) {
        const lastHit = setup.hits[setup.hits.length - 1];
        if ((lastHit.label === "SL" || lastHit.label === "BE" || lastHit.label === "TP3") && idxByT.has(lastHit.time)) {
          boxEndIdx = idxByT.get(lastHit.time);
        }
      }
      const bx1 = xp(boxStartIdx);
      const bx2 = Math.max(bx1 + 24, xp(boxEndIdx) + (panOffset === 0 ? 12 : 0));
      const bwBox = Math.min(W - PR - bx1, bx2 - bx1);
      if (bwBox > 4 && setup.entry !== null && setup.sl !== null && setup.tp3 !== null) {
        const yEnt = Math.max(PT, Math.min(H - PB, yp(setup.entry)));
        const ySl = Math.max(PT, Math.min(H - PB, yp(setup.sl)));
        const yTp3 = Math.max(PT, Math.min(H - PB, yp(setup.tp3)));
        plotG.appendChild(el("rect", {
          x: bx1, y: Math.min(yEnt, ySl), width: bwBox, height: Math.max(1, Math.abs(ySl - yEnt)),
          fill: cDn, opacity: 0.14
        }));
        plotG.appendChild(el("rect", {
          x: bx1, y: Math.min(yEnt, yTp3), width: bwBox, height: Math.max(1, Math.abs(yTp3 - yEnt)),
          fill: cUp, opacity: 0.14
        }));
      }
      const specs = [
        ["Entry", setup.entry, "#e2e8f0", "#1e293b", "3,3"],
        ["TP1", setup.tp1, cUp, tpBg(), ""],
        ["TP2", setup.tp2, cUp, tpBg(), ""],
        ["TP3", setup.tp3, cUp, tpBg(), ""],
        ["SL", setup.sl, cDn, slBg(), "4,3"],
      ];
      for (const [lbl, val, col, bg, dash] of specs) {
        if (val === null || val === undefined || val < pMin || val > pMax) continue;
        const y = yp(val);
        const la = { x1: bx1, y1: y, x2: W - PR, y2: y, stroke: col, "stroke-width": lbl === "Entry" ? 1.15 : 1.3, opacity: 0.85 };
        if (dash) la["stroke-dasharray"] = dash;
        plotG.appendChild(el("line", la));
        pills.push({ lbl: `${lbl} ${Number(val).toFixed(2)}`, y, py: y, col, bg });
      }
    }

    // Draw candlesticks on top of shaded zone box
    cs.forEach((c, i) => {
      const x = xp(i);
      const col = c.c >= c.o ? upCol() : dnCol();
      plotG.appendChild(el("line", { x1: x, y1: yp(c.h), x2: x, y2: yp(c.l), stroke: col, "stroke-width": c.live ? 1.6 : 1.1 }));
      const top = Math.min(yp(c.o), yp(c.c));
      const bh = Math.max(1.5, Math.abs(yp(c.c) - yp(c.o)));
      plotG.appendChild(el("rect", {
        x: x - bw / 2, y: top, width: bw, height: bh, fill: col, rx: 0.6,
        stroke: c.live ? "#f8fafc" : "none", "stroke-width": c.live ? 0.9 : 0
      }));
    });

    // EMAs
    const drawLine = (key, col) => {
      const pts = [];
      cs.forEach((c, i) => {
        if (c[key] !== null && c[key] !== undefined && Number.isFinite(Number(c[key]))) {
          pts.push(`${xp(i).toFixed(1)},${yp(Number(c[key])).toFixed(1)}`);
        }
      });
      if (pts.length > 1) plotG.appendChild(el("polyline", { fill: "none", stroke: col, "stroke-width": 1.45, opacity: 0.92, points: pts.join(" ") }));
    };
    if (showE9) drawLine("ema9", "#facc15");
    if (showE21) drawLine("ema21", "#38bdf8");
    if (showE50) drawLine("ema50", "#c084fc");
    if (showE200) {
      const pts = [];
      cs.forEach((c, i) => {
        if (c.ema200 !== null && c.ema200 !== undefined && Number.isFinite(Number(c.ema200))) {
          pts.push(`${xp(i).toFixed(1)},${yp(Number(c.ema200)).toFixed(1)}`);
        }
      });
      if (pts.length > 1) plotG.appendChild(el("polyline", { fill: "none", stroke: "#cbd5e1", "stroke-width": 1.35, "stroke-dasharray": "5,4", opacity: 0.78, points: pts.join(" ") }));
    }

    // Show ONLY the single latest causal Bullish/Bearish flip — when a new flip arrives, previous ones disappear
    if (showFlips && Array.isArray(data.flips) && data.flips.length > 0) {
      const visFlips = data.flips.filter(f => idxByT.has(f.time));
      const fl = visFlips.length > 0 ? visFlips[visFlips.length - 1] : null;
      if (fl) {
        const fi = idxByT.get(fl.time);
        const fx = Math.max(PL + 26, Math.min(W - PR - 26, xp(fi)));
        const isBull = fl.label === "Bullish";
        const fy = isBull ? Math.min(H - PB - 12, yp(cs[fi].l) + 18) : Math.max(PT + 12, yp(cs[fi].h) - 18);
        const bg = isBull ? "rgba(16,185,129,0.24)" : "rgba(244,63,94,0.24)";
        const bd = isBull ? upCol() : dnCol();
        plotG.appendChild(el("rect", { x: fx - 24, y: fy - 8, width: 48, height: 15, rx: 4, fill: bg, stroke: bd, "stroke-width": 0.9 }));
        plotG.appendChild(el("text", { x: fx, y: fy + 2.8, fill: "#fafafa", "font-size": 8.6, "font-weight": 800, "text-anchor": "middle" }, fl.label));
      }
    }

    // Bold verified signal badge (Bullish+ / Bearish+) & TP/BE/SL hit dots
    if (setup && idxByT.has(setup.signal_time)) {
      const si = idxByT.get(setup.signal_time);
      const sx = xp(si);
      const isBuy = setup.direction === "BUY";
      const sy = isBuy ? Math.min(H - PB - 14, yp(cs[si].l) + 18) : Math.max(PT + 14, yp(cs[si].h) - 18);
      const scol = isBuy ? upCol() : dnCol();
      const txt = isBuy ? "Bullish+" : "Bearish+";
      plotG.appendChild(el("rect", { x: sx - 28, y: sy - 9, width: 56, height: 18, rx: 5, fill: scol, stroke: "#f8fafc", "stroke-width": 0.9 }));
      plotG.appendChild(el("text", { x: sx, y: sy + 3.4, fill: "#070b14", "font-size": 9.8, "font-weight": 900, "text-anchor": "middle" }, txt));
    }
    if (setup && Array.isArray(setup.hits)) {
      for (const h of setup.hits) {
        if (!idxByT.has(h.time)) continue;
        const hi = idxByT.get(h.time);
        const hx = xp(hi), hy = yp(h.price);
        const hcol = (h.label === "SL") ? dnCol() : (h.label === "BE" ? "#facc15" : upCol());
        plotG.appendChild(el("circle", { cx: hx, cy: hy, r: 4, fill: hcol, stroke: "#070b14", "stroke-width": 1 }));
        plotG.appendChild(el("text", { x: hx - 9, y: hy + (h.label === "SL" ? -7 : 13), fill: "#f8fafc", "font-size": 9.5, "font-weight": 800 }, h.label));
      }
    }

    // Live price line + pulsing beacon + pill
    if (tickMid !== null && Number.isFinite(tickMid) && tickMid >= pMin && tickMid <= pMax) {
      const ly = yp(tickMid);
      plotG.appendChild(el("line", { x1: PL, y1: ly, x2: W - PR, y2: ly, stroke: "#f8fafc", "stroke-width": 1.1, "stroke-dasharray": "2,2", opacity: 0.75 }));
      if (panOffset === 0 && cs.length > 0) {
        const lx = xp(cs.length - 1);
        plotG.appendChild(el("circle", { cx: lx, cy: ly, r: 4.2, fill: "#38bdf8", opacity: 0.85, class: "live-pulse-ring" }));
        plotG.appendChild(el("circle", { cx: lx, cy: ly, r: 3.4, fill: "#f8fafc", stroke: "#0ea5e9", "stroke-width": 1.2 }));
      }
      pills.push({ lbl: tickMid.toFixed(2), y: ly, py: ly, col: "#0b0f19", bg: "#f8fafc", bold: true });
    }

    // Crosshair (vertical + horizontal + floating price pill)
    if (hoverIdx >= 0 && hoverIdx < cs.length) {
      const cx = xp(hoverIdx);
      plotG.appendChild(el("line", { x1: cx, y1: PT, x2: cx, y2: H - PB, stroke: "#94a3b8", "stroke-width": 1, "stroke-dasharray": "3,3" }));
      plotG.appendChild(el("circle", { cx, cy: yp(cs[hoverIdx].c), r: 3.5, fill: "#f8fafc", stroke: "#0b0f19", "stroke-width": 1 }));
    }
    if (hoverPrice !== null && Number.isFinite(hoverPrice) && hoverPrice >= pMin && hoverPrice <= pMax) {
      const hy = yp(hoverPrice);
      plotG.appendChild(el("line", { x1: PL, y1: hy, x2: W - PR, y2: hy, stroke: "#64748b", "stroke-width": 0.9, "stroke-dasharray": "3,3" }));
      svg.appendChild(el("rect", { x: W - PR + 2, y: hy - 9, width: 64, height: 18, rx: 3, fill: "#334155" }));
      svg.appendChild(el("text", { x: W - PR + 6, y: hy + 3.8, fill: "#f8fafc", "font-size": 10, "font-weight": 700 }, hoverPrice.toFixed(2)));
    }

    // De-overlap right-axis pills within SVG height
    pills.sort((a, b) => a.py - b.py);
    for (let i = 1; i < pills.length; i++) {
      if (pills[i].py - pills[i - 1].py < 18) pills[i].py = pills[i - 1].py + 18;
    }
    const maxPy = H - 10;
    for (let i = pills.length - 1; i >= 0; i--) {
      if (pills[i].py > maxPy) pills[i].py = maxPy;
      if (i > 0 && pills[i].py - pills[i - 1].py < 18) pills[i - 1].py = pills[i].py - 18;
    }
    for (const p of pills) {
      svg.appendChild(el("rect", { x: W - PR + 2, y: p.py - 8.5, width: 106, height: 17, rx: 4, fill: p.bg, stroke: p.bold ? "#f8fafc" : p.col, "stroke-width": 1 }));
      svg.appendChild(el("text", { x: W - PR + 7, y: p.py + 3.6, fill: p.col, "font-size": 9.8, "font-weight": 800 }, p.lbl));
    }

    // X-axis times (IST)
    const ticks = [0, Math.floor(cs.length / 3), Math.floor(2 * cs.length / 3), cs.length - 1];
    for (const idx of ticks) {
      if (!cs[idx]) continue;
      const x = xp(idx);
      const anc = idx === 0 ? "start" : (idx === cs.length - 1 ? "end" : "middle");
      const lbl = cs[idx].live ? "LIVE" : new Date(cs[idx].t).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false });
      svg.appendChild(el("text", { x, y: H - 7, fill: cs[idx].live ? "#38bdf8" : "#94a3b8", "font-size": 10.2, "font-weight": cs[idx].live ? 700 : 400, "text-anchor": anc }, lbl));
    }

    const lastC = cs[cs.length - 1];
    svg.setAttribute("aria-label", `${activeTf} XAUUSD chart showing ${cs.length} candles, trend ${data.trend}, last close ${lastC.c.toFixed(2)}.${setup ? ` Setup ${setup.direction} ${setup.status} Entry ${setup.entry}, SL ${setup.sl}, TP1 ${setup.tp1}.` : ""}`);
  }

  function renderSetupBox(setup, tf, gate, verifiedNote) {
    if (!mxSetup) return;
    let chipsHtml = "";
    if (gate && Array.isArray(gate.checks)) {
      chipsHtml = `<div class="gate-grid">` + gate.checks.map(ch =>
        `<span class="gate-chip ${ch.ok ? "gate-ok" : "gate-no"}" title="${ch.label}: ${ch.detail}">${ch.ok ? "✓" : "✗"} ${ch.label}</span>`
      ).join("") + `</div>`;
    }
    const noteHtml = verifiedNote ? `<div class="muted" style="font-size:0.65rem;margin-top:4px;line-height:1.3;">${verifiedNote}</div>` : "";
    if (gate && gate.enabled === false) {
      mxSetup.innerHTML =
        `<div style="color:#fca5a5;font-weight:800;margin-bottom:2px;">${tf} SIGNALS BLOCKED</div>` +
        `<div class="muted" style="font-size:0.7rem;">No verified edge after spread. Switch to <strong>M5</strong>, <strong>H1</strong>, or <strong>H4</strong>.</div>` +
        chipsHtml + noteHtml;
      return;
    }
    if (!setup) {
      mxSetup.innerHTML =
        `<div style="display:flex;justify-content:space-between;gap:6px;margin-bottom:2px;"><strong>${tf} WAIT</strong><span style="color:#facc15;font-weight:700;font-size:0.68rem;">NO TRADE</span></div>` +
        `<div class="muted" style="font-size:0.69rem;">No high-confidence NEW_C setup passed all filters recently.</div>` +
        chipsHtml + noteHtml;
      return;
    }
    const dc = setup.direction === "BUY" ? upCol() : dnCol();
    mxSetup.innerHTML =
      `<div style="display:flex;justify-content:space-between;gap:6px;margin-bottom:3px;"><strong style="color:${dc}">${tf} ${setup.direction}</strong><span style="color:#facc15;font-weight:700;white-space:nowrap;">${setup.status}</span></div>` +
      `<div>Entry: <strong>${fmtP(setup.entry)}</strong> · SL: <span style="color:${dnCol()}">${fmtP(setup.sl)}</span></div>` +
      `<div>TP1: <span style="color:${upCol()}">${fmtP(setup.tp1)}</span> · TP2: <span style="color:${upCol()}">${fmtP(setup.tp2)}</span></div>` +
      `<div>TP3: <span style="color:${upCol()}">${fmtP(setup.tp3)}</span></div>` +
      `<div class="muted" style="font-size:0.66rem;margin-top:2px;">${fmtIST(setup.signal_time)} IST (closed bar)</div>` +
      chipsHtml + noteHtml;
  }

  function redraw() {
    if (lastData) drawChart(lastData);
  }

  function zoomBy(factor) {
    fitSetupOnly = false;
    viewCount = Math.max(MIN_VIEW, Math.min(FETCH_BARS, Math.round(viewCount * factor)));
    hoverIdx = -1;
    redraw();
    announce(`Zoomed to ${viewCount} candles`);
  }

  function panBy(delta) {
    panOffset = Math.max(0, panOffset + delta);
    hoverIdx = -1;
    redraw();
    announce(panOffset === 0 ? "Returned to live edge" : `Panned ${panOffset} candles back`);
  }

  function fitSetup() {
    fitSetupOnly = true;
    panOffset = 0;
    viewCount = 48;
    hoverIdx = -1;
    redraw();
    announce("Zoomed tightly to active trade setup");
  }

  function resetView() {
    fitSetupOnly = false;
    panOffset = 0;
    viewCount = DEFAULT_VIEW;
    hoverIdx = -1;
    hoverPrice = null;
    redraw();
    announce("Reset chart to default 110 live candles");
  }

  const wrapPlaceholder = document.createComment("desk-chart-home");
  function toggleExpand(forceState) {
    expanded = typeof forceState === "boolean" ? forceState : !expanded;
    if (wrap) {
      if (expanded) {
        if (backdrop && backdrop.parentNode !== document.body) document.body.appendChild(backdrop);
        if (wrap.parentNode !== document.body && wrap.parentNode) {
          wrap.parentNode.insertBefore(wrapPlaceholder, wrap);
          document.body.appendChild(wrap);
        }
        document.body.style.overflow = "hidden";
      } else {
        if (wrapPlaceholder.parentNode) {
          wrapPlaceholder.parentNode.insertBefore(wrap, wrapPlaceholder);
          wrapPlaceholder.parentNode.removeChild(wrapPlaceholder);
        }
        document.body.style.overflow = "";
      }
    }
    applyThemeButtons();
    if (expanded) svg.focus();
    redraw();
  }

  async function loadCandles() {
    if (window.location.protocol === "file:") return;
    try {
      const res = await fetch(`/api/candles?tf=${encodeURIComponent(activeTf)}&count=${FETCH_BARS}`, { cache: "no-store" });
      const data = await res.json();
      if (!res.ok || data.error) throw new Error(data.error || "MT5 error");
      lastData = data;
      drawChart(data);
      renderSetupBox(data.setup, activeTf, data.gate, data.verified_note);
      if (indStrip && data.indicators) {
        const i = data.indicators;
        indStrip.textContent = `${activeTf} · ${data.trend} · RSI ${i.rsi ?? "—"} · MACD ${i.macd_hist ?? "—"} · ADX ${i.adx ?? "—"} · ER ${i.er ?? "—"} · ATR $${i.atr ?? "—"}`;
      }
      if (badge) {
        badge.className = data.tick && !data.tick.stale ? "badge badge-live" : "badge badge-stale";
        badge.textContent = data.tick && !data.tick.stale ? "LIVE MT5" : "STALE";
      }
    } catch {
      if (badge) { badge.className = "badge badge-stale"; badge.textContent = "OFFLINE"; }
    }
  }

  async function loadDesk() {
    if (window.location.protocol === "file:") return;
    try {
      const res = await fetch("/api/desk", { cache: "no-store" });
      const d = await res.json();
      if (!res.ok || d.error) return;
      lastDesk = d;
      const lv = d.levels || {};
      const setT = (id, v) => { const n = document.getElementById(id); if (n) n.textContent = v; };
      setT("rib-london", lv.london && lv.london.high ? `${lv.london.high.toFixed(2)} / ${lv.london.low.toFixed(2)}` : "—");
      setT("rib-pd", lv.pdh ? `${lv.pdh.toFixed(2)} / ${lv.pdl.toFixed(2)}` : "—");
      setT("rib-pw", lv.pwh ? `${lv.pwh.toFixed(2)} / ${lv.pwl.toFixed(2)}` : "—");
      setT("rib-24h", lv.range_24h !== null && lv.range_24h !== undefined ? `$${lv.range_24h.toFixed(2)}` : "—");
      setT("rib-dxy", d.dxy_live && d.dxy_live.value ? Number(d.dxy_live.value).toFixed(3) : "—");
      setT("rib-session", lv.active_session || "—");

      const posEl = document.getElementById("mx-cur-pos");
      const trdEl = document.getElementById("mx-cur-trend");
      if (posEl) { posEl.textContent = d.current_position; posEl.className = "mx-pill " + pillCls(d.current_position); }
      if (trdEl) { trdEl.textContent = d.current_trend; trdEl.className = "mx-pill " + pillCls(d.current_trend); }

      if (mxRows && Array.isArray(d.matrix)) {
        mxRows.innerHTML = d.matrix.map(r =>
          `<button type="button" class="mx-row" data-tf="${r.timeframe}" aria-label="Switch chart to ${r.timeframe}, ${r.trend}, RSI ${r.rsi ?? 'N/A'}">` +
          `<span style="color:${r.timeframe === activeTf ? '#facc15' : '#cbd5e1'};font-weight:${r.timeframe === activeTf ? 800 : 600};">${r.timeframe} <span style="font-size:0.66rem;color:#94a3b8;">${r.rsi !== null ? 'R' + r.rsi : ''}</span></span>` +
          `<span class="mx-pill ${pillCls(r.trend)}">${r.trend}</span></button>`
        ).join("");
        mxRows.querySelectorAll(".mx-row[data-tf]").forEach(row => {
          row.addEventListener("click", () => switchTf(row.getAttribute("data-tf")));
        });
      }

      const mid = d.tick ? Number(d.tick.mid) : null;
      setT("mm-sup", lv.low_24h ? `$${lv.low_24h.toFixed(2)}` : "—");
      setT("mm-sup-d", (lv.low_24h && mid !== null) ? `$${(mid - lv.low_24h).toFixed(2)} below spot` : "—");
      setT("mm-res", lv.high_24h ? `$${lv.high_24h.toFixed(2)}` : "—");
      setT("mm-res-d", (lv.high_24h && mid !== null) ? `$${(lv.high_24h - mid).toFixed(2)} above spot` : "—");
      setT("mm-spot", mid !== null ? `$${mid.toFixed(2)}` : "—");
      if (mid !== null) {
        flashPrice("mm-spot", mid, lastDeskMid);
        flashPrice("live-hero-price", mid, lastDeskMid);
        lastDeskMid = mid;
      }
      setT("mm-spread", d.tick ? `Bid ${d.tick.bid.toFixed(2)} · Ask ${d.tick.ask.toFixed(2)} · Spr $${d.tick.spread.toFixed(2)}` : "—");
      setT("mm-rpos", d.range_pos_pct !== null && d.range_pos_pct !== undefined ? `${d.range_pos_pct.toFixed(1)}%` : "—");
      const rf = document.getElementById("mm-rfill");
      if (rf && d.range_pos_pct !== null && d.range_pos_pct !== undefined) rf.style.width = `${d.range_pos_pct}%`;

      // Populate NEAREST LEVELS readout
      const na = lv.nearest_above, nb = lv.nearest_below;
      setT("nl-above-p", na ? na.price.toFixed(2) : "—");
      setT("nl-below-p", nb ? nb.price.toFixed(2) : "—");
      setT("nl-gap", lv.level_gap !== null && lv.level_gap !== undefined ? `$${lv.level_gap.toFixed(2)}` : "—");
      setT("nl-above-l", na ? na.label : "No level above");
      setT("nl-above-d", na ? `+$${na.dist.toFixed(2)}` : "—");
      setT("nl-below-l", nb ? nb.label : "No level below");
      setT("nl-below-d", nb ? `-$${nb.dist.toFixed(2)}` : "—");
      setT("nl-med", (lv.range_24h !== null && lv.median_range_15d !== null) ? `$${lv.range_24h.toFixed(0)} / $${lv.median_range_15d.toFixed(0)}` : (lv.range_24h !== null ? `$${lv.range_24h.toFixed(0)}` : "—"));

      // Populate NEXT SIGNAL / LAST SIGNALS / GOLD TREND / BUYERS-SELLERS panel
      const sp = d.signal_panel || {};
      const nl = sp.next_levels || {};
      setT("sig-buy-above", nl.buy_above ? nl.buy_above.toFixed(2) : "—");
      setT("sig-buy-dist", nl.buy_dist !== null && nl.buy_dist !== undefined ? `${nl.buy_dist.toFixed(2)} away` : "—");
      setT("sig-sell-below", nl.sell_below ? nl.sell_below.toFixed(2) : "—");
      setT("sig-sell-dist", nl.sell_dist !== null && nl.sell_dist !== undefined ? `${nl.sell_dist.toFixed(2)} away` : "—");

      const lastBox = document.getElementById("sig-last-list");
      if (lastBox) {
        const list = Array.isArray(sp.last_signals) ? sp.last_signals : [];
        if (list.length === 0) {
          lastBox.innerHTML = `<div class="muted" style="font-size:0.72rem;">No strict NEW_C setups in last 900 M5 bars (~3d).</div>`;
        } else {
          lastBox.innerHTML = list.map(it => {
            const isBuy = it.direction === "BUY";
            const dCol = isBuy ? "#10b981" : "#f43f5e";
            const pCol = it.pnl >= 0 ? "#10b981" : "#f43f5e";
            const sign = it.pnl >= 0 ? "+" : "";
            return `<div class="sig-item"><span style="color:${dCol};font-weight:800;">${isBuy ? "▲ Buy" : "▼ Sell"}</span><strong style="color:#fafafa;">${Number(it.entry).toFixed(2)}</strong><span style="color:${pCol};font-weight:700;font-size:0.7rem;">${it.status} ${sign}${Number(it.pnl).toFixed(2)}</span></div>`;
          }).join("");
        }
      }

      const trStrip = document.getElementById("sig-trend-strip");
      if (trStrip && Array.isArray(d.matrix)) {
        const want = ["M1", "M5", "M15", "H1", "H4"];
        const map = {};
        d.matrix.forEach(r => { map[r.timeframe] = r; });
        trStrip.innerHTML = want.map(tf => {
          const r = map[tf] || { trend: "Neutral" };
          const arrow = r.trend === "Bullish" ? "▲" : (r.trend === "Bearish" ? "▼" : "◆");
          const col = r.trend === "Bullish" ? "#10b981" : (r.trend === "Bearish" ? "#f43f5e" : "#f59e0b");
          const short = tf.replace("M", "M");
          return `<button type="button" class="sig-t-tile" data-tf="${tf}" aria-label="${tf} ${r.trend}"><span>${short}</span><span style="color:${col};font-size:0.86rem;">${arrow}</span></button>`;
        }).join("");
        trStrip.querySelectorAll(".sig-t-tile[data-tf]").forEach(btn => {
          btn.addEventListener("click", () => switchTf(btn.getAttribute("data-tf")));
        });
      }

      const f15 = sp.pressure_15m || { buy_pct: 50, sell_pct: 50 };
      const f1h = sp.pressure_1h || { buy_pct: 50, sell_pct: 50 };
      setT("sig-b15", `${f15.buy_pct}% Buy`);
      setT("sig-s15", `${f15.sell_pct}% Sell`);
      const bar15 = document.getElementById("sig-flow-15m");
      if (bar15) bar15.style.width = `${f15.buy_pct}%`;
      setT("sig-b1h", `${f1h.buy_pct}% Buy`);
      setT("sig-s1h", `${f1h.sell_pct}% Sell`);
      const bar1h = document.getElementById("sig-flow-1h");
      if (bar1h) bar1h.style.width = `${f1h.buy_pct}%`;

      tickClock();
      if (showLevels) redraw();
    } catch {}
  }

  function switchTf(tf) {
    if (!tf) return;
    activeTf = tf;
    panOffset = 0;
    hoverIdx = -1;
    fitSetupOnly = false;
    document.querySelectorAll("#desk-tf-bar .tf-btn").forEach(b => {
      const on = b.getAttribute("data-tf") === tf;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", String(on));
    });
    announce(`Switched chart to ${tf}`);
    loadCandles();
  }

  document.querySelectorAll("#desk-tf-bar .tf-btn").forEach(b => {
    b.addEventListener("click", () => switchTf(b.getAttribute("data-tf")));
  });

  const bindTog = (id, cls, getter, setter, extra) => {
    const btn = document.getElementById(id);
    if (!btn) return;
    btn.addEventListener("click", () => {
      const nv = !getter();
      setter(nv);
      btn.classList.toggle(cls, nv);
      btn.setAttribute("aria-pressed", String(nv));
      if (extra) extra(nv);
      redraw();
    });
  };
  bindTog("tog-e9", "on-e9", () => showE9, v => showE9 = v);
  bindTog("tog-e21", "on-e21", () => showE21, v => showE21 = v);
  bindTog("tog-e50", "on-e50", () => showE50, v => showE50 = v);
  bindTog("tog-e200", "on-e200", () => showE200, v => showE200 = v);
  bindTog("tog-lv", "on-lv", () => showLevels, v => showLevels = v, v => {
    try { localStorage.setItem("desk_show_nearest_v2", v ? "1" : "0"); } catch {}
  });
  bindTog("tog-fl", "on-fl", () => showFlips, v => showFlips = v, v => {
    try { localStorage.setItem("desk_show_flips", v ? "1" : "0"); } catch {}
  });
  bindTog("tog-hc", "on-hc", () => cbMode, v => cbMode = v, v => {
    try { localStorage.setItem("desk_cb_mode", v ? "1" : "0"); } catch {}
    applyThemeButtons();
    if (lastData) renderSetupBox(lastData.setup, activeTf, lastData.gate, lastData.verified_note);
  });

  const on = (id, fn) => { const n = document.getElementById(id); if (n) n.addEventListener("click", fn); };
  on("desk-zoom-in", () => zoomBy(0.7));
  on("desk-zoom-out", () => zoomBy(1.4));
  on("desk-pan-left", () => panBy(18));
  on("desk-pan-right", () => panBy(-18));
  on("desk-fit-setup", fitSetup);
  on("desk-reset", resetView);
  on("desk-expand", () => toggleExpand());
  if (backdrop) backdrop.addEventListener("click", () => toggleExpand(false));

  // Mouse wheel zoom
  svg.addEventListener("wheel", ev => {
    if (!lastData) return;
    ev.preventDefault();
    zoomBy(ev.deltaY < 0 ? 0.82 : 1.22);
  }, { passive: false });

  // Pointer drag pan
  svg.addEventListener("pointerdown", ev => {
    if (!lastData || ev.button !== 0) return;
    isDragging = true;
    dragStartX = ev.clientX;
    dragStartOffset = panOffset;
    svg.classList.add("is-panning");
    try { svg.setPointerCapture(ev.pointerId); } catch {}
  });
  svg.addEventListener("pointermove", ev => {
    if (!lastData || !lastData.candles) return;
    const r = svg.getBoundingClientRect();
    const slice = getVisibleSlice(lastData.candles);
    if (isDragging) {
      const dx = ev.clientX - dragStartX;
      const barPx = (r.width * (CW / W)) / Math.max(1, slice.cs.length);
      panOffset = dragStartOffset + Math.round(dx / Math.max(2, barPx));
      redraw();
      return;
    }
    const sx = ((ev.clientX - r.left) / r.width) * W;
    const sy = ((ev.clientY - r.top) / r.height) * H;
    const rightSlots = panOffset === 0 ? 4 : 0;
    hoverIdx = Math.max(0, Math.min(slice.cs.length - 1, Math.round(((sx - PL) / CW) * (slice.cs.length - 1 + rightSlots))));
    hoverPrice = lastPMin + (1 - Math.max(0, Math.min(1, (sy - PT) / CH))) * (lastPMax - lastPMin);
    updateTipForIndex(slice.cs, hoverIdx);
    drawChart(lastData);
  });
  const endDrag = ev => {
    if (!isDragging) return;
    isDragging = false;
    svg.classList.remove("is-panning");
    try { svg.releasePointerCapture(ev.pointerId); } catch {}
  };
  svg.addEventListener("pointerup", endDrag);
  svg.addEventListener("pointercancel", endDrag);
  svg.addEventListener("dblclick", resetView);
  svg.addEventListener("mouseleave", () => {
    hoverIdx = -1;
    hoverPrice = null;
    if (tip) tip.textContent = "Hover or focus chart + use ←/→ for IST time, OHLC, EMA 9/21/50 · Wheel to zoom · Drag to pan.";
    redraw();
  });

  // Keyboard accessibility
  svg.addEventListener("keydown", ev => {
    if (!lastData || !lastData.candles) return;
    const slice = getVisibleSlice(lastData.candles);
    if (ev.key === "ArrowLeft") {
      ev.preventDefault();
      if (ev.shiftKey) panBy(12);
      else {
        hoverIdx = hoverIdx < 0 ? slice.cs.length - 1 : Math.max(0, hoverIdx - 1);
        updateTipForIndex(slice.cs, hoverIdx);
        drawChart(lastData);
      }
    } else if (ev.key === "ArrowRight") {
      ev.preventDefault();
      if (ev.shiftKey) panBy(-12);
      else {
        hoverIdx = hoverIdx < 0 ? 0 : Math.min(slice.cs.length - 1, hoverIdx + 1);
        updateTipForIndex(slice.cs, hoverIdx);
        drawChart(lastData);
      }
    } else if (ev.key === "+" || ev.key === "=") { ev.preventDefault(); zoomBy(0.75); }
    else if (ev.key === "-" || ev.key === "_") { ev.preventDefault(); zoomBy(1.33); }
    else if (ev.key === "r" || ev.key === "R" || ev.key === "0") { ev.preventDefault(); resetView(); }
    else if (ev.key === "f" || ev.key === "F") { ev.preventDefault(); fitSetup(); }
    else if (ev.key === "e" || ev.key === "E") { ev.preventDefault(); toggleExpand(); }
    else if (ev.key === "Escape" && expanded) { ev.preventDefault(); toggleExpand(false); }
  });
  document.addEventListener("keydown", ev => {
    if (ev.key === "Escape" && expanded) toggleExpand(false);
  });

  applyThemeButtons();
  tickClock();
  setInterval(tickClock, 1000);
  loadCandles();
  loadDesk();
  setInterval(loadCandles, 3000);
  setInterval(loadDesk, 8000);
})();
</script>
"""
