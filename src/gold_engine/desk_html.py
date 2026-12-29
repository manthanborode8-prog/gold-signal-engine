"""Pro Live Desk HTML/CSS/JS component: session ribbon, M1..D1 matrix, live TF switcher, EMA9/21/50, TP1/2/3."""

from __future__ import annotations

DESK_CSS = """
    .desk-ribbon {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;
      background: #0d1320; border: 1px solid var(--border); border-radius: 12px;
      padding: 9px 14px; margin-bottom: 14px; font-size: 0.78rem;
    }
    .rib-group { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
    .rib-item strong { color: #f8fafc; font-weight: 700; }
    .rib-lbl { color: #64748b; text-transform: uppercase; letter-spacing: 0.04em; font-size: 0.68rem; margin-right: 4px; }
    .desk-grid {
      display: grid; grid-template-columns: minmax(0, 1fr) 238px; gap: 12px; align-items: stretch;
    }
    @media (max-width: 820px) { .desk-grid { grid-template-columns: 1fr; } }
    .desk-chart-wrap {
      background: #070b14; border: 1px solid var(--border); border-radius: 12px;
      padding: 10px; display: flex; flex-direction: column; gap: 8px;
    }
    .desk-toolbar {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px;
    }
    .tf-bar { display: flex; flex-wrap: wrap; gap: 4px; }
    .tf-btn {
      background: #111827; color: #94a3b8; border: 1px solid #1f2937; border-radius: 6px;
      padding: 4px 9px; font-size: 0.74rem; font-weight: 700; cursor: pointer;
    }
    .tf-btn.active { background: #eab308; color: #0b0f19; border-color: #eab308; }
    .ind-btn {
      background: #111827; color: #94a3b8; border: 1px solid #1f2937; border-radius: 6px;
      padding: 3px 8px; font-size: 0.7rem; font-weight: 700; cursor: pointer;
    }
    .ind-btn.on-e9 { color: #facc15; border-color: #facc15; }
    .ind-btn.on-e21 { color: #38bdf8; border-color: #38bdf8; }
    .ind-btn.on-e50 { color: #c084fc; border-color: #c084fc; }
    .desk-matrix {
      background: #070b14; border: 1px solid var(--border); border-radius: 12px;
      padding: 10px 12px; display: flex; flex-direction: column; gap: 6px;
    }
    .mx-title { font-size: 0.72rem; font-weight: 800; letter-spacing: 0.06em; color: #cbd5e1; text-transform: uppercase; border-bottom: 1px solid #1e293b; padding-bottom: 5px; }
    .mx-row {
      display: flex; align-items: center; justify-content: space-between; font-size: 0.77rem;
      padding: 3px 4px; border-radius: 6px; cursor: pointer;
    }
    .mx-row:hover { background: #111827; }
    .mx-pill {
      padding: 2px 9px; border-radius: 5px; font-size: 0.7rem; font-weight: 700; min-width: 62px; text-align: center;
    }
    .pill-bull { background: rgba(34,197,94,0.22); color: #4ade80; border: 1px solid rgba(34,197,94,0.45); }
    .pill-bear { background: rgba(239,68,68,0.22); color: #f87171; border: 1px solid rgba(239,68,68,0.45); }
    .pill-neut { background: rgba(234,179,8,0.18); color: #facc15; border: 1px solid rgba(234,179,8,0.35); }
    .mx-setup-box {
      margin-top: auto; padding: 8px 9px; border-radius: 8px; background: #0d1320;
      border: 1px solid #1f2937; font-size: 0.73rem; line-height: 1.45;
    }
    .market-map {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px;
      margin-top: 12px; padding: 10px 12px; border-radius: 10px; background: #0d1320; border: 1px solid var(--border);
    }
    .mm-lbl { color: #64748b; font-size: 0.68rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; }
    .mm-val { font-size: 1.05rem; font-weight: 800; margin-top: 1px; }
    .range-track { height: 5px; background: #1e293b; border-radius: 99px; overflow: hidden; margin-top: 5px; }
    .range-fill { height: 100%; background: linear-gradient(90deg, #22c55e, #eab308, #ef4444); }
"""

