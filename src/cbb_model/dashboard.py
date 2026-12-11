"""Self-contained interactive Men's College Basketball (NCAAB) Edge Desk HTML Dashboard.

Matches the dark-glass visual system of the NBA (`/`) and NFL (`/nfl`) dashboards, includes the
unified `NBA | NFL | CBB` navigation switcher, live Railway backend sync (`/api/cbb/live` and
`/api/cbb/state`), Kalshi & Novig execution links, Open->Current Steam Status badges, clickable
Buy Out removal on confirmed positions whose edge flips/vanishes, and the full 4-season
walk-forward backtest audit.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_cbb_dashboard_html(
    payload: dict[str, Any],
    *,
    out_path: str | Path | None = None,
) -> Path | str:
    """Render self-contained interactive Men's CBB Spreads & Over/Unders Edge Desk HTML."""
    data_json = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="theme-color" content="#0a0f1a" />
  <title>Men's CBB Edge Desk — Spreads, Over/Unders &amp; Backtest Audit</title>
  <style>
    :root {{
      --bg: #0a0f1a;
      --panel: #111827;
      --panel-2: #0f172a;
      --border: rgba(148, 163, 184, 0.16);
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --emerald: #10b981;
      --amber: #f59e0b;
      --rose: #f43f5e;
      --purple: #a855f7;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at top right, rgba(56,189,248,0.08), transparent 40%), var(--bg);
      color: var(--text);
      line-height: 1.45;
      -webkit-font-smoothing: antialiased;
    }}
    .container {{ max-width: 1260px; margin: 0 auto; padding: 14px 14px 48px; }}
    .stack-lg {{ display: flex; flex-direction: column; gap: 14px; }}
    .panel {{
      background: linear-gradient(180deg, rgba(17,24,39,0.96), rgba(15,23,42,0.96));
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 16px;
      box-shadow: 0 10px 30px rgba(0,0,0,0.35);
    }}
    .hdr-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }}
    .hdr-title {{ margin: 4px 0 0; font-size: 22px; font-weight: 800; letter-spacing: -0.02em; }}
    .segmented {{
      display: inline-flex;
      background: rgba(15,23,42,0.95);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 3px;
      gap: 3px;
    }}
    .seg-btn {{
      padding: 5px 12px;
      border-radius: 7px;
      font-size: 12px;
      font-weight: 700;
      color: var(--muted);
      text-decoration: none;
      transition: all .15s;
    }}
    .seg-btn[data-active="true"] {{
      background: rgba(56,189,248,0.18);
      color: #e0f2fe;
      border: 1px solid rgba(56,189,248,0.38);
    }}
    .badge-row {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
    .badge {{
      display: inline-flex; align-items: center; gap: 5px;
      padding: 3px 9px; border-radius: 999px;
      font-size: 11px; font-weight: 700; letter-spacing: 0.01em;
      border: 1px solid var(--border); background: rgba(30,41,59,0.65); color: #cbd5e1;
    }}
    .badge-sky {{ background: rgba(56,189,248,0.15); color: #bae6fd; border-color: rgba(56,189,248,0.35); }}
    .badge-green {{ background: rgba(16,185,129,0.16); color: #a7f3d0; border-color: rgba(16,185,129,0.4); }}
    .badge-amber {{ background: rgba(245,158,11,0.16); color: #fde68a; border-color: rgba(245,158,11,0.4); }}
    .badge-rose {{ background: rgba(244,63,94,0.18); color: #fecdd3; border-color: rgba(244,63,94,0.45); }}
    .badge-purple {{ background: rgba(168,85,247,0.18); color: #e9d5ff; border-color: rgba(168,85,247,0.45); }}
    .badge-buyout {{
      background: rgba(244,63,94,0.22); color: #ffe4e6; border-color: rgba(244,63,94,0.65);
      cursor: pointer; animation: pulseBorder 2s infinite;
    }}
    @keyframes pulseBorder {{
      0%,100% {{ box-shadow: 0 0 0 0 rgba(244,63,94,0.4); }}
      50% {{ box-shadow: 0 0 0 5px rgba(244,63,94,0); }}
    }}
    .btn {{
      border: 1px solid var(--border);
      background: rgba(30,41,59,0.8);
      color: var(--text);
      padding: 7px 13px;
      border-radius: 10px;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
      transition: all .15s;
      text-decoration: none;
      display: inline-flex; align-items: center; gap: 5px;
    }}
    .btn:hover {{ border-color: rgba(56,189,248,0.5); background: rgba(30,41,59,1); }}
    .btn-primary {{ background: linear-gradient(135deg, #0284c7, #2563eb); border-color: rgba(56,189,248,0.5); color: #fff; }}
    .btn-emerald {{ background: rgba(16,185,129,0.18); border-color: rgba(16,185,129,0.5); color: #a7f3d0; }}
    .btn-purple {{ background: rgba(168,85,247,0.20); border-color: rgba(168,85,247,0.55); color: #f3e8ff; }}
    .btn-rose {{ background: rgba(244,63,94,0.20); border-color: rgba(244,63,94,0.55); color: #ffe4e6; }}
    .select, .input {{
      background: rgba(15,23,42,0.95);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 7px 11px;
      font-size: 12px;
      font-weight: 600;
      outline: none;
    }}
    .nav-bar {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--border); }}
    .tabs {{ display: flex; gap: 6px; flex-wrap: wrap; }}
    .tab-btn {{
      background: transparent; color: var(--muted); border: 1px solid transparent;
      padding: 7px 13px; border-radius: 10px; font-size: 13px; font-weight: 700; cursor: pointer;
      display: inline-flex; align-items: center; gap: 7px;
    }}
    .tab-btn[data-active="true"] {{
      background: rgba(56,189,248,0.14); color: #e0f2fe; border-color: rgba(56,189,248,0.38);
    }}
    .tab-count {{
      background: rgba(148,163,184,0.16); padding: 1px 7px; border-radius: 999px; font-size: 11px;
    }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 10px; }}
    .kpi {{
      background: rgba(15,23,42,0.85); border: 1px solid var(--border); border-radius: 12px; padding: 12px;
    }}
    .kpi-label {{ font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; font-weight: 700; }}
    .kpi-val {{ font-size: 20px; font-weight: 800; margin-top: 3px; font-variant-numeric: tabular-nums; }}
    .kpi-sub {{ font-size: 11px; color: var(--muted); margin-top: 2px; }}
    .filter-bar {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 12px; }}
    .chip {{
      padding: 5px 11px; border-radius: 999px; border: 1px solid var(--border);
      background: rgba(15,23,42,0.8); color: var(--muted); font-size: 12px; font-weight: 700; cursor: pointer;
    }}
    .chip[data-active="true"] {{ background: rgba(56,189,248,0.18); color: #e0f2fe; border-color: rgba(56,189,248,0.45); }}
    .cards-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 12px; }}
    .card {{
      background: rgba(15,23,42,0.92);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px;
      display: flex; flex-direction: column; gap: 10px;
    }}
    .card.strong {{ border-color: rgba(16,185,129,0.5); box-shadow: 0 0 0 1px rgba(16,185,129,0.15); }}
    .card.play {{ border-color: rgba(56,189,248,0.42); }}
    .card.confirmed {{ border-color: rgba(168,85,247,0.65); background: rgba(30,20,52,0.55); }}
    .card.buyout-warn {{ border-color: rgba(244,63,94,0.8); background: rgba(65,15,28,0.45); }}
    .card-hdr {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }}
    .matchup {{ font-size: 15px; font-weight: 800; }}
    .subline {{ font-size: 11px; color: var(--muted); margin-top: 2px; }}
    .metrics-row {{
      display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px;
      background: rgba(2,6,23,0.55); border: 1px solid rgba(148,163,184,0.12);
      border-radius: 10px; padding: 8px;
    }}
    .m-cell {{ display: flex; flex-direction: column; }}
    .m-lbl {{ font-size: 10px; color: var(--muted); text-transform: uppercase; font-weight: 700; }}
    .m-val {{ font-size: 13px; font-weight: 800; font-variant-numeric: tabular-nums; }}
    .exch-box {{
      display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;
      background: rgba(30,41,59,0.55); border: 1px solid rgba(148,163,184,0.14);
      border-radius: 10px; padding: 8px 10px; font-size: 12px;
    }}
    .table-wrap {{ overflow-x: auto; border-radius: 12px; border: 1px solid var(--border); }}
    table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
    th, td {{ padding: 9px 10px; text-align: left; border-bottom: 1px solid rgba(148,163,184,0.12); white-space: nowrap; }}
    th {{ background: rgba(15,23,42,0.98); color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; cursor: pointer; }}
    tr:hover td {{ background: rgba(30,41,59,0.45); }}
    .num {{ font-variant-numeric: tabular-nums; }}
    .pos {{ color: #34d399; font-weight: 800; }}
    .neg {{ color: #fb7185; font-weight: 800; }}
    .warn {{ color: #fbbf24; font-weight: 800; }}
    .muted {{ color: var(--muted); }}
    .hidden {{ display: none !important; }}
    .toast {{
      margin-top: 10px; padding: 8px 12px; border-radius: 10px; font-size: 12px; font-weight: 700;
      background: rgba(56,189,248,0.16); color: #e0f2fe; border: 1px solid rgba(56,189,248,0.38);
    }}
    @media (max-width: 640px) {{
      .cards-grid {{ grid-template-columns: 1fr; }}
      .metrics-row {{ grid-template-columns: repeat(2, 1fr); }}
    }}
  </style>
  <script src="/push-ui.js?v=1" defer></script>
</head>
<body>
  <div class="container stack-lg">
    <header class="panel">
      <div class="hdr-top">
        <div>
          <div class="badge-row" style="margin-bottom: 6px;">
            <nav class="segmented" aria-label="Sport Switcher">
              <a href="/" class="seg-btn" data-active="false">NBA</a>
              <a href="/nfl" class="seg-btn" data-active="false">NFL</a>
              <a href="/cbb" class="seg-btn" data-active="true">CBB</a>
            </nav>
            <span id="hdr-model-badge" class="badge badge-sky">Men's D1 Spreads &amp; Over/Unders</span>
          </div>
          <h1 class="hdr-title">Men's College Basketball Edge Desk</h1>
          <div class="badge-row" style="margin-top: 6px;">
            <span id="hdr-slate-pill" class="badge badge-green">Loading slate...</span>
            <span id="hdr-exch-pill" class="badge badge-purple">Kalshi + Novig</span>
            <span id="hdr-buyout-pill" class="badge badge-buyout hidden" onclick="switchTab('tracker')">0 Buy Out Alerts</span>
            <span id="hdr-updated" class="subline num"></span>
          </div>
        </div>
        <div class="badge-row">
          <button id="btn-push-alerts" type="button" class="btn" title="Configure instant push notifications for NBA, NFL, CBB &amp; Buy Out alerts">🔔 Alerts</button>
          <select id="venueSelect" class="select" aria-label="Execution Venue">
            <option value="best">Best Exchange (Kalshi/Novig)</option>
            <option value="novig">Novig Priority</option>
            <option value="kalshi">Kalshi Priority</option>
          </select>
          <button id="btn-refresh" type="button" class="btn btn-primary" onclick="refreshLiveData(true)">Refresh Live Odds</button>
        </div>
      </div>

      <div id="toast" class="toast hidden"></div>

      <div class="nav-bar">
        <nav class="tabs" aria-label="CBB Sections">
          <button type="button" class="tab-btn" data-tab="card" data-active="true" onclick="switchTab('card')">
            <span>Today's Plays</span><span id="cnt-card" class="tab-count num">0</span>
          </button>
          <button type="button" class="tab-btn" data-tab="slate" data-active="false" onclick="switchTab('slate')">
            <span>Full D1 Slate</span><span id="cnt-slate" class="tab-count num">0</span>
          </button>
          <button type="button" class="tab-btn" data-tab="tracker" data-active="false" onclick="switchTab('tracker')">
            <span>Tracked Bets &amp; CLV</span><span id="cnt-tracker" class="tab-count num">0</span>
          </button>
          <button type="button" class="tab-btn" data-tab="backtest" data-active="false" onclick="switchTab('backtest')">
            <span>4-Season Backtest Audit</span><span id="cnt-bt" class="tab-count num">18.9K</span>
          </button>
        </nav>
        <div class="subline">Early-line edge model: +0.5 to +1.5 pts CLV · 0.25x Kelly capped at 2.5%</div>
      </div>
    </header>

    <!-- TAB 1: TODAY'S PLAYS -->
    <section id="sec-card" class="panel">
      <div class="kpi-grid" id="card-kpis" style="margin-bottom: 14px;"></div>
      <div class="filter-bar">
        <button class="chip" data-filter="mkt" data-val="all" data-active="true" onclick="setFilter('mkt','all')">All Markets</button>
        <button class="chip" data-filter="mkt" data-val="TOTAL" data-active="false" onclick="setFilter('mkt','TOTAL')">Over/Unders</button>
        <button class="chip" data-filter="mkt" data-val="SPREAD" data-active="false" onclick="setFilter('mkt','SPREAD')">Spreads</button>
        <button class="chip" data-filter="tier" data-val="actionable" data-active="true" onclick="setFilter('tier','actionable')">Strong + Play</button>
        <button class="chip" data-filter="tier" data-val="all" data-active="false" onclick="setFilter('tier','all')">Include Leans</button>
        <button class="chip" data-filter="steam" data-val="all" data-active="true" onclick="setFilter('steam','all')">Any Steam</button>
        <button class="chip" data-filter="steam" data-val="fresh" data-active="false" onclick="setFilter('steam','fresh')">Fresh Line Only</button>
        <button class="chip" data-filter="bpi" data-val="all" data-active="true" onclick="setFilter('bpi','all')">All BPI</button>
        <button class="chip" data-filter="bpi" data-val="confirmed" data-active="false" onclick="setFilter('bpi','confirmed')">BPI Confirmed</button>
        <button class="chip" data-filter="conf" data-val="all" data-active="true" onclick="setFilter('conf','all')">All D1</button>
        <button class="chip" data-filter="conf" data-val="high" data-active="false" onclick="setFilter('conf','high')">High-Major</button>
        <button class="chip" data-filter="conf" data-val="mid" data-active="false" onclick="setFilter('conf','mid')">Mid/Low-Major</button>
        <input id="search-input" class="input" type="search" placeholder="Search team (e.g. Duke, Gonzaga)..." oninput="renderAll()" style="min-width: 210px; margin-left: auto;" />
      </div>
      <div id="plays-grid" class="cards-grid"></div>
    </section>

    <!-- TAB 2: FULL D1 SLATE -->
    <section id="sec-slate" class="panel hidden">
      <div class="filter-bar">
        <span class="subline" style="font-weight:700;">All scheduled NCAA Men's D1 games with point-in-time Ridge AdjEM/Tempo projections &amp; live lines</span>
        <input id="slate-search" class="input" type="search" placeholder="Filter matchup..." oninput="renderSlateTable()" style="margin-left:auto; min-width:220px;" />
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date / Status</th>
              <th>Matchup</th>
              <th>Tier</th>
              <th>AdjEM (A vs H)</th>
              <th>Proj Pace</th>
              <th>Mkt Spread (Open)</th>
              <th>Model Spread</th>
              <th>Spread EV</th>
              <th>Mkt Total (Open)</th>
              <th>Model Total</th>
              <th>Total EV</th>
              <th>Exchanges</th>
            </tr>
          </thead>
          <tbody id="slate-tbody"></tbody>
        </table>
      </div>
    </section>

    <!-- TAB 3: TRACKED BETS & CLV -->
    <section id="sec-tracker" class="panel hidden">
      <div class="kpi-grid" id="tracker-kpis" style="margin-bottom: 14px;"></div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Matchup</th>
              <th>Market / Pick</th>
              <th>Venue</th>
              <th>Entry Line / Odds</th>
              <th>Current / Close</th>
              <th>CLV</th>
              <th>Status / Action</th>
            </tr>
          </thead>
          <tbody id="tracker-tbody"></tbody>
        </table>
      </div>
    </section>

    <!-- TAB 4: WALK-FORWARD BACKTEST AUDIT -->
    <section id="sec-backtest" class="panel hidden">
      <div class="kpi-grid" id="bt-kpis" style="margin-bottom: 14px;"></div>
      <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 14px;">
        <div>
          <h3 style="margin: 0 0 8px; font-size: 14px;">Opening-Line Edge Buckets (Spreads — 2024–2027 Walk-Forward)</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>EV Bucket</th><th>Bets</th><th>W-L</th><th>ATS % (95% CI)</th><th>ROI (-110)</th><th>ROI (0% Exch)</th><th>Open→Close CLV</th></tr></thead>
              <tbody id="bt-spread-tbody"></tbody>
            </table>
          </div>
        </div>
        <div>
          <h3 style="margin: 0 0 8px; font-size: 14px;">Opening-Line Edge Buckets (Over/Unders — 2024–2027 Walk-Forward)</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>EV Bucket</th><th>Bets</th><th>W-L</th><th>O/U % (95% CI)</th><th>ROI (-110)</th><th>ROI (0% Exch)</th><th>Open→Close CLV</th></tr></thead>
              <tbody id="bt-total-tbody"></tbody>
            </table>
          </div>
        </div>
      </div>

      <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 14px; margin-top: 16px;">
        <div>
          <h3 style="margin: 0 0 8px; font-size: 14px;">Season-by-Season Stability (EV ≥ 2.5% vs Opening Line)</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Season</th><th>Spread W%</th><th>Spread ROI(0%)</th><th>Spread CLV</th><th>Total W%</th><th>Total ROI(0%)</th><th>Total CLV</th></tr></thead>
              <tbody id="bt-season-tbody"></tbody>
            </table>
          </div>
        </div>
        <div>
          <h3 style="margin: 0 0 8px; font-size: 14px;">Accuracy (MAE / RMSE) &amp; Honest Closing-Line Benchmark</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Benchmark</th><th>Games / Bets</th><th>MAE</th><th>RMSE / Win%</th><th>Note</th></tr></thead>
              <tbody id="bt-acc-tbody"></tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  </div>

  <script>
    const EMBEDDED_PAYLOAD = {data_json};
    let SLATE = EMBEDDED_PAYLOAD;
    let TRACKER_STATE = {{ tracked_bets: [], deleted_ids: [] }};
    let ACTIVE_TAB = "card";
    const FILTERS = {{ mkt: "all", tier: "actionable", steam: "all", bpi: "all", conf: "all" }};
    const STORAGE_KEY = "cbb_edge_desk_tracked_v1";

    function cbbHeaders() {{
      const h = {{ "Content-Type": "application/json" }};
      try {{
        const pin = sessionStorage.getItem("nba_props_pin") || localStorage.getItem("nba_props_pin") || sessionStorage.getItem("nba_dashboard_pin") || localStorage.getItem("nba_dashboard_pin") || "";
        if (pin) h["X-App-Pin"] = pin;
      }} catch (_e) {{}}
      return h;
    }}

    function esc(s) {{
      return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
    }}
    function fmtPct(v, d=1) {{ return (v == null || isNaN(v)) ? "—" : (Number(v) * 100).toFixed(d) + "%"; }}
    function fmtSign(v, d=1) {{ return (v == null || isNaN(v)) ? "—" : ((Number(v) >= 0 ? "+" : "") + Number(v).toFixed(d)); }}
    function fmtOdds(v) {{ return (v == null || isNaN(v)) ? "—" : (Number(v) > 0 ? "+" + Math.round(v) : String(Math.round(v))); }}
    function showToast(msg, ms=3500) {{
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.classList.remove("hidden");
      clearTimeout(window._toastTimer);
      window._toastTimer = setTimeout(() => el.classList.add("hidden"), ms);
    }}

    function loadLocalState() {{
      try {{
        const raw = localStorage.getItem(STORAGE_KEY);
        if (raw) {{
          const parsed = JSON.parse(raw);
          if (parsed && Array.isArray(parsed.tracked_bets)) {{
            TRACKER_STATE = {{
              tracked_bets: parsed.tracked_bets,
              deleted_ids: Array.isArray(parsed.deleted_ids) ? parsed.deleted_ids : [],
            }};
          }}
        }}
      }} catch (_e) {{}}
    }}

    async function saveTrackerState() {{
      try {{ localStorage.setItem(STORAGE_KEY, JSON.stringify(TRACKER_STATE)); }} catch (_e) {{}}
      if (window.location.protocol.startsWith("http")) {{
        try {{
          await fetch("/api/cbb/state", {{
            method: "POST",
            credentials: "same-origin",
            headers: cbbHeaders(),
            body: JSON.stringify(TRACKER_STATE),
          }});
        }} catch (_e) {{}}
      }}
    }}

    async function fetchServerState() {{
      if (!window.location.protocol.startsWith("http")) return;
      try {{
        const r = await fetch("/api/cbb/state", {{ cache: "no-store", credentials: "same-origin", headers: cbbHeaders() }});
        if (r.ok) {{
          const data = await r.json();
          if (data && Array.isArray(data.tracked_bets)) {{
            TRACKER_STATE = {{
              tracked_bets: data.tracked_bets,
              deleted_ids: Array.isArray(data.deleted_ids) ? data.deleted_ids : [],
            }};
            try {{ localStorage.setItem(STORAGE_KEY, JSON.stringify(TRACKER_STATE)); }} catch (_e) {{}}
          }}
        }}
      }} catch (_e) {{}}
    }}

    async function refreshLiveData(userInitiated=false) {{
      const btn = document.getElementById("btn-refresh");
      if (userInitiated && btn) {{ btn.disabled = true; btn.textContent = "Refreshing..."; }}
      try {{
        if (window.location.protocol.startsWith("http")) {{
          const r = await fetch("/api/cbb/live" + (userInitiated ? "?refresh=true" : ""), {{
            cache: "no-store",
            credentials: "same-origin",
            headers: cbbHeaders(),
          }});
          if (r.ok) {{
            const live = await r.json();
            if (live && Array.isArray(live.games) && live.games.length > 0) {{
              SLATE = live;
              if (userInitiated) showToast("Refreshed " + live.n_games + " D1 games (BPI: " + (live.n_bpi_matched || 0) + ", Kalshi: " + (live.n_kalshi_matched || 0) + ", Novig: " + (live.n_novig_matched || 0) + ")");
            }}
          }}
        }}
        await fetchServerState();
      }} catch (_e) {{
        if (userInitiated) showToast("Using cached slate (live refresh unavailable)");
      }} finally {{
        if (btn) {{ btn.disabled = false; btn.textContent = "Refresh Live Odds"; }}
        renderAll();
      }}
    }}

    function switchTab(tab) {{
      ACTIVE_TAB = tab;
      document.querySelectorAll(".tab-btn").forEach(b => b.setAttribute("data-active", b.dataset.tab === tab ? "true" : "false"));
      ["card","slate","tracker","backtest"].forEach(id => {{
        const el = document.getElementById("sec-" + id);
        if (el) el.classList.toggle("hidden", id !== tab);
      }});
      renderAll();
    }}

    function setFilter(group, val) {{
      FILTERS[group] = val;
      document.querySelectorAll(`.chip[data-filter="${{group}}"]`).forEach(c => {{
        c.setAttribute("data-active", c.dataset.val === val ? "true" : "false");
      }});
      renderPlays();
    }}

    function buildPlayItems() {{
      const items = [];
      const games = SLATE.games || [];
      for (const g of games) {{
        if (g.state === "post") continue;
        if (g.spread_rec) {{
          items.push({{
            id: `cbb_${{g.game_id}}_SPREAD`,
            game: g,
            market: "SPREAD",
            rec: g.spread_rec,
            kalshi: g.kalshi_spread || null,
            novig: g.novig_spread || null,
          }});
        }}
        if (g.total_rec) {{
          items.push({{
            id: `cbb_${{g.game_id}}_TOTAL`,
            game: g,
            market: "TOTAL",
            rec: g.total_rec,
            kalshi: g.kalshi_total || null,
            novig: g.novig_total || null,
          }});
        }}
      }}
      items.sort((a, b) => bestEvForItem(b) - bestEvForItem(a));
      return items;
    }}

    function bestEvForItem(it) {{
      const venue = (document.getElementById("venueSelect") || {{}}).value || "best";
      const ev110 = Number(it.rec.ev_110_pct || -99);
      const evK = it.kalshi ? Number(it.kalshi.net_ev_pct || -99) : -99;
      const evN = it.novig ? Number(it.novig.net_ev_pct || -99) : -99;
      if (venue === "kalshi" && evK > -90) return evK;
      if (venue === "novig" && evN > -90) return evN;
      return Math.max(ev110, evK, evN);
    }}

    function isBetBuyoutAlert(bet) {{
      if (!bet || bet.result !== "PENDING") return false;
      const g = (SLATE.games || []).find(x => String(x.game_id) === String(bet.game_id));
      if (!g || g.state !== "pre") return false;
      const rec = bet.market === "SPREAD" ? g.spread_rec : g.total_rec;
      if (!rec) return false;
      const sameSide = (bet.side === rec.side);
      return (!sameSide) || rec.tier === "PASS";
    }}

    async function trackPlay(playId) {{
      const items = buildPlayItems();
      const it = items.find(x => x.id === playId);
      if (!it) return;
      const g = it.game;
      const r = it.rec;
      const venue = it.novig ? "Novig" : (it.kalshi ? "Kalshi" : (g.odds_provider || "DraftKings"));
      const exch = it.novig || it.kalshi;
      const exists = (TRACKER_STATE.tracked_bets || []).some(b => b.bet_id === playId);
      if (exists) {{ showToast("Already tracked: " + r.label); return; }}
      TRACKER_STATE.deleted_ids = (TRACKER_STATE.deleted_ids || []).filter(id => id !== playId);
      TRACKER_STATE.tracked_bets.unshift({{
        bet_id: playId,
        game_id: g.game_id,
        game_date: g.game_date,
        matchup: g.matchup,
        market: it.market,
        side: r.side,
        label: exch ? exch.label : r.label,
        entry_line: exch ? (exch.line != null ? exch.line : exch.strike) : r.line,
        entry_odds: exch ? (exch.american_odds || exch.american_equiv || -105) : r.odds,
        venue: venue,
        model_prob: r.model_prob,
        ev_pct: bestEvForItem(it),
        kelly_pct: r.kelly_pct,
        confirmed_at: new Date().toISOString(),
        result: "PENDING",
      }});
      await saveTrackerState();
      showToast("Tracked confirmed bet: " + (exch ? exch.label : r.label));
      renderAll();
    }}

    async function buyOutBet(betId) {{
      TRACKER_STATE.tracked_bets = (TRACKER_STATE.tracked_bets || []).filter(b => b.bet_id !== betId);
      const del = new Set(TRACKER_STATE.deleted_ids || []);
      del.add(betId);
      TRACKER_STATE.deleted_ids = Array.from(del);
      await saveTrackerState();
      showToast("Bought out & removed position from dashboard.");
      renderAll();
    }}

    function steamBadgeHtml(rec) {{
      const st = rec.steam_status || "NO OPEN";
      const mv = rec.steam_move_pts;
      const mvTxt = mv != null ? ` (${{fmtSign(mv,1)}})` : "";
      if (st === "FRESH LINE") return `<span class="badge badge-green">FRESH LINE${{mvTxt}}</span>`;
      if (st === "STEAMING") return `<span class="badge badge-sky">STEAMING${{mvTxt}}</span>`;
      if (st === "STEAMED") return `<span class="badge badge-amber">STEAMED${{mvTxt}}</span>`;
      if (st === "REVERSE MOVE") return `<span class="badge badge-rose">REVERSE MOVE${{mvTxt}}</span>`;
      return `<span class="badge">${{esc(st)}}${{mvTxt}}</span>`;
    }}

    function bpiBadgeHtml(rec) {{
      const st = rec.bpi_status || "NO BPI";
      const ed = rec.bpi_edge_pts;
      const edTxt = ed != null ? ` (${{fmtSign(ed,1)}})` : "";
      if (st === "STRONG AGREE") return `<span class="badge badge-green">BPI STRONG${{edTxt}}</span>`;
      if (st === "AGREES") return `<span class="badge badge-sky">BPI AGREES${{edTxt}}</span>`;
      if (st === "TRAP") return `<span class="badge badge-rose">⚠ BPI TRAP${{edTxt}}</span>`;
      return "";
    }}

    function renderPlays() {{
      const items = buildPlayItems();
      const q = ((document.getElementById("search-input") || {{}}).value || "").trim().toLowerCase();
      const trackedIds = new Set((TRACKER_STATE.tracked_bets || []).map(b => b.bet_id));

      const filtered = items.filter(it => {{
        if (FILTERS.mkt !== "all" && it.market !== FILTERS.mkt) return false;
        const bestEv = bestEvForItem(it);
        if (FILTERS.tier === "actionable" && !["STRONG","PLAY"].includes(it.rec.tier) && bestEv < 2.5) return false;
        if (FILTERS.tier === "all" && it.rec.tier === "PASS" && bestEv < 1.0) return false;
        if (FILTERS.steam === "fresh" && it.rec.steam_status !== "FRESH LINE") return false;
        if (FILTERS.bpi === "confirmed" && !(it.market === "SPREAD" && ["STRONG AGREE","AGREES"].includes(it.rec.bpi_status))) return false;
        if (FILTERS.conf === "high" && it.game.conf_tier_label !== "High-Major") return false;
        if (FILTERS.conf === "mid" && it.game.conf_tier_label !== "Mid/Low-Major") return false;
        if (q) {{
          const hay = (it.game.away_name + " " + it.game.home_name + " " + it.game.matchup + " " + it.rec.label).toLowerCase();
          if (!hay.includes(q)) return false;
        }}
        return true;
      }});

      const actionableCount = items.filter(it => ["STRONG","PLAY"].includes(it.rec.tier) || bestEvForItem(it) >= 2.5).length;
      document.getElementById("cnt-card").textContent = String(actionableCount);

      // KPI Strip
      const strongCnt = items.filter(it => it.rec.tier === "STRONG").length;
      const totCnt = items.filter(it => it.market === "TOTAL" && (["STRONG","PLAY"].includes(it.rec.tier) || bestEvForItem(it) >= 2.5)).length;
      const spCnt = items.filter(it => it.market === "SPREAD" && (["STRONG","PLAY"].includes(it.rec.tier) || bestEvForItem(it) >= 2.5)).length;
      const bpiStrongCnt = items.filter(it => it.market === "SPREAD" && it.rec.bpi_status === "STRONG AGREE" && (["STRONG","PLAY"].includes(it.rec.tier) || bestEvForItem(it) >= 2.5)).length;
      const bpiTrapCnt = items.filter(it => it.market === "SPREAD" && it.rec.bpi_status === "TRAP" && bestEvForItem(it) >= 2.5).length;
      const freshCnt = items.filter(it => (["STRONG","PLAY"].includes(it.rec.tier)) && it.rec.steam_status === "FRESH LINE").length;
      document.getElementById("card-kpis").innerHTML = `
        <div class="kpi"><div class="kpi-label">Actionable Plays</div><div class="kpi-val pos">${{actionableCount}}</div><div class="kpi-sub">${{strongCnt}} STRONG · ${{spCnt}} Spread · ${{totCnt}} O/U</div></div>
        <div class="kpi"><div class="kpi-label">BPI Consensus Gate</div><div class="kpi-val" style="color:#4ade80;">${{bpiStrongCnt}} Strong</div><div class="kpi-sub">${{bpiTrapCnt}} Traps filtered · ${{freshCnt}} Fresh Lines</div></div>
        <div class="kpi"><div class="kpi-label">Kalshi / Novig Live</div><div class="kpi-val" style="color:#c084fc;">${{SLATE.n_kalshi_matched || 0}} / ${{SLATE.n_novig_matched || 0}}</div><div class="kpi-sub">Direct exchange order books</div></div>
        <div class="kpi"><div class="kpi-label">D1 Slate Scanned</div><div class="kpi-val">${{SLATE.n_games || 0}}</div><div class="kpi-sub">${{(SLATE.dates_covered || []).join(" & ")}} · BPI: ${{SLATE.n_bpi_matched || 0}}</div></div>
      `;

      const grid = document.getElementById("plays-grid");
      if (!filtered.length) {{
        grid.innerHTML = `<div class="panel" style="grid-column:1/-1;text-align:center;color:var(--muted);">No plays match your current filters. Try clicking "Include Leans", "All BPI", or "All Markets".</div>`;
        return;
      }}

      grid.innerHTML = filtered.slice(0, 60).map(it => {{
        const g = it.game;
        const r = it.rec;
        const isTracked = trackedIds.has(it.id);
        const trackedBet = isTracked ? (TRACKER_STATE.tracked_bets || []).find(b => b.bet_id === it.id) : null;
        const buyOutAlert = isTracked && isBetBuyoutAlert(trackedBet);
        const cardCls = buyOutAlert ? "buyout-warn" : (isTracked ? "confirmed" : (r.tier === "STRONG" ? "strong" : (r.tier === "PLAY" ? "play" : "")));
        const tierCls = r.tier === "STRONG" ? "badge-green" : (r.tier === "PLAY" ? "badge-sky" : "badge-amber");

        const modelLine = it.market === "SPREAD"
          ? `${{g.home_abbr}} ${{fmtSign(g.fair_home_spread, 1)}}`
          : `${{Number(g.model_total).toFixed(1)}}`;
        const mktLine = it.market === "SPREAD"
          ? `${{g.home_abbr}} ${{fmtSign(g.home_spread, 1)}}`
          : `${{Number(g.total).toFixed(1)}}`;
        const openTxt = it.market === "SPREAD"
          ? (r.open_team_line != null ? `Open ${{fmtSign(r.open_team_line,1)}}` : "")
          : (r.open_line != null ? `Open ${{Number(r.open_line).toFixed(1)}}` : "");
        const bpiSubTxt = (it.market === "SPREAD" && g.bpi_fair_home_spread != null)
          ? ` · BPI Fair <strong>${{esc(g.home_abbr)}} ${{fmtSign(g.bpi_fair_home_spread,1)}}</strong>`
          : "";

        let exchHtml = "";
        if (it.novig) {{
          exchHtml += `<div class="exch-box">
            <div><span class="badge badge-purple">Novig 0%</span> <strong>${{esc(it.novig.label)}}</strong> (${{fmtOdds(it.novig.american_odds)}}) · Net EV <span class="${{it.novig.net_ev_pct >= 0 ? 'pos':'neg'}}">${{fmtSign(it.novig.net_ev_pct,1)}}%</span></div>
            <a class="btn btn-purple" href="${{esc(it.novig.url)}}" target="_blank" rel="noopener">Novig ↗</a>
          </div>`;
        }}
        if (it.kalshi) {{
          const pxCents = Math.round(Number(it.kalshi.entry_price || 0.5) * 100);
          exchHtml += `<div class="exch-box">
            <div><span class="badge badge-sky">Kalshi</span> <strong>${{esc(it.kalshi.label)}}</strong> @ ${{pxCents}}¢ (${{fmtOdds(it.kalshi.american_equiv)}}) · Net EV <span class="${{it.kalshi.net_ev_pct >= 0 ? 'pos':'neg'}}">${{fmtSign(it.kalshi.net_ev_pct,1)}}%</span></div>
            <a class="btn btn-emerald" href="${{esc(it.kalshi.url)}}" target="_blank" rel="noopener">Kalshi ↗</a>
          </div>`;
        }}

        const actionBtn = buyOutAlert
          ? `<button class="btn btn-rose" onclick="buyOutBet('${{esc(it.id)}}')">⚠ Buy Out &amp; Remove</button>`
          : (isTracked
              ? `<button class="btn btn-rose" onclick="buyOutBet('${{esc(it.id)}}')">Confirmed ✓ (Buy Out)</button>`
              : `<button class="btn btn-primary" onclick="trackPlay('${{esc(it.id)}}')">+ Confirm Bet (${{r.kelly_pct.toFixed(1)}}% Kelly)</button>`);

        return `<article class="card ${{cardCls}}">
          <div class="card-hdr">
            <div>
              <div class="badge-row" style="margin-bottom:4px;">
                <span class="badge ${{tierCls}}">${{esc(r.tier)}}</span>
                <span class="badge">${{esc(it.market)}}</span>
                ${{steamBadgeHtml(r)}}
                ${{it.market === "SPREAD" ? bpiBadgeHtml(r) : ""}}
                ${{g.neutral_site ? '<span class="badge badge-amber">NEUTRAL</span>' : ''}}
                ${{g.venue_altitude_ft >= 4000 ? '<span class="badge badge-amber">ALT ' + Math.round(g.venue_altitude_ft) + 'ft</span>' : ''}}
              </div>
              <div class="matchup">${{esc(g.away_short || g.away_abbr)}} @ ${{esc(g.home_short || g.home_abbr)}}</div>
              <div class="subline">${{esc(g.game_date)}} · ${{esc(g.status_detail || '')}} · ${{esc(g.conf_tier_label)}} · Pace ${{g.proj_pace}}</div>
            </div>
            <div style="text-align:right;">
              <div style="font-size:16px;font-weight:900;color:#e0f2fe;">${{esc(r.label)}}</div>
              <div class="subline num">${{esc(openTxt)}} · Fair ${{fmtOdds(r.fair_odds)}}</div>
            </div>
          </div>

          <div class="metrics-row">
            <div class="m-cell"><span class="m-lbl">Model Line</span><span class="m-val">${{esc(modelLine)}}</span></div>
            <div class="m-cell"><span class="m-lbl">Market Line</span><span class="m-val">${{esc(mktLine)}}</span></div>
            <div class="m-cell"><span class="m-lbl">EV (-110 / 0%)</span><span class="m-val ${{r.ev_110_pct >= 0 ? 'pos':'warn'}}">${{fmtSign(r.ev_110_pct,1)}}% / ${{fmtSign(r.ev_exchange_pct,1)}}%</span></div>
            <div class="m-cell"><span class="m-lbl">Win Prob / Edge</span><span class="m-val">${{fmtPct(r.model_prob,1)}} (${{fmtSign(r.edge_pts,1)}})</span></div>
          </div>

          <div class="subline">AdjEM: <strong>${{esc(g.away_abbr)}} ${{fmtSign(g.away_adj_em,1)}}</strong> (O:${{g.away_adj_o}} / D:${{g.away_adj_d}}) vs <strong>${{esc(g.home_abbr)}} ${{fmtSign(g.home_adj_em,1)}}</strong> (O:${{g.home_adj_o}} / D:${{g.home_adj_d}})${{bpiSubTxt}} · Rest ${{g.a_rest_days}}d vs ${{g.h_rest_days}}d</div>

          ${{exchHtml}}

          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-top:2px;">
            <span class="subline">${{esc(r.tier_reason)}}</span>
            ${{actionBtn}}
          </div>
        </article>`;
      }}).join("");
    }}

    function renderSlateTable() {{
      const games = SLATE.games || [];
      document.getElementById("cnt-slate").textContent = String(games.length);
      const q = ((document.getElementById("slate-search") || {{}}).value || "").trim().toLowerCase();
      const rows = games.filter(g => !q || (g.away_name + " " + g.home_name + " " + g.matchup).toLowerCase().includes(q));
      const tb = document.getElementById("slate-tbody");
      tb.innerHTML = rows.map(g => {{
        const sp = g.spread_rec;
        const tot = g.total_rec;
        const scoreTxt = (g.away_score != null && g.home_score != null && g.state !== "pre") ? `${{g.away_score}}-${{g.home_score}} ` : "";
        const exLinks = [];
        if (g.novig_spread || g.novig_total) exLinks.push(`<a class="badge badge-purple" style="text-decoration:none;" href="${{esc((g.novig_spread||g.novig_total).url)}}" target="_blank">Novig ↗</a>`);
        if (g.kalshi_spread || g.kalshi_total) exLinks.push(`<a class="badge badge-sky" style="text-decoration:none;" href="${{esc((g.kalshi_spread||g.kalshi_total).url)}}" target="_blank">Kalshi ↗</a>`);
        return `<tr>
          <td class="num">${{esc(g.game_date)}} <span class="muted">${{esc(scoreTxt + (g.status_detail || g.state))}}</span></td>
          <td><strong>${{esc(g.away_short || g.away_abbr)}} @ ${{esc(g.home_short || g.home_abbr)}}</strong>${{g.neutral_site ? ' <span class="badge badge-amber">N</span>' : ''}}</td>
          <td>${{esc(g.conf_tier_label)}}</td>
          <td class="num">${{fmtSign(g.away_adj_em,1)}} / ${{fmtSign(g.home_adj_em,1)}}</td>
          <td class="num">${{g.proj_pace}}</td>
          <td class="num">${{g.home_spread != null ? esc(g.home_abbr) + ' ' + fmtSign(g.home_spread,1) : '—'}}${{g.open_home_spread != null ? ' <span class="muted">(' + fmtSign(g.open_home_spread,1) + ')</span>' : ''}}</td>
          <td class="num">${{esc(g.home_abbr)}} ${{fmtSign(g.fair_home_spread,1)}}${{g.bpi_fair_home_spread != null ? ' <span class="muted">(BPI ' + fmtSign(g.bpi_fair_home_spread,1) + ')</span>' : ''}}</td>
          <td class="num ${{sp && sp.ev_110_pct >= 2.5 ? 'pos' : (sp && sp.ev_exchange_pct >= 2 ? 'warn' : 'muted')}}">${{sp ? esc(sp.label) + ' (' + fmtSign(sp.ev_110_pct,1) + '%) ' + bpiBadgeHtml(sp) : '—'}}</td>
          <td class="num">${{g.total != null ? Number(g.total).toFixed(1) : '—'}}${{g.open_total != null ? ' <span class="muted">(' + Number(g.open_total).toFixed(1) + ')</span>' : ''}}</td>
          <td class="num">${{Number(g.model_total).toFixed(1)}}</td>
          <td class="num ${{tot && tot.ev_110_pct >= 2.5 ? 'pos' : (tot && tot.ev_exchange_pct >= 2 ? 'warn' : 'muted')}}">${{tot ? esc(tot.label) + ' (' + fmtSign(tot.ev_110_pct,1) + '%)' : '—'}}</td>
          <td>${{exLinks.join(" ") || '<span class="muted">—</span>'}}</td>
        </tr>`;
      }}).join("");
    }}

    function renderTracker() {{
      const bets = TRACKER_STATE.tracked_bets || [];
      document.getElementById("cnt-tracker").textContent = String(bets.length);
      const buyOuts = bets.filter(isBetBuyoutAlert);
      const pill = document.getElementById("hdr-buyout-pill");
      if (buyOuts.length > 0) {{
        pill.textContent = `${{buyOuts.length}} Buy Out Alert${{buyOuts.length > 1 ? 's' : ''}}`;
        pill.classList.remove("hidden");
      }} else {{
        pill.classList.add("hidden");
      }}

      const wins = bets.filter(b => b.result === "WIN").length;
      const losses = bets.filter(b => b.result === "LOSS").length;
      const pending = bets.filter(b => b.result === "PENDING").length;
      document.getElementById("tracker-kpis").innerHTML = `
        <div class="kpi"><div class="kpi-label">Confirmed Bets</div><div class="kpi-val">${{bets.length}}</div><div class="kpi-sub">${{pending}} Pending · ${{wins}}-${{losses}} Graded</div></div>
        <div class="kpi"><div class="kpi-label">Buy Out Alerts</div><div class="kpi-val ${{buyOuts.length ? 'neg':'pos'}}">${{buyOuts.length}}</div><div class="kpi-sub">Active bets where edge flipped</div></div>
        <div class="kpi"><div class="kpi-label">Persistence</div><div class="kpi-val" style="color:#38bdf8;">Railway Sync</div><div class="kpi-sub">Synced across devices</div></div>
      `;

      const tb = document.getElementById("tracker-tbody");
      if (!bets.length) {{
        tb.innerHTML = `<tr><td colspan="8" style="text-align:center;color:var(--muted);padding:24px;">No confirmed CBB bets yet. Click "+ Confirm Bet" on any play card to track line movement, CLV, and Buy Out alerts.</td></tr>`;
        return;
      }}
      tb.innerHTML = bets.map(b => {{
        const g = (SLATE.games || []).find(x => String(x.game_id) === String(b.game_id));
        const curLine = g ? (b.market === "SPREAD" ? (b.side === "HOME" ? g.home_spread : (g.home_spread != null ? -g.home_spread : null)) : g.total) : null;
        let clvTxt = "—";
        if (curLine != null && b.entry_line != null) {{
          const clv = b.market === "SPREAD"
            ? (Number(b.entry_line) - Number(curLine))
            : (b.side === "OVER" ? (Number(curLine) - Number(b.entry_line)) : (Number(b.entry_line) - Number(curLine)));
          clvTxt = `<span class="${{clv >= 0 ? 'pos':'neg'}}">${{fmtSign(clv, 1)}} pts</span>`;
        }}
        const bo = isBetBuyoutAlert(b);
        return `<tr>
          <td class="num">${{esc(b.game_date)}}</td>
          <td><strong>${{esc(b.matchup)}}</strong></td>
          <td><strong>${{esc(b.label)}}</strong> <span class="badge">${{esc(b.market)}}</span></td>
          <td>${{esc(b.venue)}}</td>
          <td class="num">${{esc(b.entry_line)}} (${{fmtOdds(b.entry_odds)}})</td>
          <td class="num">${{curLine != null ? esc(curLine) : '—'}}</td>
          <td class="num">${{clvTxt}}</td>
          <td>
            ${{bo ? '<span class="badge badge-rose">BUY OUT SIGNAL</span> ' : '<span class="badge badge-sky">' + esc(b.result) + '</span> '}}
            <button class="btn btn-rose" style="padding:4px 9px;font-size:11px;" onclick="buyOutBet('${{esc(b.bet_id)}}')">Buy Out / Remove</button>
          </td>
        </tr>`;
      }}).join("");
    }}

    function renderBacktest() {{
      const bt = SLATE.backtest_summary || {{}};
      const op = bt.vs_opening_line || {{}};
      const cl = bt.vs_closing_line || {{}};
      const acc = bt.accuracy || {{}};
      const bpiGate = op.spread_bpi_consensus_gate || {{}};
      const nGames = bt.total_oof_games || 0;
      document.getElementById("cnt-bt").textContent = nGames >= 1000 ? (nGames / 1000).toFixed(1) + "K" : String(nGames);

      const sp4 = (op.spread_anchored_by_ev || {{}})["ev>=4.0%"] || {{}};
      const bpiStrong = bpiGate["V1 + BPI Strong Agree (>=+1.5)"] || {{}};
      const tot4 = (op.total_anchored_by_ev || {{}})["ev>=4.0%"] || {{}};
      document.getElementById("bt-kpis").innerHTML = `
        <div class="kpi"><div class="kpi-label">Walk-Forward OOF Sample</div><div class="kpi-val">${{nGames.toLocaleString()}}</div><div class="kpi-sub">4 Seasons (${{(bt.eval_seasons||[]).join(", ")}}) · 0% Leakage</div></div>
        <div class="kpi"><div class="kpi-label">BPI Strong Agree Spreads</div><div class="kpi-val pos">${{bpiStrong.win_rate ? fmtPct(bpiStrong.win_rate, 2) : fmtPct(sp4.win_rate, 2)}}</div><div class="kpi-sub">ROI -110: ${{fmtPct(bpiStrong.roi_110 ?? sp4.roi_110, 2)}} · 0% Exch: ${{fmtPct(bpiStrong.roi_exchange_0pct ?? sp4.roi_exchange_0pct, 2)}} · CLV ${{fmtSign(bpiStrong.mean_clv_pts ?? sp4.mean_clv_pts, 2)}}</div></div>
        <div class="kpi"><div class="kpi-label">Totals EV ≥ 4% (Open)</div><div class="kpi-val pos">${{fmtPct(tot4.win_rate, 2)}}</div><div class="kpi-sub">ROI -110: ${{fmtPct(tot4.roi_110, 2)}} · 0% Exch: ${{fmtPct(tot4.roi_exchange_0pct, 2)}} · CLV ${{fmtSign(tot4.mean_clv_pts, 2)}}</div></div>
        <div class="kpi"><div class="kpi-label">Open → Close CLV Beat Rate</div><div class="kpi-val" style="color:#38bdf8;">${{fmtPct(bpiStrong.beat_close_pct ?? tot4.beat_close_pct, 1)}}</div><div class="kpi-sub">Totals: ${{fmtPct(tot4.beat_close_pct, 1)}} · All Spreads: ${{fmtPct(sp4.beat_close_pct, 1)}}</div></div>
      `;

      const rowHtml = (mapObj) => Object.entries(mapObj || {{}}).map(([k, v]) => `<tr>
        <td><strong>${{esc(k)}}</strong></td>
        <td class="num">${{(v.bets||0).toLocaleString()}}</td>
        <td class="num">${{v.wins||0}}-${{v.losses||0}}</td>
        <td class="num ${{v.win_rate >= 0.524 ? 'pos':'warn'}}">${{fmtPct(v.win_rate, 2)}} <span class="muted">[${{fmtPct((v.wilson_95_ci||[])[0],1)}}–${{fmtPct((v.wilson_95_ci||[])[1],1)}}]</span></td>
        <td class="num ${{v.roi_110 >= 0 ? 'pos':'neg'}}">${{fmtSign((v.roi_110||0)*100, 2)}}%</td>
        <td class="num ${{v.roi_exchange_0pct >= 0 ? 'pos':'neg'}}">${{fmtSign((v.roi_exchange_0pct||0)*100, 2)}}%</td>
        <td class="num ${{v.mean_clv_pts >= 0.25 ? 'pos':'muted'}}">${{fmtSign(v.mean_clv_pts, 3)}} pts (${{fmtPct(v.beat_close_pct, 1)}})</td>
      </tr>`).join("");

      const bpiGateRows = Object.keys(bpiGate).length
        ? `<tr><td colspan="7" style="background:rgba(56,189,248,0.08);color:#7dd3fc;font-size:11px;font-weight:800;letter-spacing:0.05em;text-transform:uppercase;">ESPN BPI Pre-Game Consensus Confirmation &amp; Trap Filter (Applied to V1 EV ≥ 2.5%)</td></tr>` + rowHtml(bpiGate)
        : "";
      document.getElementById("bt-spread-tbody").innerHTML = rowHtml(op.spread_anchored_by_ev) + bpiGateRows;
      document.getElementById("bt-total-tbody").innerHTML = rowHtml(op.total_anchored_by_ev);

      document.getElementById("bt-season-tbody").innerHTML = Object.entries(op.by_season_ev25 || {{}}).map(([yr, obj]) => {{
        const s = obj.spread || {{}};
        const t = obj.total || {{}};
        return `<tr>
          <td><strong>${{esc(yr)}}</strong></td>
          <td class="num ${{s.win_rate >= 0.524 ? 'pos':'warn'}}">${{fmtPct(s.win_rate,2)}} (${{s.bets||0}})</td>
          <td class="num ${{s.roi_exchange_0pct >= 0 ? 'pos':'neg'}}">${{fmtSign((s.roi_exchange_0pct||0)*100,2)}}%</td>
          <td class="num pos">${{fmtSign(s.mean_clv_pts,2)}}</td>
          <td class="num ${{t.win_rate >= 0.524 ? 'pos':'warn'}}">${{fmtPct(t.win_rate,2)}} (${{t.bets||0}})</td>
          <td class="num ${{t.roi_exchange_0pct >= 0 ? 'pos':'neg'}}">${{fmtSign((t.roi_exchange_0pct||0)*100,2)}}%</td>
          <td class="num pos">${{fmtSign(t.mean_clv_pts,2)}}</td>
        </tr>`;
      }}).join("");

      const clSp = (cl.spread_anchored_by_ev || {{}})["ev>=2.5%"] || {{}};
      const clTot = (cl.total_anchored_by_ev || {{}})["ev>=2.5%"] || {{}};
      document.getElementById("bt-acc-tbody").innerHTML = `
        <tr><td>Spread — Anchored vs Open</td><td class="num">${{(acc.spread_anchored_vs_open||{{}}).n || 0}}</td><td class="num pos">${{(acc.spread_anchored_vs_open||{{}}).mae || '—'}}</td><td class="num">${{(acc.spread_anchored_vs_open||{{}}).rmse || '—'}}</td><td>Beats Vegas Open MAE (${{(acc.spread_vegas_open||{{}}).mae || '—'}})</td></tr>
        <tr><td>Spread — Vegas Closing</td><td class="num">${{(acc.spread_vegas_close||{{}}).n || 0}}</td><td class="num">${{(acc.spread_vegas_close||{{}}).mae || '—'}}</td><td class="num">${{(acc.spread_vegas_close||{{}}).rmse || '—'}}</td><td>Efficient tipoff benchmark</td></tr>
        <tr><td>Total — Anchored vs Open</td><td class="num">${{(acc.total_anchored_vs_open||{{}}).n || 0}}</td><td class="num pos">${{(acc.total_anchored_vs_open||{{}}).mae || '—'}}</td><td class="num">${{(acc.total_anchored_vs_open||{{}}).rmse || '—'}}</td><td>Beats Vegas Open MAE (${{(acc.total_vegas_open||{{}}).mae || '—'}})</td></tr>
        <tr><td>Total — Vegas Closing</td><td class="num">${{(acc.total_vegas_close||{{}}).n || 0}}</td><td class="num">${{(acc.total_vegas_close||{{}}).mae || '—'}}</td><td class="num">${{(acc.total_vegas_close||{{}}).rmse || '—'}}</td><td>Efficient tipoff benchmark</td></tr>
        <tr><td>Spread vs Closing Line (EV ≥ 2.5%)</td><td class="num">${{clSp.bets || 0}}</td><td class="num">—</td><td class="num">${{fmtPct(clSp.win_rate,2)}} (ROI -110: ${{fmtSign((clSp.roi_110||0)*100,2)}}%)</td><td>Why early/exchange execution matters</td></tr>
        <tr><td>Total vs Closing Line (EV ≥ 2.5%)</td><td class="num">${{clTot.bets || 0}}</td><td class="num">—</td><td class="num">${{fmtPct(clTot.win_rate,2)}} (ROI -110: ${{fmtSign((clTot.roi_110||0)*100,2)}}%)</td><td>Attack FRESH LINE &amp; Kalshi/Novig lag</td></tr>
      `;
    }}

    function renderAll() {{
      document.getElementById("hdr-slate-pill").textContent = `${{SLATE.n_games || 0}} D1 Games (${{(SLATE.dates_covered || [SLATE.slate_date]).join(" & ")}})`;
      document.getElementById("hdr-exch-pill").textContent = `BPI: ${{SLATE.n_bpi_matched || 0}} · Kalshi: ${{SLATE.n_kalshi_matched || 0}} · Novig: ${{SLATE.n_novig_matched || 0}}`;
      document.getElementById("hdr-updated").textContent = SLATE.generated_at ? `Updated ${{new Date(SLATE.generated_at).toLocaleString()}}` : "";
      renderPlays();
      renderSlateTable();
      renderTracker();
      renderBacktest();
    }}

    document.getElementById("venueSelect").addEventListener("change", renderAll);
    loadLocalState();
    renderAll();
    refreshLiveData(false);
  </script>
</body>
</html>
"""
    if out_path is not None:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(html, encoding="utf-8")
        return p
    return html