DESK_HTML = """
    <div class="desk-ribbon">
      <div class="rib-group">
        <span class="rib-item"><span class="rib-lbl">London</span><strong id="rib-london">—</strong></span>
        <span class="rib-item"><span class="rib-lbl">Prev Day</span><strong id="rib-pd">—</strong></span>
        <span class="rib-item"><span class="rib-lbl">Prev Week</span><strong id="rib-pw">—</strong></span>
        <span class="rib-item"><span class="rib-lbl">24H Range</span><strong id="rib-24h">—</strong></span>
      </div>
      <div class="rib-group">
        <span id="rib-session" class="badge badge-info">—</span>
        <span id="rib-clock" style="font-variant-numeric:tabular-nums;color:#cbd5e1;font-weight:700;">—</span>
      </div>
    </div>

    <section class="card" style="padding:14px;">
      <div class="section-head" style="margin-bottom:10px;">
        <h2>Live MT5 Pro Desk — Chart, EMA 9/21/50 &amp; TP1/TP2/TP3 Levels</h2>
        <span id="desk-ind-strip" class="muted">Connecting to local MT5 /api/candles...</span>
      </div>
      <div class="desk-grid">
        <div class="desk-chart-wrap">
          <div class="desk-toolbar">
            <div class="tf-bar" id="desk-tf-bar">
              <button type="button" class="tf-btn" data-tf="M1">M1</button>
              <button type="button" class="tf-btn active" data-tf="M5">M5</button>
              <button type="button" class="tf-btn" data-tf="M15">M15</button>
              <button type="button" class="tf-btn" data-tf="M30">M30</button>
              <button type="button" class="tf-btn" data-tf="H1">H1</button>
              <button type="button" class="tf-btn" data-tf="H4">H4</button>
              <button type="button" class="tf-btn" data-tf="D1">D1</button>
            </div>
            <div style="display:flex;gap:4px;align-items:center;">
              <button type="button" id="tog-e9" class="ind-btn on-e9">EMA 9</button>
              <button type="button" id="tog-e21" class="ind-btn on-e21">EMA 21</button>
              <button type="button" id="tog-e50" class="ind-btn on-e50">EMA 50</button>
              <span id="desk-live-badge" class="badge badge-info" style="font-size:0.65rem;padding:2px 7px;">MT5</span>
            </div>
          </div>
          <svg id="desk-svg" viewBox="0 0 760 365" style="width:100%;height:auto;display:block;cursor:crosshair;background:#070b14;border-radius:8px;" role="img" aria-label="Live MT5 multi-timeframe candlestick chart"></svg>
          <div id="desk-tooltip" class="muted" style="font-size:0.74rem;min-height:18px;">Hover any candle for IST time, OHLC, and EMA 9/21/50.</div>
        </div>

        <aside class="desk-matrix">
          <div class="mx-title">MTF Trend Matrix</div>
          <div class="mx-row" style="cursor:default;"><span style="color:#cbd5e1;font-weight:700;">Current Position</span><span id="mx-cur-pos" class="mx-pill pill-neut">—</span></div>
          <div class="mx-row" style="cursor:default;border-bottom:1px solid #1e293b;padding-bottom:6px;margin-bottom:2px;"><span style="color:#cbd5e1;font-weight:700;">Current Trend</span><span id="mx-cur-trend" class="mx-pill pill-neut">—</span></div>
          <div id="mx-rows" style="display:flex;flex-direction:column;gap:4px;"></div>
          <div id="mx-setup-box" class="mx-setup-box muted">Loading latest causal Entry / SL / TP1 / TP2 / TP3 setup...</div>
        </aside>
      </div>

      <div class="market-map">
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
      <div class="muted" style="margin-top:6px;font-size:0.71rem;">Note: Fast desk rule (EMA 9/21/50 + MACD + RSI + ADX≥18) is for live momentum/levels only — real MT5 test (<code>$0.15</code> spread): M5 <strong>54.3%</strong> / PF 1.17 (1mo only), M15 47.4% / PF 0.99, H1 45.4% / PF 0.90. Validated swing engine is <strong>H4 trend_precision</strong> below (61.7% / PF 1.94). TP1=1R · TP2=2R · TP3=3R from closed candles (no repainting).</div>
    </section>
"""

DESK_JS = """
<script>
(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const W = 760, H = 365, PL = 10, PR = 98, PT = 18, PB = 26;
  const CW = W - PL - PR, CH = H - PT - PB;

  const svg = document.getElementById("desk-svg");
  if (!svg) return;
  const tip = document.getElementById("desk-tooltip");
  const indStrip = document.getElementById("desk-ind-strip");
  const mxRows = document.getElementById("mx-rows");
  const mxSetup = document.getElementById("mx-setup-box");
  const badge = document.getElementById("desk-live-badge");

  let activeTf = "M5";
  let showE9 = true, showE21 = true, showE50 = true;
  let lastData = null;

  const el = (t, a, txt) => {
    const n = document.createElementNS(SVG_NS, t);
    for (const [k, v] of Object.entries(a || {})) n.setAttribute(k, String(v));
    if (txt !== undefined) n.textContent = txt;
    return n;
  };
  const pillCls = t => t === "Bullish" ? "pill-bull" : (t === "Bearish" ? "pill-bear" : "pill-neut");
  const fmtP = v => (v === null || v === undefined || !Number.isFinite(Number(v))) ? "—" : Number(v).toFixed(2);
  const fmtIST = iso => {
    try {
      return new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
    } catch { return String(iso || "").slice(11, 16); }
  };

  function tickClock() {
    const clk = document.getElementById("rib-clock");
    if (!clk) return;
    const now = new Date();
    const ist = now.toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false });
    const utc = now.toISOString().slice(11, 19);
    clk.textContent = `${ist} IST · ${utc} UTC`;
  }

  function drawChart(data, hoverIdx = -1) {
    if (!data || !data.candles || data.candles.length < 5) return;
    const cs = data.candles;
    const setup = data.setup;
    const tickMid = data.tick ? Number(data.tick.mid) : null;

    const vals = [];
    cs.forEach(c => { vals.push(c.l, c.h); });
    if (setup) {
      for (const lv of [setup.entry, setup.sl, setup.tp1, setup.tp2, setup.tp3]) {
        if (lv !== null && lv !== undefined && Math.abs(lv - cs[cs.length - 1].c) / cs[cs.length - 1].c < 0.04) vals.push(lv);
      }
    }
    if (tickMid !== null && Number.isFinite(tickMid)) vals.push(tickMid);
    let pMin = Math.min(...vals), pMax = Math.max(...vals);
    if (pMax <= pMin) pMax = pMin + 1;
    const pad = (pMax - pMin) * 0.08;
    pMin -= pad; pMax += pad;

    const xp = i => PL + (i / (cs.length - 1)) * CW;
    const yp = p => PT + (1 - (p - pMin) / (pMax - pMin)) * CH;

    while (svg.firstChild) svg.removeChild(svg.firstChild);

    // Subtle grid
    for (let s = 0; s <= 5; s++) {
      const v = pMin + (pMax - pMin) * s / 5;
      const y = yp(v);
      svg.appendChild(el("line", { x1: PL, y1: y, x2: W - PR, y2: y, stroke: "#131c2e", "stroke-width": 1 }));
      svg.appendChild(el("text", { x: W - PR + 6, y: y + 3.5, fill: "#475569", "font-size": 9.5 }, v.toFixed(1)));
    }

    // Active causal setup horizontal lines (Entry, SL, TP1, TP2, TP3)
    const pills = [];
    if (setup) {
      const specs = [
        ["Entry", setup.entry, "#cbd5e1", "#1e293b", "3,3"],
        ["TP1", setup.tp1, "#4ade80", "#052e16", ""],
        ["TP2", setup.tp2, "#22c55e", "#052e16", ""],
        ["TP3", setup.tp3, "#16a34a", "#052e16", ""],
        ["SL", setup.sl, "#f87171", "#450a0a", "4,3"],
      ];
      for (const [lbl, val, col, bg, dash] of specs) {
        if (val === null || val === undefined || val < pMin || val > pMax) continue;
        const y = yp(val);
        const lineAttrs = { x1: PL, y1: y, x2: W - PR, y2: y, stroke: col, "stroke-width": lbl === "Entry" ? 1 : 1.15, opacity: 0.78 };
        if (dash) lineAttrs["stroke-dasharray"] = dash;
        svg.appendChild(el("line", lineAttrs));
        pills.push({ lbl: `${lbl} ${Number(val).toFixed(2)}`, y, py: y, col, bg });
      }
    }

    // Candlesticks
    const bw = Math.max(2, Math.min(6.2, (CW / cs.length) * 0.64));
    const idxByT = new Map();
    cs.forEach((c, i) => {
      idxByT.set(c.t, i);
      const x = xp(i);
      const col = c.c >= c.o ? "#22c55e" : "#ef4444";
      svg.appendChild(el("line", { x1: x, y1: yp(c.h), x2: x, y2: yp(c.l), stroke: col, "stroke-width": c.live ? 1.5 : 1 }));
      const top = Math.min(yp(c.o), yp(c.c));
      const bh = Math.max(1.4, Math.abs(yp(c.c) - yp(c.o)));
      svg.appendChild(el("rect", {
        x: x - bw / 2, y: top, width: bw, height: bh, fill: col, rx: 0.5,
        stroke: c.live ? "#f8fafc" : "none", "stroke-width": c.live ? 0.8 : 0
      }));
    });

    // EMA overlays
    const drawLine = (key, col) => {
      const pts = [];
      cs.forEach((c, i) => {
        if (c[key] !== null && c[key] !== undefined && c[key] >= pMin && c[key] <= pMax) pts.push(`${xp(i).toFixed(1)},${yp(c[key]).toFixed(1)}`);
      });
      if (pts.length > 2) svg.appendChild(el("polyline", { fill: "none", stroke: col, "stroke-width": 1.35, opacity: 0.9, points: pts.join(" ") }));
    };
    if (showE9) drawLine("ema9", "#facc15");
    if (showE21) drawLine("ema21", "#38bdf8");
    if (showE50) drawLine("ema50", "#c084fc");

    // Causal signal entry & TP1/TP2/TP3/SL hit markers
    if (setup && idxByT.has(setup.signal_time)) {
      const si = idxByT.get(setup.signal_time);
      const sx = xp(si);
      const sy = setup.direction === "BUY" ? yp(cs[si].l) + 12 : yp(cs[si].h) - 12;
      const scol = setup.direction === "BUY" ? "#22c55e" : "#ef4444";
      const pts = setup.direction === "BUY"
        ? `${sx},${sy - 7} ${sx - 5},${sy + 2} ${sx + 5},${sy + 2}`
        : `${sx},${sy + 7} ${sx - 5},${sy - 2} ${sx + 5},${sy - 2}`;
      svg.appendChild(el("polygon", { points: pts, fill: scol }));
    }
    if (setup && Array.isArray(setup.hits)) {
      for (const h of setup.hits) {
        if (!idxByT.has(h.time)) continue;
        const hi = idxByT.get(h.time);
        const hx = xp(hi), hy = yp(h.price);
        const hcol = h.label === "SL" ? "#ef4444" : "#22c55e";
        svg.appendChild(el("circle", { cx: hx, cy: hy, r: 3.6, fill: hcol, stroke: "#070b14", "stroke-width": 1 }));
        svg.appendChild(el("text", { x: hx - 9, y: hy + (h.label === "SL" ? -6 : 12), fill: "#f8fafc", "font-size": 8.5, "font-weight": 800 }, h.label));
      }
    }

    // Live price line + white pill
    if (tickMid !== null && Number.isFinite(tickMid) && tickMid >= pMin && tickMid <= pMax) {
      const ly = yp(tickMid);
      svg.appendChild(el("line", { x1: PL, y1: ly, x2: W - PR, y2: ly, stroke: "#f8fafc", "stroke-width": 1, "stroke-dasharray": "2,2", opacity: 0.7 }));
      pills.push({ lbl: tickMid.toFixed(2), y: ly, py: ly, col: "#0b0f19", bg: "#f8fafc", bold: true });
    }

  // De-overlap right-axis pills within SVG height
    pills.sort((a, b) => a.py - b.py);
    for (let i = 1; i < pills.length; i++) {
      if (pills[i].py - pills[i - 1].py < 17) pills[i].py = pills[i - 1].py + 17;
    }
    const maxPy = H - 10;
    for (let i = pills.length - 1; i >= 0; i--) {
      if (pills[i].py > maxPy) pills[i].py = maxPy;
      if (i > 0 && pills[i].py - pills[i - 1].py < 17) pills[i - 1].py = pills[i].py - 17;
    }
    for (const p of pills) {
      svg.appendChild(el("rect", { x: W - PR + 2, y: p.py - 8, width: 92, height: 16, rx: 4, fill: p.bg, stroke: p.bold ? "#f8fafc" : p.col, "stroke-width": 0.9 }));
      svg.appendChild(el("text", { x: W - PR + 7, y: p.py + 3.2, fill: p.col, "font-size": 9.2, "font-weight": 800 }, p.lbl));
    }

    if (hoverIdx >= 0 && hoverIdx < cs.length) {
      const x = xp(hoverIdx);
      svg.appendChild(el("line", { x1: x, y1: PT, x2: x, y2: H - PB, stroke: "#64748b", "stroke-width": 0.9, "stroke-dasharray": "3,3" }));
    }

    // X-axis times (IST)
    for (const idx of [0, Math.floor(cs.length / 3), Math.floor(2 * cs.length / 3), cs.length - 1]) {
      const x = xp(idx);
      const anc = idx === 0 ? "start" : (idx === cs.length - 1 ? "end" : "middle");
      const lbl = (cs[idx].live) ? "LIVE" : new Date(cs[idx].t).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false });
      svg.appendChild(el("text", { x, y: H - 7, fill: cs[idx].live ? "#38bdf8" : "#64748b", "font-size": 9.5, "font-weight": cs[idx].live ? 700 : 400, "text-anchor": anc }, lbl));
    }
  }

  function renderSetupBox(setup, tf) {
    if (!mxSetup) return;
    if (!setup) {
      mxSetup.innerHTML = `<strong>${tf} Setup:</strong> No recent EMA/MACD signal in last 90 bars.`;
      return;
    }
    const dc = setup.direction === "BUY" ? "#4ade80" : "#f87171";
    mxSetup.innerHTML =
      `<div style="display:flex;justify-content:space-between;margin-bottom:3px;"><strong style="color:${dc}">${tf} ${setup.direction}</strong><span style="color:#facc15;font-weight:700">${setup.status}</span></div>` +
      `<div>Entry: <strong>${fmtP(setup.entry)}</strong> · SL: <span style="color:#f87171">${fmtP(setup.sl)}</span></div>` +
      `<div>TP1: <span style="color:#4ade80">${fmtP(setup.tp1)}</span> · TP2: <span style="color:#4ade80">${fmtP(setup.tp2)}</span></div>` +
      `<div>TP3: <span style="color:#4ade80">${fmtP(setup.tp3)}</span></div>` +
      `<div class="muted" style="font-size:0.66rem;margin-top:2px;">${fmtIST(setup.signal_time)} IST (closed bar)</div>`;
  }

  async function loadCandles() {
    if (window.location.protocol === "file:") return;
    try {
      const res = await fetch(`/api/candles?tf=${encodeURIComponent(activeTf)}&count=110`, { cache: "no-store" });
      const data = await res.json();
      if (!res.ok || data.error) throw new Error(data.error || "MT5 error");
      lastData = data;
      drawChart(data);
      renderSetupBox(data.setup, activeTf);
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
      const lv = d.levels || {};
      const setT = (id, v) => { const n = document.getElementById(id); if (n) n.textContent = v; };
      setT("rib-london", lv.london && lv.london.high ? `${lv.london.high.toFixed(2)} / ${lv.london.low.toFixed(2)}` : "—");
      setT("rib-pd", lv.pdh ? `${lv.pdh.toFixed(2)} / ${lv.pdl.toFixed(2)}` : "—");
      setT("rib-pw", lv.pwh ? `${lv.pwh.toFixed(2)} / ${lv.pwl.toFixed(2)}` : "—");
      setT("rib-24h", lv.range_24h !== null && lv.range_24h !== undefined ? `$${lv.range_24h.toFixed(2)}` : "—");
      setT("rib-session", lv.active_session || "—");

      const posEl = document.getElementById("mx-cur-pos");
      const trdEl = document.getElementById("mx-cur-trend");
      if (posEl) { posEl.textContent = d.current_position; posEl.className = "mx-pill " + pillCls(d.current_position); }
      if (trdEl) { trdEl.textContent = d.current_trend; trdEl.className = "mx-pill " + pillCls(d.current_trend); }

      if (mxRows && Array.isArray(d.matrix)) {
        mxRows.innerHTML = d.matrix.map(r =>
          `<div class="mx-row" data-tf="${r.timeframe}">` +
          `<span style="color:${r.timeframe === activeTf ? '#facc15' : '#94a3b8'};font-weight:${r.timeframe === activeTf ? 800 : 600};">${r.timeframe} <span style="font-size:0.65rem;color:#475569;">${r.rsi !== null ? 'R' + r.rsi : ''}</span></span>` +
          `<span class="mx-pill ${pillCls(r.trend)}">${r.trend}</span></div>`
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
      setT("mm-spread", d.tick ? `Bid ${d.tick.bid.toFixed(2)} · Ask ${d.tick.ask.toFixed(2)} · Spr $${d.tick.spread.toFixed(2)}` : "—");
      setT("mm-rpos", d.range_pos_pct !== null && d.range_pos_pct !== undefined ? `${d.range_pos_pct.toFixed(1)}%` : "—");
      const rf = document.getElementById("mm-rfill");
      if (rf && d.range_pos_pct !== null && d.range_pos_pct !== undefined) rf.style.width = `${d.range_pos_pct}%`;
    } catch {}
  }

  function switchTf(tf) {
    if (!tf) return;
    activeTf = tf;
    document.querySelectorAll("#desk-tf-bar .tf-btn").forEach(b => b.classList.toggle("active", b.getAttribute("data-tf") === tf));
    loadCandles();
  }

  document.querySelectorAll("#desk-tf-bar .tf-btn").forEach(b => {
    b.addEventListener("click", () => switchTf(b.getAttribute("data-tf")));
  });
  const bindTog = (id, cls, getter, setter) => {
    const btn = document.getElementById(id);
    if (!btn) return;
    btn.addEventListener("click", () => {
      const nv = !getter();
      setter(nv);
      btn.classList.toggle(cls, nv);
      if (lastData) drawChart(lastData);
    });
  };
  bindTog("tog-e9", "on-e9", () => showE9, v => showE9 = v);
  bindTog("tog-e21", "on-e21", () => showE21, v => showE21 = v);
  bindTog("tog-e50", "on-e50", () => showE50, v => showE50 = v);

  svg.addEventListener("mousemove", ev => {
    if (!lastData || !lastData.candles || !tip) return;
    const cs = lastData.candles;
    const r = svg.getBoundingClientRect();
    const sx = ((ev.clientX - r.left) / r.width) * W;
    const idx = Math.max(0, Math.min(cs.length - 1, Math.round(((sx - PL) / CW) * (cs.length - 1))));
    const c = cs[idx];
    tip.innerHTML = `${c.live ? '<strong style="color:#38bdf8">LIVE</strong>' : fmtIST(c.t)} IST · O:${c.o.toFixed(2)} H:${c.h.toFixed(2)} L:${c.l.toFixed(2)} C:<strong>${c.c.toFixed(2)}</strong> · E9:${fmtP(c.ema9)} E21:${fmtP(c.ema21)} E50:${fmtP(c.ema50)}`;
    drawChart(lastData, idx);
  });
  svg.addEventListener("mouseleave", () => {
    if (tip) tip.textContent = "Hover any candle for IST time, OHLC, and EMA 9/21/50.";
    if (lastData) drawChart(lastData, -1);
  });

  tickClock();
  setInterval(tickClock, 1000);
  loadCandles();
  loadDesk();
  setInterval(loadCandles, 3000);
  setInterval(loadDesk, 8000);
})();
</script>
"""
