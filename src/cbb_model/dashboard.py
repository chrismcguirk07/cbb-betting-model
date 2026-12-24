"""Self-contained interactive Men's College Basketball (NCAAB) Edge Desk HTML Dashboard.

Follows the exact NBA (`/`) and NFL (`/nfl`) Spreads & Over/Unders dashboard configuration:
- Identical dark-glass CSS design system (`/styles.css?v=349` + standalone inline fallback)
- Unified `NBA | NFL | CBB` navigation switcher, `🔔 Alerts` push modal trigger, `Novig | Kalshi` venue selector
- Tab 1 (`Spreads & Over/Unders`):
  - 5-tile summary strip (`#tab-games-summary`)
  - 12-column `.top-split` (`7fr 5fr`):
    - Left (`7fr`): Dedicated 8-column `Recommended Spreads` table (`#highConfSpreadsBody`) +
      Dedicated 8-column `Recommended Over / Unders` table (`#highConfTotalsBody`)
    - Right (`5fr`): `Recommended 3-Team 5-Pt Teaser` (`#teaserLegsList`, Student-t df=14/12 probabilities)
  - Below top split: `Today's Games` 2-column `.hero-grid-4` matchup cards (`#gamesGrid`) + 1-click compact Table view
- Tab 2 (`Results & Trending`): KPI strip, manual bet form, CSV export, and Bet Ledger with live CLV & Buy Out removal
- Tab 3 (`Backtest Audit`): Full 4-season walk-forward & ESPN BPI Consensus Gate verification tables
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="theme-color" content="#0a0f1a" />
  <meta name="description" content="CBB Daily Picks — Men's D1 Spreads, Over/Unders, 3-Team 5-Pt Teaser, BPI Consensus Gate &amp; Results." />
  <link rel="manifest" href="/manifest.json" />
  <title>CBB Daily Picks — Spreads, Over/Unders &amp; Results</title>
  <style>
    /* Standalone fallback mirroring /styles.css (Railway serves /styles.css?v=349 right after) */
    :root {
      --bg: #0a0f1a;
      --card: #111827;
      --content: #0d1424;
      --border: #1f2937;
      --border-strong: #334155;
      --fg: #f1f5f9;
      --muted: #94a3b8;
      --primary: #10b981;
      --primary-fg: #03221a;
      --sky: #38bdf8;
      --amber: #f59e0b;
      --rose: #fb7185;
      --violet: #a78bfa;
      --shadow: 0 2px 14px rgba(0, 0, 0, 0.22);
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0; padding: 0; background: var(--bg); color: var(--fg);
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      -webkit-font-smoothing: antialiased; line-height: 1.45;
    }
    .hidden { display: none !important; }
    .num { font-variant-numeric: tabular-nums; }
    .container { max-width: 1320px; margin: 0 auto; padding: 16px 16px 40px; }
    @media (min-width: 768px) { .container { padding: 20px 24px 48px; } }
    .stack-lg { display: flex; flex-direction: column; gap: 18px; }
    .stack-md { display: flex; flex-direction: column; gap: 14px; }
    .stack-sm { display: flex; flex-direction: column; gap: 8px; }
    .panel {
      background: var(--card); border: 1px solid rgba(148, 163, 184, 0.12);
      border-radius: 14px; padding: 20px 22px; box-shadow: var(--shadow);
    }
    .subpanel {
      background: rgba(15, 23, 42, 0.48); border: 1px solid rgba(148, 163, 184, 0.09);
      border-radius: 10px; padding: 12px 14px;
    }
    .card-highlight { outline: 2px solid var(--primary); outline-offset: 2px; transition: outline 0.2s ease; }
    .badge-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
    .badge {
      display: inline-flex; align-items: center; gap: 6px; padding: 2px 8px; border-radius: 999px;
      font-size: 10.5px; font-weight: 600; letter-spacing: 0.01em;
      border: 1px solid transparent; background: rgba(148, 163, 184, 0.1); color: var(--fg); white-space: nowrap;
    }
    .badge-emerald { background: rgba(16, 185, 129, 0.13); color: #34d399; }
    .badge-sky { background: rgba(56, 189, 248, 0.13); color: #38bdf8; }
    .badge-amber { background: rgba(245, 158, 11, 0.13); color: #fbbf24; }
    .badge-rose { background: rgba(251, 113, 133, 0.13); color: #fb7185; }
    .badge-muted { background: rgba(148, 163, 184, 0.09); color: #94a3b8; }
    .badge-clickable { cursor: pointer; }
    .badge-clickable:hover { border-color: var(--primary); }
    .hdr-top { display: flex; flex-direction: column; gap: 14px; }
    @media (min-width: 1024px) { .hdr-top { flex-direction: row; align-items: flex-start; justify-content: space-between; } }
    .hdr-title { margin: 8px 0 4px; font-size: 22px; font-weight: 800; letter-spacing: -0.02em; color: var(--fg); }
    .input, .select {
      background: var(--card); color: var(--fg); border: 1px solid var(--border-strong);
      border-radius: 8px; padding: 6px 10px; font-size: 13px; font-weight: 600; outline: none;
    }
    .input:focus, .select:focus { border-color: var(--primary); }
    .input-sm { width: 104px; }
    .input-xs { width: 80px; padding: 5px 8px; font-size: 12.5px; }
    .input-search { width: 200px; font-weight: 500; font-size: 12.5px; }
    .segmented {
      display: inline-flex; background: var(--card); border: 1px solid var(--border-strong);
      border-radius: 8px; padding: 2px;
    }
    .seg-btn {
      border: none; background: transparent; color: var(--muted); font-size: 12px; font-weight: 700;
      padding: 5px 10px; border-radius: 6px; cursor: pointer; transition: all 0.15s ease; text-decoration: none;
    }
    .seg-btn[data-active="true"] { background: var(--primary); color: var(--primary-fg); }
    .btn {
      display: inline-flex; align-items: center; justify-content: center; gap: 6px; border-radius: 8px;
      padding: 7px 12px; font-size: 12.5px; font-weight: 700; cursor: pointer;
      border: 1px solid var(--border-strong); background: var(--card); color: var(--fg);
      transition: all 0.15s ease; white-space: nowrap; text-decoration: none;
    }
    .btn:hover { border-color: var(--primary); }
    .btn:disabled { opacity: 0.55; cursor: not-allowed; }
    .btn-primary { background: var(--primary); color: var(--primary-fg); border-color: var(--primary); }
    .btn-xs { padding: 3px 8px; font-size: 11px; border-radius: 6px; }
    .btn-confirm { background: rgba(16, 185, 129, 0.16); color: #34d399; border-color: rgba(16, 185, 129, 0.45); }
    .btn-confirm:hover { background: var(--primary); color: var(--primary-fg); border-color: var(--primary); }
    .btn-locked { background: rgba(16, 185, 129, 0.24); color: #a7f3d0; border-color: rgba(16, 185, 129, 0.55); cursor: pointer; }
    .btn-danger { background: rgba(251, 113, 133, 0.12); color: #fb7185; border-color: rgba(251, 113, 133, 0.3); }
    .nav-bar {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;
      margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--border);
    }
    .tabs { display: flex; flex-wrap: wrap; gap: 8px; }
    .tab-btn {
      display: inline-flex; align-items: center; gap: 7px; padding: 7px 14px; border-radius: 10px;
      font-size: 13px; font-weight: 700; background: var(--content); color: var(--muted);
      border: 1px solid var(--border); cursor: pointer; transition: all 0.15s ease;
    }
    .tab-btn:hover { color: var(--fg); border-color: var(--border-strong); }
    .tab-btn[data-active="true"] { background: var(--primary); color: var(--primary-fg); border-color: var(--primary); }
    .tab-count { font-size: 11px; padding: 1px 6px; border-radius: 999px; background: rgba(0, 0, 0, 0.22); }
    .toast {
      margin-top: 10px; padding: 8px 12px; border-radius: 10px; font-size: 12.5px; font-weight: 600;
      background: rgba(56, 189, 248, 0.12); border: 1px solid rgba(56, 189, 248, 0.3); color: #bae6fd;
    }
    .toast-ok { background: rgba(16, 185, 129, 0.14); border-color: rgba(16, 185, 129, 0.35); color: #a7f3d0; }
    .toast-err { background: rgba(251, 113, 133, 0.14); border-color: rgba(251, 113, 133, 0.35); color: #fecdd3; }
    .top-split { display: grid; grid-template-columns: 1fr; gap: 18px; }
    @media (min-width: 1150px) { .top-split { grid-template-columns: 7fr 5fr; align-items: stretch; } }
    .cards-grid-2 { display: grid; grid-template-columns: 1fr; gap: 16px; }
    @media (min-width: 960px) { .cards-grid-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    .kpi-grid-5 { display: grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr)); gap: 12px; }
    .kpi-box { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; }
    .kpi-label { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }
    .kpi-val { font-size: 24px; font-weight: 800; margin-top: 4px; letter-spacing: -0.02em; }
    .kpi-sub { font-size: 11.5px; color: var(--muted); margin-top: 3px; }
    .sec-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
    .sec-title { margin: 0; font-size: 17px; font-weight: 800; letter-spacing: -0.01em; }
    .sec-sub { margin: 2px 0 0; font-size: 12px; color: var(--muted); }
    .table-wrap { overflow-x: auto; }
    table.data-tbl { width: 100%; border-collapse: collapse; font-size: 13px; }
    table.data-tbl th {
      text-align: left; padding: 8px 10px; font-size: 10.5px; text-transform: uppercase;
      letter-spacing: 0.05em; color: #64748b; border-bottom: 1px solid rgba(148, 163, 184, 0.14); white-space: nowrap;
    }
    table.data-tbl td { padding: 11px 10px; border-bottom: 1px solid rgba(148, 163, 184, 0.08); vertical-align: middle; }
    table.data-tbl tbody tr:last-child td { border-bottom: none; }
    table.data-tbl tr.clickable-row { cursor: pointer; }
    table.data-tbl tr.clickable-row:hover { background: rgba(148, 163, 184, 0.06); }
    .text-right { text-align: right; }
    .text-center { text-align: center; }
    .text-emerald { color: #34d399; }
    .text-sky { color: #38bdf8; }
    .text-amber { color: #fbbf24; }
    .text-rose { color: #fb7185; }
    .text-muted { color: var(--muted); }
    .fw-bold { font-weight: 700; }
    .fw-extra { font-weight: 800; }
    .fs-11 { font-size: 11px; }
    .fs-12 { font-size: 12px; }
    .why-subline { font-size: 11px; color: #94a3b8; margin-top: 2px; line-height: 1.35; }
    .pill {
      padding: 5px 12px; border-radius: 999px; font-size: 12px; font-weight: 700;
      border: 1px solid var(--border-strong); background: var(--content); color: var(--fg);
      cursor: pointer; transition: all 0.15s ease;
    }
    .pill:hover { border-color: var(--primary); }
    .pill-active { background: var(--primary); color: var(--primary-fg); border-color: var(--primary); }
    .parlay-leg {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      padding: 9px 4px; border-bottom: 1px solid rgba(148, 163, 184, 0.10); cursor: pointer; font-size: 12.5px;
    }
    .parlay-leg:last-of-type { border-bottom: none; }
    .parlay-leg-left { display: flex; align-items: center; gap: 8px; min-width: 0; }
    .parlay-metrics { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; text-align: center; }
    .metric-tile { background: rgba(15, 23, 42, 0.45); border: 1px solid rgba(148, 163, 184, 0.09); border-radius: 10px; padding: 8px 6px; }
    .hero-grid-4 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
    @media (min-width: 640px) { .hero-grid-4 { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
    .hero-box { background: var(--content); border: 1px solid var(--border); border-radius: 11px; padding: 10px; }
    .hero-box-highlight { background: rgba(56, 189, 248, 0.07); border-color: rgba(56, 189, 248, 0.35); }
    .hero-box-emerald { background: rgba(16, 185, 129, 0.07); border-color: rgba(16, 185, 129, 0.35); }
    .hero-kicker { font-size: 10.5px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }
    .hero-val { font-size: 17px; font-weight: 800; margin-top: 3px; line-height: 1.2; }
    .hero-sub { font-size: 11px; color: var(--muted); margin-top: 3px; }
    .rec-banner {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;
      border-radius: 11px; padding: 10px 12px; border: 1px solid var(--border); background: var(--content);
    }
    .rec-banner.rec-high { background: rgba(16, 185, 129, 0.11); border-color: rgba(16, 185, 129, 0.35); }
    .rec-banner.rec-med { background: rgba(56, 189, 248, 0.11); border-color: rgba(56, 189, 248, 0.35); }
    .rec-banner.rec-pass { background: rgba(245, 158, 11, 0.09); border-color: rgba(245, 158, 11, 0.3); }
    .meta-grid-2 { display: grid; grid-template-columns: 1fr; gap: 8px; }
    @media (min-width: 640px) { .meta-grid-2 { grid-template-columns: 1fr 1fr; } }
    .venue-badge-novig {
      display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px;
      font-size: 10.5px; font-weight: 800; letter-spacing: 0.03em; background: rgba(168, 85, 247, 0.22);
      color: #e9d5ff; border: 1px solid rgba(168, 85, 247, 0.5); white-space: nowrap; text-decoration: none;
    }
    .venue-badge-kalshi {
      display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px;
      font-size: 10.5px; font-weight: 800; letter-spacing: 0.03em; background: rgba(16, 185, 129, 0.18);
      color: #a7f3d0; border: 1px solid rgba(16, 185, 129, 0.45); white-space: nowrap; text-decoration: none;
    }
    .tab-summary-strip {
      display: grid; grid-template-columns: repeat(5, minmax(0, 1fr));
      background: rgba(17, 24, 39, 0.85); border: 1px solid rgba(148, 163, 184, 0.12);
      border-radius: 12px; padding: 2px 0; overflow: hidden;
    }
    .tab-summary-tile { display: flex; flex-direction: column; gap: 2px; min-width: 0; padding: 10px 16px; }
    @media (min-width: 768px) { .tab-summary-tile + .tab-summary-tile { border-left: 1px solid rgba(148, 163, 184, 0.10); } }
    @media (max-width: 780px) { .tab-summary-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    .tab-summary-kicker { font-size: 10px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }
    .tab-summary-val { font-size: 18px; font-weight: 900; font-variant-numeric: tabular-nums; line-height: 1.15; margin-top: 2px; }
    .tab-summary-sub { font-size: 11px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .filter-bar { display: flex; flex-direction: column; gap: 10px; }
    @media (min-width: 1024px) { .filter-bar { flex-direction: row; align-items: center; justify-content: space-between; } }
    .filter-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
    .totals-watch-strip {
      padding-top: 12px; border-top: 1px solid rgba(148, 163, 184, 0.10);
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
      gap: 8px; font-size: 11.5px; color: var(--muted);
    }
    .link-btn { border: none; background: none; padding: 0; color: var(--fg); font-weight: 700; text-decoration: underline; cursor: pointer; font-size: 12px; }
    .link-btn:hover { color: var(--sky); }
    .badge-buyout {
      display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px;
      font-size: 10.5px; font-weight: 800; letter-spacing: 0.03em; background: rgba(244, 63, 94, 0.22);
      color: #fda4af; border: 1px solid rgba(244, 63, 94, 0.65); white-space: nowrap;
    }
    .btn-buyout-action { cursor: pointer; font-family: inherit; transition: all 0.15s ease; }
    .btn-buyout-action:hover { background: rgba(244, 63, 94, 0.42); border-color: #fb7185; color: #fff; }
    tr.row-buyout { background: rgba(244, 63, 94, 0.09) !important; box-shadow: inset 3px 0 0 #f43f5e; }
    .buyout-banner {
      background: rgba(244, 63, 94, 0.14); border: 1px solid rgba(244, 63, 94, 0.55); border-radius: 10px;
      padding: 8px 12px; color: #fecdd3; font-size: 12px;
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px;
    }
  </style>
  <link rel="stylesheet" href="/styles.css?v=349" />
  <style>
    .table-wrap-scroll { overflow-x: auto; max-height: 460px; overflow-y: auto; }
    .table-wrap-scroll thead th { position: sticky; top: 0; background: var(--card); z-index: 2; }
    .badge-bpi-strong {
      background: rgba(16, 185, 129, 0.20); color: #6ee7b7; border: 1px solid rgba(16, 185, 129, 0.48); font-weight: 800;
    }
    .badge-bpi-trap {
      background: rgba(244, 63, 94, 0.20); color: #fda4af; border: 1px solid rgba(244, 63, 94, 0.48); font-weight: 800;
    }
  </style>
  <script src="/push-ui.js?v=1" defer></script>
  <script src="/kalshi-bulk.js?v=3" defer></script>
</head>
<body>
  <div class="container stack-lg">

    <!-- UNIFIED HEADER (EXACT NBA & NFL STRUCTURE) -->
    <header class="panel">
      <div class="hdr-top">
        <div>
          <div class="badge-row" style="margin-bottom: 6px;">
            <nav class="segmented" aria-label="Sport Switcher">
              <a href="/" class="seg-btn" data-active="false" style="text-decoration:none;">NBA</a>
              <a href="/nfl" class="seg-btn" data-active="false" style="text-decoration:none;">NFL</a>
              <a href="/cbb" class="seg-btn" data-active="true" style="text-decoration:none;">CBB</a>
              <a href="/summary" class="seg-btn" data-active="false" style="text-decoration:none;">Summary</a>
            </nav>
          </div>
          <h1 id="hdr-title" class="hdr-title">CBB Daily Picks</h1>
          <div class="badge-row" style="margin-top: 6px;">
            <span id="hdr-fwd-pill" class="badge badge-sky badge-clickable" title="Open Results &amp; Trending" onclick="switchTab('tracker')">
              Tracker: Loading...
            </span>
            <span id="hdr-buyout-pill" class="badge badge-buyout badge-clickable hidden" title="Confirmed pre-game bets where the recommendation is now PASS or flipped — consider buying out" onclick="switchTab('tracker')"></span>
            <span id="hdr-updated-meta" class="fs-11 text-muted num"></span>
          </div>
        </div>

        <div class="badge-row">
          <button id="btn-push-alerts" type="button" class="btn" title="Configure instant push notifications for NBA, NFL, CBB &amp; Buy Out alerts">
            &#128276; Alerts
          </button>
          <select id="venueSelect" class="select" aria-label="Betting Venue" title="Choose betting platform for action buttons">
            <option value="novig">Novig</option>
            <option value="kalshi">Kalshi</option>
          </select>
          <button id="btn-refresh" type="button" class="btn btn-primary" title="Refresh live CBB odds, ESPN BPI, Kalshi, Novig &amp; scores" onclick="refreshLiveData(true)">
            <span id="refresh-txt">Refresh</span>
          </button>
        </div>
      </div>

      <div id="status-toast" class="toast hidden" role="status"></div>

      <!-- Navigation Tabs: 1. Spreads & Over/Unders · 2. Results & Trending · 3. Backtest Audit -->
      <div class="nav-bar">
        <nav class="tabs" aria-label="Dashboard Sections">
          <button type="button" class="tab-btn" data-tab="games" data-active="true" onclick="switchTab('games')">
            <span>Spreads &amp; Over/Unders</span>
            <span id="badge-games-cnt" class="tab-count num">&mdash;</span>
          </button>
          <button type="button" class="tab-btn" data-tab="tracker" data-active="false" onclick="switchTab('tracker')">
            <span>Results &amp; Trending</span>
            <span id="badge-tracker-cnt" class="tab-count num">&mdash;</span>
          </button>
          <button type="button" class="tab-btn" data-tab="backtest" data-active="false" onclick="switchTab('backtest')">
            <span>Backtest Audit</span>
            <span id="badge-bt-cnt" class="tab-count num">18.9K</span>
          </button>
        </nav>
        <button id="btn-novig-bulk-slip" type="button" class="btn" style="background:rgba(168,85,247,0.22);color:#e9d5ff;border:1px solid rgba(168,85,247,0.55);font-weight:800;" title="Load all unconfirmed recommended CBB bets into one Novig Singles bet slip" onclick="openNovigBulkSlip()">
          Bet All on Novig (<span id="novig-bulk-cnt" class="num">0</span>) &#8599;
        </button>
        <button id="btn-kalshi-bulk-slip" type="button" class="btn hidden" style="background:rgba(16,185,129,0.22);color:#a7f3d0;border:1px solid rgba(16,185,129,0.55);font-weight:800;" title="Review live Kalshi asks &amp; slip all unconfirmed recommended CBB bets" onclick="openKalshiBulkSlip()">
          Bet All on Kalshi (<span id="kalshi-bulk-cnt" class="num">0</span>) &#8599;
        </button>
      </div>
    </header>

    <!-- ==================== TAB 1: SPREADS & OVER/UNDERS ==================== -->
    <main id="tab-games" class="stack-lg">
      <div id="tab-games-summary" class="tab-summary-strip" aria-label="Spreads &amp; Over/Unders Results Summary"></div>

      <!-- TOP 12-COL SPLIT: Recommended Spreads + Recommended Over / Unders + Recommended 3-Team 5-Pt Teaser -->
      <section class="top-split">
        <!-- Left (7 cols): Dedicated Spreads Table + Dedicated Over / Unders Table -->
        <div class="stack-lg">
          <!-- Section 1: Recommended Spreads -->
          <div class="panel stack-md" style="justify-content: space-between;">
            <div class="stack-md">
              <div class="sec-head">
                <h2 id="hc-spreads-title" class="sec-title">Recommended Spreads</h2>
                <div class="badge-row">
                  <span id="hc-spreads-rec-badge" class="badge badge-muted num">W-L: &mdash;</span>
                  <span id="hc-spreads-badge" class="badge badge-emerald">LOADING...</span>
                </div>
              </div>

              <div class="table-wrap-scroll">
                <table class="data-tbl">
                  <thead>
                    <tr>
                      <th>Pick</th>
                      <th>Matchup</th>
                      <th>Odds</th>
                      <th>Fair Line</th>
                      <th>Edge / EV</th>
                      <th class="venue-col-hdr">Novig</th>
                      <th class="text-right">Stake</th>
                      <th class="text-right">Confirmed</th>
                    </tr>
                  </thead>
                  <tbody id="highConfSpreadsBody"></tbody>
                </table>
              </div>
            </div>

            <div class="totals-watch-strip">
              <div id="totalsWatchStrip"></div>
              <div id="spreadsRiskSummary" class="fw-bold num" style="color: var(--fg);"></div>
            </div>
          </div>

          <!-- Section 2: Recommended Over / Unders -->
          <div class="panel stack-md" style="justify-content: space-between;">
            <div class="stack-md">
              <div class="sec-head">
                <h2 id="hc-totals-title" class="sec-title">Recommended Over / Unders</h2>
                <div class="badge-row">
                  <span id="hc-totals-rec-badge" class="badge badge-muted num">W-L: &mdash;</span>
                  <span id="hc-totals-badge" class="badge badge-sky">LOADING...</span>
                </div>
              </div>

              <div class="table-wrap-scroll">
                <table class="data-tbl">
                  <thead>
                    <tr>
                      <th>Pick</th>
                      <th>Matchup</th>
                      <th>Odds</th>
                      <th>Fair Total</th>
                      <th>Edge / EV</th>
                      <th class="venue-col-hdr">Novig</th>
                      <th class="text-right">Stake</th>
                      <th class="text-right">Confirmed</th>
                    </tr>
                  </thead>
                  <tbody id="highConfTotalsBody"></tbody>
                </table>
              </div>
            </div>

            <div class="totals-watch-strip">
              <div class="fs-12 text-muted">Early-line O/U model (53.7&ndash;54.0% O/U &middot; +0.93&ndash;1.12 pts CLV &middot; Fresh Lines prioritized)</div>
              <div id="totalsRiskSummary" class="fw-bold num" style="color: var(--fg);"></div>
            </div>
          </div>
        </div>

        <!-- Right (5 cols): Recommended 3-Team 5-Pt Teaser -->
        <div class="panel stack-md" style="justify-content: space-between;">
          <div class="stack-sm">
            <div class="sec-head">
              <div>
                <div class="badge-row" style="margin-bottom: 4px;">
                  <span id="teaserVenueBadge" class="venue-badge-kalshi">Top 3 &middot; 5-Pt Teaser</span>
                  <span id="teaserEvBadge" class="badge badge-sky">&mdash;</span>
                </div>
                <h2 id="teaserTitle" class="sec-title">Recommended 3-Team 5-Pt Teaser</h2>
              </div>
              <button id="btn-confirm-teaser" type="button" class="btn btn-xs btn-confirm" onclick="toggleConfirmTeaser()">Confirm Bet</button>
            </div>

            <div id="teaserLegsList" class="stack-sm" style="margin-top: 6px;"></div>
          </div>

          <div class="subpanel stack-sm">
            <div class="parlay-metrics">
              <div class="metric-tile">
                <div class="fs-11 text-muted">Teaser Odds</div>
                <div id="teaserLiveOdds" class="fw-extra num" style="font-size: 16px; margin-top: 2px;">&mdash;</div>
                <div id="teaserLivePct" class="fs-11 text-muted num">&mdash;</div>
              </div>
              <div class="metric-tile">
                <div class="fs-11 text-muted">Win Prob</div>
                <div id="teaserModelPct" class="fw-extra text-sky num" style="font-size: 16px; margin-top: 2px;">&mdash;</div>
                <div id="teaserModelOdds" class="fs-11 text-muted num">&mdash;</div>
              </div>
              <div class="metric-tile">
                <div class="fs-11 text-muted">$10 Payout</div>
                <div id="teaserPayout" class="fw-extra text-emerald num" style="font-size: 16px; margin-top: 2px;">&mdash;</div>
                <div id="teaserEvStat" class="fs-11 text-emerald num">&mdash;</div>
              </div>
            </div>

            <div class="sec-head" style="padding-top: 4px; border-top: 1px solid rgba(148,163,184,0.12);">
              <div id="teaserTrackStrip" class="fs-11 text-muted">Teaser Record: 0-0 &middot; $0.00</div>
              <button id="btn-jump-teaser-log" type="button" class="link-btn fs-11" onclick="switchTab('tracker')">View Log &rarr;</button>
            </div>
          </div>
        </div>
      </section>

      <!-- Game Breakdown Cards (Exact NBA & NFL 2-Column Hero-Box Layout + Quick Slate Table Toggle) -->
      <section class="stack-md">
        <div class="sec-head">
          <h2 id="games-section-title" class="sec-title">Today's Games</h2>
          <div class="filter-controls">
            <div class="badge-row" id="gameFilterPills">
              <button type="button" class="pill pill-active" data-filter="tier" data-val="all" onclick="setGameFilter('tier','all')">All Games</button>
              <button type="button" class="pill" data-filter="tier" data-val="actionable" onclick="setGameFilter('tier','actionable')">Recommended</button>
              <button type="button" class="pill" data-filter="bpi" data-val="confirmed" onclick="togglePillFilter('bpi','confirmed')">BPI Confirmed</button>
              <button type="button" class="pill" data-filter="steam" data-val="fresh" onclick="togglePillFilter('steam','fresh')">Fresh Line</button>
            </div>
            <select id="confFilter" class="select" aria-label="Conference Tier" onchange="renderGamesSection()">
              <option value="all">All D1</option>
              <option value="high">High-Major</option>
              <option value="mid">Mid/Low-Major</option>
            </select>
            <div class="segmented" aria-label="Games View Mode">
              <button type="button" class="seg-btn" id="btn-view-cards" data-active="true" onclick="setGamesView('cards')">Cards</button>
              <button type="button" class="seg-btn" id="btn-view-table" data-active="false" onclick="setGamesView('table')">Table</button>
            </div>
            <input id="gameSearchInput" type="search" placeholder="Search team (Duke, UConn)..." class="input input-search" oninput="renderGamesSection()" />
          </div>
        </div>

        <div id="gamesGrid" class="cards-grid-2"></div>

        <div id="gamesTableWrap" class="panel hidden">
          <div class="table-wrap">
            <table class="data-tbl">
              <thead>
                <tr>
                  <th>Date / Status</th>
                  <th>Matchup</th>
                  <th>Tier</th>
                  <th>AdjEM (A / H)</th>
                  <th>Pace</th>
                  <th>Mkt Spread (Open)</th>
                  <th>Fair Spread (BPI)</th>
                  <th>Spread Rec</th>
                  <th>Mkt Total (Open)</th>
                  <th>Fair Total</th>
                  <th>Total Rec</th>
                  <th class="venue-col-hdr">Novig</th>
                </tr>
              </thead>
              <tbody id="slate-tbody"></tbody>
            </table>
          </div>
        </div>
      </section>
    </main>

    <!-- ==================== TAB 2: RESULTS & TRENDING ==================== -->
    <section id="tab-tracker" class="stack-lg hidden">
      <div id="tab-results-summary" class="tab-summary-strip" aria-label="Overall CBB Results Summary"></div>

      <div class="panel">
        <div class="sec-head">
          <div>
            <h2 class="sec-title">Results &amp; Trending</h2>
            <p class="sec-sub">Confirmed CBB Spreads, Over/Unders &amp; 5-Pt Teasers &middot; $25 flat unit (1.0u) &middot; Auto-graded via ESPN final scores</p>
          </div>
          <div class="badge-row">
            <button id="btn-toggle-manual" type="button" class="btn" onclick="toggleManualForm()">+ Manual Bet</button>
            <button id="btn-export-csv" type="button" class="btn" onclick="exportTrackerCsv()">Export CSV</button>
          </div>
        </div>

        <form id="manual-bet-form" class="subpanel hidden" style="margin-top: 14px;" onsubmit="submitManualBet(event)">
          <div class="filter-controls">
            <input id="mb-date" type="text" class="input input-sm num" placeholder="YYYY-MM-DD" required />
            <input id="mb-matchup" type="text" class="input input-sm" placeholder="DUKE @ UNC" required />
            <select id="mb-market" class="select">
              <option value="SPREAD">SPREAD</option>
              <option value="TOTAL">OVER/UNDER</option>
              <option value="TEASER">5-PT TEASER</option>
            </select>
            <select id="mb-side" class="select">
              <option value="HOME">HOME</option>
              <option value="AWAY">AWAY</option>
              <option value="OVER">OVER</option>
              <option value="UNDER">UNDER</option>
            </select>
            <input id="mb-label" type="text" class="input" placeholder="Pick (e.g. DUKE -3.5 or OVER 148.5)" required />
            <input id="mb-line" type="number" step="0.5" class="input input-xs num" placeholder="Line" required />
            <input id="mb-odds" type="number" step="1" value="-110" class="input input-xs num" placeholder="Odds" required />
            <input id="mb-stake" type="number" step="1" min="1" value="25" class="input input-xs num" placeholder="Stake $" required />
            <button type="submit" class="btn btn-primary">Save</button>
          </div>
        </form>
      </div>

      <!-- 5-Card KPI Strip (Exact NBA & NFL Style) -->
      <div class="kpi-grid-5" id="tracker-kpis"></div>

      <!-- Bet Ledger -->
      <div class="panel stack-md">
        <div class="filter-bar">
          <h3 class="sec-title">Bet Ledger &amp; Live CLV</h3>
          <div class="badge-row" id="trackerFilterPills">
            <button type="button" class="pill pill-active" data-tfilter="all" onclick="setTrackerFilter('all')">All</button>
            <button type="button" class="pill" data-tfilter="SPREAD" onclick="setTrackerFilter('SPREAD')">Spreads</button>
            <button type="button" class="pill" data-tfilter="TOTAL" onclick="setTrackerFilter('TOTAL')">Over/Unders</button>
            <button type="button" class="pill" data-tfilter="TEASER" onclick="setTrackerFilter('TEASER')">Teasers</button>
            <button type="button" class="pill" data-tfilter="PENDING" onclick="setTrackerFilter('PENDING')">Pending</button>
            <button type="button" class="pill" data-tfilter="SETTLED" onclick="setTrackerFilter('SETTLED')">Settled</button>
          </div>
        </div>

        <div class="table-wrap">
          <table class="data-tbl">
            <thead>
              <tr>
                <th>Date</th>
                <th>Pick / Matchup</th>
                <th>Venue</th>
                <th>Entry Line / Odds</th>
                <th>Current / Close</th>
                <th>CLV</th>
                <th class="text-right">Stake</th>
                <th class="text-right">P&amp;L</th>
                <th class="text-right">Status / Action</th>
              </tr>
            </thead>
            <tbody id="tracker-tbody"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- ==================== TAB 3: WALK-FORWARD BACKTEST AUDIT ==================== -->
    <section id="tab-backtest" class="stack-lg hidden">
      <div class="kpi-grid-5" id="bt-kpis"></div>

      <div class="cards-grid-2">
        <div class="panel stack-md">
          <div class="sec-head">
            <h3 class="sec-title">Opening-Line Edge Buckets (Spreads &middot; 2024&ndash;2027)</h3>
            <span class="badge badge-emerald">BPI Consensus Gate</span>
          </div>
          <div class="table-wrap">
            <table class="data-tbl">
              <thead><tr><th>EV Bucket</th><th>Bets</th><th>W-L</th><th>ATS % (95% CI)</th><th>ROI (-110)</th><th>ROI (0%)</th><th>Open&rarr;Close CLV</th></tr></thead>
              <tbody id="bt-spread-tbody"></tbody>
            </table>
          </div>
        </div>

        <div class="panel stack-md">
          <div class="sec-head">
            <h3 class="sec-title">Opening-Line Edge Buckets (Over/Unders &middot; 2024&ndash;2027)</h3>
            <span class="badge badge-sky">4-Season OOF</span>
          </div>
          <div class="table-wrap">
            <table class="data-tbl">
              <thead><tr><th>EV Bucket</th><th>Bets</th><th>W-L</th><th>O/U % (95% CI)</th><th>ROI (-110)</th><th>ROI (0%)</th><th>Open&rarr;Close CLV</th></tr></thead>
              <tbody id="bt-total-tbody"></tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="cards-grid-2">
        <div class="panel stack-md">
          <div class="sec-head">
            <h3 class="sec-title">Season-by-Season Stability (EV &ge; 2.5% vs Opening Line)</h3>
          </div>
          <div class="table-wrap">
            <table class="data-tbl">
              <thead><tr><th>Season</th><th>Spread W%</th><th>Spread ROI(0%)</th><th>Spread CLV</th><th>Total W%</th><th>Total ROI(0%)</th><th>Total CLV</th></tr></thead>
              <tbody id="bt-season-tbody"></tbody>
            </table>
          </div>
        </div>

        <div class="panel stack-md">
          <div class="sec-head">
            <h3 class="sec-title">Accuracy (MAE / RMSE) &amp; Closing-Line Benchmark</h3>
          </div>
          <div class="table-wrap">
            <table class="data-tbl">
              <thead><tr><th>Benchmark</th><th>Sample</th><th>MAE</th><th>RMSE / Win%</th><th>Note</th></tr></thead>
              <tbody id="bt-acc-tbody"></tbody>
            </table>
          </div>
        </div>
      </div>
    </section>

  </div>

  <script>
    const EMBEDDED_PAYLOAD = __DATA_JSON__;
    let SLATE = EMBEDDED_PAYLOAD;
    let TRACKER_STATE = { tracked_bets: [], deleted_ids: [] };
    let ACTIVE_TAB = "games";
    let GAMES_VIEW = "cards";
    let TRACKER_FILTER = "all";
    let CURRENT_TEASER = null;
    const FLAT_STAKE = 25;
    const HIGH_CONF_STAKE = 25;
    const TEASER_STAKE = 10;
    const TEASER_ODDS = 140;
    const TEASER_DEC = 2.4;
    const STORAGE_KEY = "cbb_edge_desk_tracked_v1";
    const IS_MOBILE_UA = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || "");
    const GAME_FILTERS = { tier: "all", bpi: "all", steam: "all" };

    function getVenue() {
      const sel = document.getElementById("venueSelect");
      return (sel && sel.value === "kalshi") ? "kalshi" : "novig";
    }

    function initVenueFromStorage() {
      try {
        const saved = localStorage.getItem("edge_desk_venue");
        if (saved === "kalshi" || saved === "novig") {
          const sel = document.getElementById("venueSelect");
          if (sel) sel.value = saved;
        }
      } catch (_e) {}
      syncVenueUI();
    }

    function syncVenueUI() {
      const v = getVenue();
      const label = v === "kalshi" ? "Kalshi" : "Novig";
      document.querySelectorAll(".venue-col-hdr").forEach(th => { th.textContent = label; });
      const bulkBtn = document.getElementById("btn-novig-bulk-slip");
      if (bulkBtn) bulkBtn.classList.toggle("hidden", v === "kalshi");
      const kBulkBtn = document.getElementById("btn-kalshi-bulk-slip");
      if (kBulkBtn) kBulkBtn.classList.toggle("hidden", v !== "kalshi");
    }

    function cbbHeaders() {
      const h = { "Content-Type": "application/json" };
      try {
        const pin = sessionStorage.getItem("nba_props_pin") || localStorage.getItem("nba_props_pin")
          || sessionStorage.getItem("nba_dashboard_pin") || localStorage.getItem("nba_dashboard_pin") || "";
        if (pin) h["X-App-Pin"] = pin;
      } catch (_e) {}
      return h;
    }

    function esc(s) {
      return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
    }
    function fmtPct(v, d=1) { return (v == null || isNaN(v)) ? "\u2014" : (Number(v) * 100).toFixed(d) + "%"; }
    function fmtSign(v, d=1) { return (v == null || isNaN(v)) ? "\u2014" : ((Number(v) >= 0 ? "+" : "") + Number(v).toFixed(d)); }
    function fmtOdds(v) { return (v == null || isNaN(v)) ? "\u2014" : (Number(v) > 0 ? "+" + Math.round(Number(v)) : String(Math.round(Number(v)))); }
    function fmtDollars(v, signed=false) {
      const n = Number(v || 0);
      const abs = Math.abs(n).toFixed(2);
      if (!signed) return "$" + abs;
      return (n > 0 ? "+$" : n < 0 ? "-$" : "$") + abs;
    }
    function fmtUnitsVal(net, unitSize=FLAT_STAKE) {
      const u = Number(net || 0) / Math.max(1, unitSize);
      return (u > 0 ? "+" : "") + u.toFixed(2) + "u";
    }
    function fmtStake(v) {
      const n = Number(v || FLAT_STAKE);
      return n % 1 ? n.toFixed(2) : String(n);
    }

    function showToast(msg, tone="", ms=3600) {
      const el = document.getElementById("status-toast");
      if (!el) return;
      el.textContent = msg;
      el.className = "toast" + (tone === "ok" ? " toast-ok" : tone === "err" ? " toast-err" : "");
      clearTimeout(window._toastTimer);
      window._toastTimer = setTimeout(() => el.classList.add("hidden"), ms);
    }

    // Exact closed-form Student-t CDF for any even df >= 4 — matches pricing.py & cbb_live.py to machine precision
    function studentTEvenCdf(tVal, df) {
      let v = Math.max(4, Math.floor(Number(df || 14)));
      if (v % 2 !== 0) v += 1;
      const m = v / 2;
      const x = Number(tVal) / Math.sqrt(v);
      const u = 1.0 / (x * x + 1.0);
      let poly = 1.0;
      let coeff = 1.0;
      let uPow = 1.0;
      for (let k = 1; k < m; k++) {
        coeff *= (2.0 * k - 1.0) / (2.0 * k);
        uPow *= u;
        poly += coeff * uPow;
      }
      const val = 0.5 + 0.5 * (x * Math.sqrt(u)) * poly;
      return Math.max(1e-6, Math.min(1.0 - 1e-6, val));
    }

    function studentT14Cdf(tVal) {
      return studentTEvenCdf(tVal, 14);
    }

    function studentT12Cdf(tVal) {
      return studentTEvenCdf(tVal, 12);
    }

    function marginCoverProbs(projMargin, homeSpread, sigma) {
      const sig = Math.max(Number(sigma || 10.6), 3.0);
      const scale = sig * Math.sqrt(12.0 / 14.0);
      const thresh = -Number(homeSpread);
      const isInt = Math.abs(thresh - Math.round(thresh)) < 1e-6;
      if (isInt) {
        const pH = 1.0 - studentT14Cdf((thresh + 0.5 - projMargin) / scale);
        const pA = studentT14Cdf((thresh - 0.5 - projMargin) / scale);
        const denom = Math.max(1e-6, pH + pA);
        return { pHome: pH / denom, pAway: pA / denom };
      }
      const pH = 1.0 - studentT14Cdf((thresh - projMargin) / scale);
      return { pHome: pH, pAway: 1.0 - pH };
    }

    function totalOverProbs(projTotal, totalLine, sigma) {
      const sig = Math.max(Number(sigma || 13.4), 4.0);
      const scale = sig * Math.sqrt(10.0 / 12.0);
      const line = Number(totalLine);
      const isInt = Math.abs(line - Math.round(line)) < 1e-6;
      if (isInt) {
        const pOv = 1.0 - studentT12Cdf((line + 0.5 - projTotal) / scale);
        const pUn = studentT12Cdf((line - 0.5 - projTotal) / scale);
        const denom = Math.max(1e-6, pOv + pUn);
        return { pOver: pOv / denom, pUnder: pUn / denom };
      }
      const pOv = 1.0 - studentT12Cdf((line - projTotal) / scale);
      return { pOver: pOv, pUnder: 1.0 - pOv };
    }

    function probToAmerican(prob) {
      const p = Math.max(0.01, Math.min(0.99, Number(prob)));
      return p >= 0.5 ? Math.round(-100.0 * p / (1.0 - p)) : Math.round(100.0 * (1.0 - p) / p);
    }

    function calcBetPnl(bet) {
      const res = String(bet.result || "PENDING").toUpperCase();
      const stake = Number(bet.stake_dollars || (bet.market === "TEASER" ? TEASER_STAKE : FLAT_STAKE));
      if (res === "LOSS") return -stake;
      if (res === "WIN") {
        const odds = Number(bet.entry_odds || -110);
        const mult = odds > 0 ? (odds / 100.0) : (100.0 / Math.max(Math.abs(odds), 1));
        return stake * mult;
      }
      return 0;
    }

    function loadLocalState() {
      try {
        const raw = localStorage.getItem(STORAGE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (parsed && Array.isArray(parsed.tracked_bets)) {
            TRACKER_STATE = {
              tracked_bets: parsed.tracked_bets,
              deleted_ids: Array.isArray(parsed.deleted_ids) ? parsed.deleted_ids : [],
            };
          }
        }
      } catch (_e) {}
    }

    async function saveTrackerState() {
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(TRACKER_STATE)); } catch (_e) {}
      if (window.location.protocol.startsWith("http")) {
        try {
          await fetch("/api/cbb/state", {
            method: "POST",
            credentials: "same-origin",
            headers: cbbHeaders(),
            body: JSON.stringify(TRACKER_STATE),
          });
        } catch (_e) {}
      }
    }

    async function fetchServerState() {
      if (!window.location.protocol.startsWith("http")) return;
      try {
        const r = await fetch("/api/cbb/state", { cache: "no-store", credentials: "same-origin", headers: cbbHeaders() });
        if (r.ok) {
          const data = await r.json();
          if (data && Array.isArray(data.tracked_bets)) {
            TRACKER_STATE = {
              tracked_bets: data.tracked_bets,
              deleted_ids: Array.isArray(data.deleted_ids) ? data.deleted_ids : [],
            };
            try { localStorage.setItem(STORAGE_KEY, JSON.stringify(TRACKER_STATE)); } catch (_e) {}
          }
        }
      } catch (_e) {}
    }

    async function refreshLiveData(userInitiated=false) {
      const btn = document.getElementById("btn-refresh");
      const txt = document.getElementById("refresh-txt");
      if (userInitiated && btn) { btn.disabled = true; if (txt) txt.textContent = "Refreshing..."; }
      try {
        if (window.location.protocol.startsWith("http")) {
          const r = await fetch("/api/cbb/live" + (userInitiated ? "?refresh=true" : ""), {
            cache: "no-store",
            credentials: "same-origin",
            headers: cbbHeaders(),
          });
          if (r.ok) {
            const live = await r.json();
            if (live && Array.isArray(live.games) && live.games.length > 0) {
              SLATE = live;
              if (userInitiated) {
                showToast(
                  `Refreshed ${live.n_games} D1 games (BPI: ${live.n_bpi_matched || 0}, Novig: ${live.n_novig_matched || 0}, Kalshi: ${live.n_kalshi_matched || 0})`,
                  "ok"
                );
              }
            }
          }
        }
        await fetchServerState();
      } catch (_e) {
        if (userInitiated) showToast("Using cached slate (live refresh unavailable)", "err");
      } finally {
        if (btn) { btn.disabled = false; if (txt) txt.textContent = "Refresh"; }
        renderAll();
      }
    }

    function switchTab(tab) {
      ACTIVE_TAB = tab;
      document.querySelectorAll(".tab-btn").forEach(b => b.setAttribute("data-active", b.dataset.tab === tab ? "true" : "false"));
      ["games", "tracker", "backtest"].forEach(id => {
        const el = document.getElementById("tab-" + id);
        if (el) el.classList.toggle("hidden", id !== tab);
      });
      renderAll();
    }

    function setGamesView(mode) {
      GAMES_VIEW = mode === "table" ? "table" : "cards";
      document.getElementById("btn-view-cards")?.setAttribute("data-active", GAMES_VIEW === "cards" ? "true" : "false");
      document.getElementById("btn-view-table")?.setAttribute("data-active", GAMES_VIEW === "table" ? "true" : "false");
      document.getElementById("gamesGrid")?.classList.toggle("hidden", GAMES_VIEW !== "cards");
      document.getElementById("gamesTableWrap")?.classList.toggle("hidden", GAMES_VIEW !== "table");
      renderGamesSection();
    }

    function setGameFilter(group, val) {
      GAME_FILTERS[group] = val;
      document.querySelectorAll(`#gameFilterPills .pill[data-filter="${group}"]`).forEach(p => {
        p.classList.toggle("pill-active", p.dataset.val === val);
      });
      renderGamesSection();
    }

    function togglePillFilter(group, activeVal) {
      GAME_FILTERS[group] = GAME_FILTERS[group] === activeVal ? "all" : activeVal;
      document.querySelectorAll(`#gameFilterPills .pill[data-filter="${group}"]`).forEach(p => {
        p.classList.toggle("pill-active", GAME_FILTERS[group] === p.dataset.val);
      });
      renderGamesSection();
    }

    function setTrackerFilter(val) {
      TRACKER_FILTER = val;
      document.querySelectorAll("#trackerFilterPills .pill").forEach(p => {
        p.classList.toggle("pill-active", p.dataset.tfilter === val);
      });
      renderTracker();
    }

    function jumpToGameCard(gameId) {
      if (!gameId) return;
      if (ACTIVE_TAB !== "games") switchTab("games");
      if (GAMES_VIEW !== "cards") setGamesView("cards");
      const el = document.getElementById("game-" + gameId);
      if (!el) {
        // Ensure filter isn't hiding the game
        GAME_FILTERS.tier = "all";
        GAME_FILTERS.bpi = "all";
        GAME_FILTERS.steam = "all";
        const cf = document.getElementById("confFilter");
        if (cf) cf.value = "all";
        const si = document.getElementById("gameSearchInput");
        if (si) si.value = "";
        syncFilterPillsUI();
        renderGamesSection();
      }
      const target = document.getElementById("game-" + gameId);
      if (target) {
        target.scrollIntoView({ behavior: "smooth", block: "center" });
        target.classList.add("card-highlight");
        setTimeout(() => target.classList.remove("card-highlight"), 1800);
      }
    }

    function syncFilterPillsUI() {
      document.querySelectorAll("#gameFilterPills .pill").forEach(p => {
        const g = p.dataset.filter;
        const v = p.dataset.val;
        p.classList.toggle("pill-active", GAME_FILTERS[g] === v);
      });
    }

    function getTrackedBet(betId) {
      return (TRACKER_STATE.tracked_bets || []).find(b => b.bet_id === betId) || null;
    }

    function _calcTicketLiveHold(bet, g) {
      if (!bet || !g) return { liveProb: null, liveHoldEvPct: null, bpiEdge: null, bpiTrap: false, ticketLine: null };
      const ticketLine = bet.entry_line != null && !isNaN(Number(bet.entry_line))
        ? Number(bet.entry_line)
        : (bet.market === "SPREAD" && g.home_spread != null
            ? (bet.side === "HOME" ? Number(g.home_spread) : -Number(g.home_spread))
            : (bet.market === "TOTAL" && g.total != null ? Number(g.total) : null));
      let liveProb = null;
      let bpiEdge = null;
      let bpiTrap = false;
      if (bet.market === "SPREAD" && ticketLine != null) {
        const impliedHomeSpread = bet.side === "HOME" ? ticketLine : -ticketLine;
        if (g.model_margin != null) {
          const probs = marginCoverProbs(Number(g.model_margin), impliedHomeSpread, Number(g.sigma_margin || 10.8));
          liveProb = bet.side === "HOME" ? probs.pHome : probs.pAway;
        }
        if (g.bpi_home_mov != null) {
          const ticketMktM = -impliedHomeSpread;
          bpiEdge = Number((bet.side === "HOME" ? (Number(g.bpi_home_mov) - ticketMktM) : (ticketMktM - Number(g.bpi_home_mov))).toFixed(2));
          bpiTrap = bpiEdge <= -2.5;
        }
      } else if (bet.market === "TOTAL" && ticketLine != null && g.model_total != null) {
        const probs = totalOverProbs(Number(g.model_total), ticketLine, Number(g.sigma_total || 13.4));
        liveProb = bet.side === "OVER" ? probs.pOver : probs.pUnder;
      }
      let liveHoldEvPct = null;
      if (liveProb != null && bet.entry_odds != null && !isNaN(Number(bet.entry_odds)) && Number(bet.entry_odds) !== 0) {
        const o = Number(bet.entry_odds);
        const dec = o > 0 ? (1.0 + o / 100.0) : (1.0 + 100.0 / Math.abs(o));
        liveHoldEvPct = Number(((liveProb * dec - 1.0) * 100.0).toFixed(2));
      }
      return { liveProb, liveHoldEvPct, bpiEdge, bpiTrap, ticketLine };
    }

    function isCbbGameStarted(g) {
      if (!g) return false;
      if (g.line_locked || g.is_started) return true;
      const st = String(g.state || "pre").trim().toLowerCase();
      if (st !== "pre") return true;
      if (g.start_time_utc) {
        const ms = Date.parse(g.start_time_utc);
        if (Number.isFinite(ms) && Date.now() >= ms) return true;
      }
      return false;
    }

    function _betCurrentSideStatus(bet) {
      const g = (SLATE.games || []).find(x => String(x.game_id) === String(bet.game_id));
      if (!g || isCbbGameStarted(g)) return { pre: false, started: Boolean(g) };
      const rec = bet.market === "SPREAD" ? g.spread_rec : g.total_rec;
      if (!rec) return { pre: true, pulled: true };
      const nv = bet.market === "SPREAD" ? g.novig_spread : g.novig_total;
      const ka = bet.market === "SPREAD" ? g.kalshi_spread : g.kalshi_total;
      const inferSide = (lbl) => {
        const up = String(lbl || "").trim().toUpperCase();
        if (bet.market === "SPREAD") return up.startsWith(String(g.home_abbr || "").toUpperCase() + " ") ? "HOME" : "AWAY";
        return up.startsWith("OVER") ? "OVER" : "UNDER";
      };
      const nvSame = Boolean(nv && inferSide(nv.label) === bet.side && Number(nv.net_ev_pct) >= 2.0);
      const kaSame = Boolean(ka && inferSide(ka.label) === bet.side && Number(ka.net_ev_pct) >= 2.0);
      const hold = _calcTicketLiveHold(bet, g);
      const ticketPositive = hold.liveHoldEvPct != null && hold.liveHoldEvPct >= 1.0;
      const modelSame = (bet.side === rec.side) && rec.tier !== "PASS";
      return {
        pre: true,
        pulled: false,
        rec,
        bpiTrap: hold.bpiTrap,
        bpiEdge: hold.bpiEdge,
        liveProb: hold.liveProb,
        liveHoldEvPct: hold.liveHoldEvPct,
        stillSupported: !hold.bpiTrap && (ticketPositive || modelSame || nvSame || kaSame),
        sameModelSide: bet.side === rec.side,
      };
    }

    function isBetBuyoutAlert(bet) {
      if (!bet || String(bet.result || "PENDING").toUpperCase() !== "PENDING") return false;
      if (bet.market === "TEASER") return false;
      const st = _betCurrentSideStatus(bet);
      if (!st.pre || st.pulled) return false;
      return !st.stillSupported;
    }

    function buyoutReason(bet) {
      const st = _betCurrentSideStatus(bet);
      if (!st.pre || st.pulled || !st.rec) return "Line pulled \u2014 exit position";
      if (st.bpiTrap) return `BPI Trap (${fmtSign(st.bpiEdge, 1)} pts)`;
      const holdStr = st.liveHoldEvPct != null ? `Ticket EV ${fmtSign(st.liveHoldEvPct, 1)}%` : "";
      if (!st.sameModelSide) return holdStr ? `${holdStr} \u00b7 Model flipped to ${st.rec.label}` : `Model flipped to ${st.rec.label}`;
      return holdStr ? `${holdStr} (now PASS)` : `Model now PASS (${fmtSign(st.rec.ev_110_pct, 1)}% EV)`;
    }

    function steamBadgeHtml(rec) {
      if (!rec) return "";
      const st = rec.steam_status || "NO OPEN";
      const mv = rec.steam_move_pts;
      const mvTxt = mv != null && Math.abs(mv) >= 0.5 ? ` (${fmtSign(mv, 1)})` : "";
      if (st === "FRESH LINE") return `<span class="badge badge-emerald">FRESH${mvTxt}</span>`;
      if (st === "STEAMING") return `<span class="badge badge-sky">STEAMING${mvTxt}</span>`;
      if (st === "STEAMED") return `<span class="badge badge-amber">STEAMED${mvTxt}</span>`;
      if (st === "REVERSE MOVE") return `<span class="badge badge-rose">REV MOVE${mvTxt}</span>`;
      return "";
    }

    function bpiBadgeHtml(rec) {
      if (!rec) return "";
      const st = rec.bpi_status || "NO BPI";
      const ed = rec.bpi_edge_pts;
      const edTxt = ed != null ? ` (${fmtSign(ed, 1)})` : "";
      if (st === "STRONG AGREE") return `<span class="badge badge-bpi-strong" title="ESPN BPI Strong Agree >= +1.5 pts (56.1% 4-yr ATS)">&#9733; BPI STRONG${edTxt}</span>`;
      if (st === "AGREES") return `<span class="badge badge-sky" title="ESPN BPI agrees with model side">BPI AGREES${edTxt}</span>`;
      if (st === "TRAP") return `<span class="badge badge-bpi-trap" title="ESPN BPI disagrees by >= 2.5 pts (51.0% ATS trap)">&#9888; BPI TRAP${edTxt}</span>`;
      return "";
    }

    const CBB_KALSHI_BROWSE_URL = "https://kalshi.com/category/sports/basketball/ncaa-basketball-m/games";

    function buildCbbKalshiUrl(ka) {
      if (!ka) return CBB_KALSHI_BROWSE_URL;
      const tk = String(ka.ticker || "").trim();
      const etRaw = String(ka.event_ticker || "").trim();
      const side = String(ka.contract_side || "").trim().toLowerCase();
      if (tk && tk.includes("-")) {
        const parts = tk.split("-");
        const series = parts[0].toLowerCase();
        const ev = (etRaw || parts.slice(0, 2).join("-")).toLowerCase();
        const slug = series === "kxncaambtotal"
          ? "mens-college-basketball-total-points"
          : (series === "kxncaambspread" ? "mens-college-basketball-spread" : "mens-college-basketball-game");
        const sideQ = (side === "yes" || side === "no") ? `&op_side=buy&op_order_side=${side}&op_order_type=dollars` : "";
        return `https://kalshi.com/markets/${encodeURIComponent(series)}/${slug}/${encodeURIComponent(ev)}?op_market_ticker=${encodeURIComponent(tk)}${sideQ}`;
      }
      if (ka.url) {
        return String(ka.url).replace("/mens-college-basketball-total/", "/mens-college-basketball-total-points/");
      }
      return CBB_KALSHI_BROWSE_URL;
    }

    function venueCellBtnHtml(venue, nv, ka, fallbackSearch="") {
      const targetAttr = IS_MOBILE_UA ? "" : ' target="_blank" rel="noopener noreferrer"';
      if (venue === "kalshi") {
        if (ka && (ka.ticker || ka.url)) {
          const pxC = Math.round(Number(ka.entry_price || 0.5) * 100);
          const kHref = buildCbbKalshiUrl(ka);
          return `<a class="venue-badge-kalshi" href="${esc(kHref)}"${targetAttr} onclick="event.stopPropagation()" title="${esc(ka.label)} @ ${pxC}c (${fmtSign(ka.net_ev_pct,1)}% net EV)">Kalshi ${pxC}&cent; &#8599;</a>`;
        }
        return `<a class="venue-badge-kalshi" href="${CBB_KALSHI_BROWSE_URL}"${targetAttr} onclick="event.stopPropagation()" style="opacity:0.65;" title="Browse Kalshi Men's CBB games (${esc(fallbackSearch)})">Kalshi &#8599;</a>`;
      }
      if (nv && nv.url) {
        const nvHref = (IS_MOBILE_UA && nv.outcome_id)
          ? `novigapp://events/${nv.outcome_id}/novig/${FLAT_STAKE}`
          : nv.url;
        return `<a class="venue-badge-novig" href="${esc(nvHref)}"${targetAttr} onclick="event.stopPropagation()" title="${esc(nv.label)} (${fmtOdds(nv.american_odds)}, ${fmtSign(nv.net_ev_pct,1)}% net EV)">Novig &#8599;</a>`;
      }
      const nvFallback = IS_MOBILE_UA ? "novigapp://" : "https://novig.com";
      return `<a class="venue-badge-novig" href="${nvFallback}"${targetAttr} onclick="event.stopPropagation()" style="opacity:0.65;" title="Open Novig CBB markets (${esc(fallbackSearch)})">Novig &#8599;</a>`;
    }

    function resolveMarketRow(g, market) {
      const venue = getVenue();
      const rec = market === "SPREAD" ? g.spread_rec : g.total_rec;
      if (!rec) return null;
      const nv = market === "SPREAD" ? g.novig_spread : g.novig_total;
      const ka = market === "SPREAD" ? g.kalshi_spread : g.kalshi_total;
      const betId = `cbb_${g.game_id}_${market}`;
      const tracked = getTrackedBet(betId);
      const isConfirmed = Boolean(tracked);
      const isBuyout = isConfirmed && isBetBuyoutAlert(tracked);

      // Prefer selected venue quote within playable odds bounds (-140 max favorite juice to +185 underdog)
      const isPlayableOdds = (o) => o != null && !isNaN(Number(o)) && Number(o) >= -140 && Number(o) <= 185;
      let activeQuote = null;
      if (venue === "novig" && nv && isPlayableOdds(nv.american_odds)) {
        activeQuote = {
          venue: "Novig",
          label: nv.label,
          line: nv.line,
          odds: nv.american_odds,
          evPct: Number(nv.net_ev_pct),
          modelProb: Number(nv.model_prob),
          url: nv.url,
          outcomeId: nv.outcome_id || "",
        };
      } else if (venue === "kalshi" && ka && isPlayableOdds(ka.american_equiv)) {
        let kaLine = ka.line != null ? Number(ka.line) : (ka.strike != null ? Number(ka.strike) : null);
        if (market === "SPREAD" && ka.line == null && ka.label) {
          const mSign = String(ka.label).match(/([+-]\s*\d+(?:\.\d+)?)/);
          if (mSign) kaLine = Number(mSign[1].replace(/\s+/g, ""));
        }
        activeQuote = {
          venue: "Kalshi",
          label: ka.label,
          line: kaLine,
          odds: ka.american_equiv,
          evPct: Number(ka.net_ev_pct),
          modelProb: Number(ka.model_prob),
          url: ka.url,
          outcomeId: "",
        };
      }

      let displayLabel = activeQuote ? activeQuote.label : rec.label;
      let displayOdds = activeQuote ? activeQuote.odds : rec.odds;
      let displayEv = activeQuote ? activeQuote.evPct : Number(rec.ev_110_pct || 0);
      let displayLine = activeQuote && activeQuote.line != null ? Number(activeQuote.line) : Number(rec.line);

      // Resolve exact side for the displayed pick (Novig/Kalshi price discrepancy can make opposite side +EV)
      let displaySide = rec.side;
      if (activeQuote && activeQuote.label) {
        const upLbl = String(activeQuote.label).trim().toUpperCase();
        if (market === "SPREAD") {
          displaySide = upLbl.startsWith(String(g.home_abbr || "").toUpperCase() + " ") ? "HOME" : "AWAY";
        } else {
          displaySide = upLbl.startsWith("OVER") ? "OVER" : "UNDER";
        }
      }

      // If the user already confirmed a bet on this game/market, display THEIR locked ticket line, odds & live hold EV
      // so a subsequent alt-line flip or steam move doesn't mislabel their confirmed position.
      let lockedReasonOverride = "";
      if (isConfirmed && tracked) {
        if (tracked.label) displayLabel = tracked.label;
        if (tracked.side) displaySide = tracked.side;
        if (tracked.entry_line != null && !isNaN(Number(tracked.entry_line))) displayLine = Number(tracked.entry_line);
        if (tracked.entry_odds != null && !isNaN(Number(tracked.entry_odds))) displayOdds = Number(tracked.entry_odds);
        const hold = _calcTicketLiveHold(tracked, g);
        if (hold.liveHoldEvPct != null) {
          displayEv = hold.liveHoldEvPct;
          const fairO = hold.liveProb != null ? fmtOdds(probToAmerican(hold.liveProb)) : "";
          lockedReasonOverride = `Locked on ${tracked.venue || "Exchange"} @ ${fmtOdds(displayOdds)}${fairO ? ` (Live Fair ${fairO})` : ""}`;
        }
      }

      // Compute exact anchored & raw point edges + BPI consensus for the actual displayed side
      let edgePts = Number(rec.edge_pts || 0);
      let rawEdgePts = rec.raw_edge_pts != null ? Number(rec.raw_edge_pts) : edgePts;
      let effRec = rec;
      if (market === "SPREAD" && g.model_margin != null && !isNaN(displayLine)) {
        const impliedHomeSpread = displaySide === "HOME" ? displayLine : -displayLine;
        const mktMargin = -impliedHomeSpread;
        edgePts = displaySide === "HOME" ? (Number(g.model_margin) - mktMargin) : (mktMargin - Number(g.model_margin));
        const rawM = g.raw_model_margin != null ? Number(g.raw_model_margin) : Number(g.model_margin);
        rawEdgePts = displaySide === "HOME" ? (rawM - mktMargin) : (mktMargin - rawM);
        if (g.bpi_home_mov != null) {
          const bpiEdge = Number(((displaySide === "HOME" ? (Number(g.bpi_home_mov) - mktMargin) : (mktMargin - Number(g.bpi_home_mov)))).toFixed(2));
          const bpiStatus = bpiEdge >= 1.5 ? "STRONG AGREE" : (bpiEdge > 0 ? "AGREES" : (bpiEdge <= -2.5 ? "TRAP" : "NEUTRAL"));
          effRec = { ...rec, bpi_status: bpiStatus, bpi_edge_pts: bpiEdge };
        }
      } else if (market === "TOTAL" && g.model_total != null && !isNaN(displayLine)) {
        edgePts = displaySide === "OVER" ? (Number(g.model_total) - displayLine) : (displayLine - Number(g.model_total));
        const rawT = g.raw_model_total != null ? Number(g.raw_model_total) : Number(g.model_total);
        rawEdgePts = displaySide === "OVER" ? (rawT - displayLine) : (displayLine - rawT);
      }

      const rawAgrees = rawEdgePts > 0;
      const minD1Gp = Math.min(Number(g.home_d1_gp ?? 10), Number(g.away_d1_gp ?? 10));
      const isExtremeTotalSmallSample = market === "TOTAL" && !isNaN(displayLine) && (displayLine >= 165 || displayLine <= 122) && minD1Gp < 8;
      const isBadSteam = ["STEAMED", "REVERSE MOVE"].includes(rec.steam_status);
      const oddsOk = isPlayableOdds(displayOdds);

      const isBpiStrong = market === "SPREAD" && effRec.bpi_status === "STRONG AGREE";
      const isBpiTrap = market === "SPREAD" && effRec.bpi_status === "TRAP";
      const isHighConf = rawAgrees && !isBadSteam && oddsOk && !isExtremeTotalSmallSample
        && ((rec.tier === "STRONG" && displaySide === rec.side) || (isBpiStrong && displayEv >= 2.5));
      // Strict flat 1.0u ($25) sizing on all new CBB bets (preserve existing recorded stake on confirmed tickets)
      const stakeDollars = (isConfirmed && tracked && tracked.stake_dollars != null)
        ? Number(tracked.stake_dollars)
        : FLAT_STAKE;
      const unitMult = Number((stakeDollars / FLAT_STAKE).toFixed(2));

      const isStarted = isCbbGameStarted(g);
      const qualifiesModel = ["STRONG", "PLAY"].includes(rec.tier) && rawAgrees && !isBpiTrap && !isBadSteam && oddsOk && !isExtremeTotalSmallSample;
      const qualifiesVenue = Boolean(activeQuote && activeQuote.evPct >= 3.5 && rawAgrees && !isBadSteam && !isBpiTrap && oddsOk && !isExtremeTotalSmallSample);
      const qualifies = !isStarted && (qualifiesModel || qualifiesVenue);

      const fairLineStr = market === "SPREAD"
        ? `${g.home_abbr} ${fmtSign(g.fair_home_spread, 1)}`
        : `O/U ${Number(g.model_total).toFixed(1)}`;
      const fairSubStr = market === "SPREAD" && g.bpi_fair_home_spread != null
        ? `BPI ${g.home_abbr} ${fmtSign(g.bpi_fair_home_spread, 1)}`
        : (market === "SPREAD" ? `Open ${rec.open_team_line != null ? fmtSign(rec.open_team_line, 1) : "\u2014"}` : `Open ${rec.open_line != null ? Number(rec.open_line).toFixed(1) : "\u2014"}`);
      const reasonTxt = lockedReasonOverride
        || ((activeQuote && activeQuote.evPct >= 3.5 && displayEv > Number(rec.ev_110_pct || -99))
          ? `${activeQuote.venue} 0%-vig order book (${fmtOdds(activeQuote.odds)} vs Fair ${fmtOdds(probToAmerican(activeQuote.modelProb))})`
          : (rec.tier_reason || ""));

      return {
        betId,
        gameId: g.game_id,
        game: g,
        market,
        side: displaySide,
        line: displayLine,
        rec: { ...effRec, tier_reason: reasonTxt },
        nv,
        ka,
        activeQuote,
        label: displayLabel,
        odds: displayOdds,
        evPct: displayEv,
        edgePts,
        rawEdgePts,
        rawAgrees,
        fairLineStr,
        fairSubStr,
        isBpiStrong,
        isBpiTrap,
        isHighConf,
        stakeDollars,
        unitMult,
        isStarted,
        qualifies,
        isConfirmed,
        tracked,
        isBuyout: isStarted ? false : isBuyout,
        buyoutMsg: (!isStarted && isBuyout) ? buyoutReason(tracked) : "",
        sortTime: g.start_time_utc ? Date.parse(g.start_time_utc) : 9e15,
      };
    }

    function getRecommendedRows() {
      const games = SLATE.games || [];
      const spreads = [];
      const totals = [];
      for (const g of games) {
        if (g.state === "post") continue;
        const sp = resolveMarketRow(g, "SPREAD");
        if (sp && (sp.qualifies || sp.isConfirmed)) spreads.push(sp);
        const tot = resolveMarketRow(g, "TOTAL");
        if (tot && (tot.qualifies || tot.isConfirmed)) totals.push(tot);
      }
      const sorter = (a, b) =>
        (Number(b.isBuyout) - Number(a.isBuyout))
        || (Number(b.isConfirmed) - Number(a.isConfirmed))
        || (Number(b.isHighConf) - Number(a.isHighConf))
        || (b.evPct - a.evPct)
        || (a.sortTime - b.sortTime);
      spreads.sort(sorter);
      totals.sort(sorter);
      return { spreads, totals };
    }

    function computeDailyTeaser() {
      const games = (SLATE.games || []).filter(g => !isCbbGameStarted(g) && g.home_spread != null && g.model_margin != null);
      const candidates = [];
      for (const g of games) {
        const hs = Number(g.home_spread);
        if (Math.abs(hs) > 16.5) continue; // avoid blowout garbage-time volatility
        const bpiMov = g.bpi_home_mov != null ? Number(g.bpi_home_mov) : null;
        // Evaluate Home +5 pts vs Away +5 pts
        const homeTeased = hs + 5.0;
        const awayTeased = -hs + 5.0;
        const pHomeTeased = marginCoverProbs(Number(g.model_margin), homeTeased, Number(g.sigma_margin || 10.8)).pHome;
        const pAwayTeased = marginCoverProbs(Number(g.model_margin), -awayTeased, Number(g.sigma_margin || 10.8)).pAway;

        const sideOpts = [
          {
            side: "HOME",
            team: g.home_abbr,
            origSpread: hs,
            teasedSpread: homeTeased,
            prob: pHomeTeased,
            bpiEdge: bpiMov != null ? (bpiMov - (-hs)) : 0,
          },
          {
            side: "AWAY",
            team: g.away_abbr,
            origSpread: -hs,
            teasedSpread: awayTeased,
            prob: pAwayTeased,
            bpiEdge: bpiMov != null ? ((-hs) - bpiMov) : 0,
          },
        ].filter(o => o.bpiEdge > -2.5); // exclude BPI Traps

        if (!sideOpts.length) continue;
        sideOpts.sort((a, b) => b.prob - a.prob);
        const best = sideOpts[0];
        candidates.push({
          game_id: g.game_id,
          game: g.matchup,
          status: g.status_detail || g.game_date,
          side: best.side,
          team: best.team,
          orig_label: `${best.team} ${fmtSign(best.origSpread, 1)}`,
          teased_label: `${best.team} ${fmtSign(best.teasedSpread, 1)}`,
          orig_spread: best.origSpread,
          teased_spread: best.teasedSpread,
          teased_model_prob: best.prob,
          bpi_edge: best.bpiEdge,
          steam_status: g.spread_rec ? g.spread_rec.steam_status : "",
          novig_url: g.novig_spread ? g.novig_spread.url : "",
        });
      }
      candidates.sort((a, b) => b.teased_model_prob - a.teased_model_prob);
      const legs = candidates.slice(0, 3);
      if (legs.length < 3) return null;
      const jointProb = legs[0].teased_model_prob * legs[1].teased_model_prob * legs[2].teased_model_prob;
      const ev = jointProb * TEASER_DEC - 1.0;
      const betId = `cbb_teaser_${SLATE.slate_date || "slate"}_${legs.map(l => l.game_id).join("_")}`;
      return {
        bet_id: betId,
        game_date: SLATE.slate_date || (legs[0] && (SLATE.dates_covered || [""])[0]) || "",
        legs,
        joint_prob: jointProb,
        teaser_odds: TEASER_ODDS,
        implied_prob: 1.0 / TEASER_DEC,
        fair_odds: probToAmerican(jointProb),
        ev,
        payout_10: TEASER_STAKE * TEASER_DEC,
      };
    }

    async function confirmMarketBet(gameId, market) {
      const g = (SLATE.games || []).find(x => String(x.game_id) === String(gameId));
      if (!g) return;
      const row = resolveMarketRow(g, market);
      if (!row) return;
      if (row.isConfirmed) {
        await buyOutBet(row.betId, "Removed confirmed position from tracker.");
        return;
      }
      TRACKER_STATE.deleted_ids = (TRACKER_STATE.deleted_ids || []).filter(id => id !== row.betId);
      TRACKER_STATE.tracked_bets.unshift({
        bet_id: row.betId,
        game_id: g.game_id,
        game_date: g.game_date,
        matchup: g.matchup,
        market: market,
        side: row.side,
        label: row.label,
        entry_line: !isNaN(row.line) ? row.line : row.rec.line,
        entry_odds: row.odds,
        venue: row.activeQuote ? row.activeQuote.venue : (getVenue() === "kalshi" ? "Kalshi" : "Novig"),
        stake_dollars: row.stakeDollars,
        model_prob: row.activeQuote ? row.activeQuote.modelProb : row.rec.model_prob,
        ev_pct: row.evPct,
        kelly_pct: row.rec.kelly_pct,
        confirmed_at: new Date().toISOString(),
        result: "PENDING",
      });
      await saveTrackerState();
      showToast(`Confirmed ${row.label} ($${fmtStake(row.stakeDollars)}) — tracking live CLV & Buy Out alerts.`, "ok");
      renderAll();
    }

    async function toggleConfirmTeaser() {
      if (!CURRENT_TEASER) return;
      const t = CURRENT_TEASER;
      const existing = getTrackedBet(t.bet_id);
      if (existing) {
        await buyOutBet(t.bet_id, "Removed confirmed 5-pt teaser.");
        return;
      }
      TRACKER_STATE.deleted_ids = (TRACKER_STATE.deleted_ids || []).filter(id => id !== t.bet_id);
      TRACKER_STATE.tracked_bets.unshift({
        bet_id: t.bet_id,
        game_id: 0,
        game_date: t.game_date,
        matchup: t.legs.map(l => l.game).join(" / "),
        market: "TEASER",
        side: "TEASER",
        label: "3-Team 5-Pt Teaser: " + t.legs.map(l => l.teased_label).join(" + "),
        entry_line: 5.0,
        entry_odds: TEASER_ODDS,
        venue: getVenue() === "kalshi" ? "Kalshi" : "Novig",
        stake_dollars: TEASER_STAKE,
        model_prob: Number(t.joint_prob.toFixed(4)),
        ev_pct: Number((t.ev * 100).toFixed(2)),
        kelly_pct: 1.0,
        legs: t.legs,
        confirmed_at: new Date().toISOString(),
        result: "PENDING",
      });
      await saveTrackerState();
      showToast("Confirmed 3-Team 5-Pt Teaser ($10 stake).", "ok");
      renderAll();
    }

    async function buyOutBet(betId, customMsg="Bought out & removed position from dashboard.") {
      TRACKER_STATE.tracked_bets = (TRACKER_STATE.tracked_bets || []).filter(b => b.bet_id !== betId);
      const del = new Set(TRACKER_STATE.deleted_ids || []);
      del.add(betId);
      TRACKER_STATE.deleted_ids = Array.from(del);
      await saveTrackerState();
      showToast(customMsg, "ok");
      renderAll();
    }

    function getCbbUnconfirmedNovigSingles(recData = null) {
      const data = recData || getRecommendedRows();
      const unconfAll = [...(data.spreads || []), ...(data.totals || [])].filter(
        r => !r.isConfirmed && !r.isBuyout && !r.isStarted && r.game && !isCbbGameStarted(r.game)
      );
      const matched = [];
      const unmatched = [];
      for (const r of unconfAll) {
        const g = r.game;
        const nv = r.nv;
        const oid = nv && nv.outcome_id ? String(nv.outcome_id).trim() : "";
        const nvUrl = nv && nv.url ? String(nv.url).trim() : "";
        const hasNovig = Boolean(oid || nvUrl);
        const evPct = (nv && nv.net_ev_pct != null && !isNaN(Number(nv.net_ev_pct)))
          ? Number(nv.net_ev_pct)
          : Number(r.evPct || 0);
        const odds = (nv && nv.american_odds != null && !isNaN(Number(nv.american_odds)))
          ? Number(nv.american_odds)
          : Number(r.odds || -110);
        const item = {
          uid: r.betId,
          scope: r.market === "TOTAL" ? "TOTAL" : "SPREAD",
          catTag: r.market === "TOTAL" ? "O/U" : "SPREAD",
          label: (nv && nv.label) ? String(nv.label) : r.label,
          matchup: g.matchup,
          gameKey: String(g.game_id || g.matchup || r.betId),
          timeLabel: g.status_detail || g.game_date || "",
          sortTime: r.sortTime,
          evPct,
          odds,
          outcomeId: oid,
          nvUrl,
          hasNovig,
          rowRef: r,
        };
        if (hasNovig) matched.push(item);
        else unmatched.push(item);
      }
      const byTip = (a, b) => (a.sortTime - b.sortTime) || (b.evPct - a.evPct);
      matched.sort(byTip);
      unmatched.sort(byTip);
      return { all: unconfAll, matched, unmatched };
    }

    function partitionIntoCbbGameSafeWaves(selectedItems, maxPerWave = 10) {
      const waves = [];
      for (const item of selectedItems || []) {
        const gameKey = String(item.gameKey || item.matchup || item.uid || "").trim();
        let placed = false;
        for (const w of waves) {
          if (w.length < maxPerWave && !w.some(x => String(x.gameKey || x.matchup || x.uid || "").trim() === gameKey)) {
            w.push(item);
            placed = true;
            break;
          }
        }
        if (!placed) waves.push([item]);
      }
      return waves;
    }

    function buildCbbNovigSingleHref(item, stake = FLAT_STAKE) {
      const amt = Math.max(1, Math.round(Number(stake || FLAT_STAKE)));
      if (item && item.outcomeId) {
        return IS_MOBILE_UA
          ? `novigapp://events/${item.outcomeId}/novig/${amt}`
          : `https://novig.com/events/${item.outcomeId}/novig/${amt}`;
      }
      if (item && item.nvUrl) return item.nvUrl;
      return IS_MOBILE_UA ? "novigapp://" : "https://novig.com/markets";
    }

    function buildCbbNovigSlipHref(items, stake = FLAT_STAKE) {
      const amt = Math.max(1, Math.round(Number(stake || FLAT_STAKE)));
      const oids = [...new Set((items || []).map(x => x && x.outcomeId).filter(Boolean))];
      if (oids.length) {
        return IS_MOBILE_UA
          ? `novigapp://events/${oids.join(",")}/novig/${amt}`
          : `https://novig.com/events/${oids.join(",")}/novig/${amt}`;
      }
      if (items && items.length === 1 && items[0].nvUrl) return items[0].nvUrl;
      return IS_MOBILE_UA ? "novigapp://" : "https://novig.com/markets";
    }

    let _cbbNbmState = { scope: "ALL", excluded: new Set(), stakeByUid: new Map(), defaultStake: FLAT_STAKE };

    function getCbbNovigRowStake(uid) {
      if (_cbbNbmState.stakeByUid.has(uid)) {
        const v = Number(_cbbNbmState.stakeByUid.get(uid));
        if (Number.isFinite(v) && v >= 1) return Math.min(5000, Math.round(v * 100) / 100);
      }
      return Math.max(1, Math.min(5000, Number(_cbbNbmState.defaultStake || FLAT_STAKE)));
    }

    function ensureCbbNovigBulkModal() {
      let el = document.getElementById("novig-bulk-modal");
      if (el) return el;
      const targetAttr = IS_MOBILE_UA ? "" : ' target="_blank" rel="noopener noreferrer"';
      el = document.createElement("div");
      el.id = "novig-bulk-modal";
      el.setAttribute("role", "dialog");
      el.setAttribute("aria-modal", "true");
      el.style.cssText = "position:fixed;inset:0;z-index:9998;display:none;align-items:center;justify-content:center;background:rgba(2,6,23,0.82);backdrop-filter:blur(4px);padding:14px;";
      el.innerHTML = `
        <div style="width:100%;max-width:560px;max-height:90vh;display:flex;flex-direction:column;background:#0f172a;border:1px solid rgba(168,85,247,0.5);border-radius:14px;padding:18px;box-shadow:0 20px 50px rgba(0,0,0,0.65);color:#f1f5f9;">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:10px;">
            <div>
              <div style="font-size:11px;font-weight:800;letter-spacing:0.06em;text-transform:uppercase;color:#d8b4fe;">Novig Bulk Singles Slip</div>
              <div id="nbm-title" style="font-size:16px;font-weight:800;margin-top:2px;">All Unconfirmed CBB Bets</div>
              <div id="nbm-sub" style="font-size:11.5px;color:#94a3b8;margin-top:2px;">Only adds picks not yet confirmed &amp; locked in.</div>
            </div>
            <button id="nbm-close" type="button" aria-label="Close" style="background:transparent;border:none;color:#94a3b8;font-size:22px;cursor:pointer;line-height:1;">&times;</button>
          </div>
          <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px;">
            <div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;">
              <div id="nbm-scopes" class="badge-row" style="gap:6px;">
                <button type="button" class="pill pill-active" data-nbm-scope="ALL">All</button>
                <button type="button" class="pill" data-nbm-scope="SPREAD">Spreads</button>
                <button type="button" class="pill" data-nbm-scope="TOTAL">O/U</button>
              </div>
              <button id="nbm-select-all" type="button" class="btn btn-xs" style="background:#0b1220;border-color:#334155;color:#cbd5e1;">Select All</button>
              <button id="nbm-clear-all" type="button" class="btn btn-xs" style="background:#0b1220;border-color:#334155;color:#cbd5e1;">Clear</button>
            </div>
            <div style="display:flex;align-items:center;gap:6px;">
              <label for="nbm-stake" style="font-size:11.5px;color:#94a3b8;font-weight:600;">Set All ($)</label>
              <input id="nbm-stake" type="number" inputmode="decimal" min="1" max="5000" step="1" value="${FLAT_STAKE}" style="width:68px;padding:4px 7px;border-radius:7px;background:#020617;border:1px solid #334155;color:#f8fafc;font-weight:700;font-size:12px;" />
            </div>
          </div>
          <div style="background:rgba(168,85,247,0.1);border:1px solid rgba(168,85,247,0.3);border-radius:9px;padding:8px 10px;font-size:11.5px;color:#e9d5ff;margin-bottom:10px;line-height:1.4;">
            <strong>Tip:</strong> Loads all checked picks into your Novig slip at once. Inside Novig, tap the <strong>Singles / Straight</strong> tab to place each individually (instead of Parlay). If multiple picks share a game (Spread + O/U) or exceed 10 legs, use the 1-per-game waves below. After placing, tap <strong>Confirm &amp; Lock In</strong> below to track them in your dashboard.
          </div>
          <div id="nbm-list" style="overflow-y:auto;flex:1;min-height:80px;max-height:42vh;display:flex;flex-direction:column;gap:6px;padding-right:2px;margin-bottom:10px;"></div>
          <div id="nbm-unmatched" style="display:none;font-size:11px;color:#94a3b8;background:#020617;border:1px solid #1e293b;border-radius:8px;padding:7px 9px;margin-bottom:10px;"></div>
          <div id="nbm-batches" style="display:none;flex-wrap:wrap;gap:6px;margin-bottom:8px;"></div>
          <div style="display:flex;flex-direction:column;gap:8px;">
            <a id="nbm-open" href="novigapp://"${targetAttr} class="btn" style="width:100%;padding:10px;font-weight:800;text-align:center;text-decoration:none;background:rgba(168,85,247,0.3);color:#f3e8ff;border:1px solid rgba(168,85,247,0.65);">Open Singles in Novig &#8599;</a>
            <button id="nbm-confirm-all" type="button" class="btn btn-primary" style="width:100%;padding:9px;font-weight:800;">Confirm &amp; Lock In Selected Bets &#10003;</button>
          </div>
        </div>`;
      document.body.appendChild(el);
      el.addEventListener("click", (e) => { if (e.target === el) el.style.display = "none"; });
      el.querySelector("#nbm-close").addEventListener("click", () => { el.style.display = "none"; });
      el.querySelector("#nbm-stake").addEventListener("input", () => {
        const raw = Number(el.querySelector("#nbm-stake").value);
        if (!Number.isFinite(raw) || raw < 1) return;
        const val = Math.min(5000, Math.round(raw * 100) / 100);
        _cbbNbmState.defaultStake = val;
        _cbbNbmState.stakeByUid.clear();
        el.querySelectorAll("[data-nbm-stake-uid]").forEach(inp => {
          inp.value = fmtStake(val);
        });
        updateCbbNovigBulkSummaryAndActions();
      });
      el.querySelectorAll("[data-nbm-scope]").forEach(b => {
        b.addEventListener("click", () => {
          _cbbNbmState.scope = b.dataset.nbmScope;
          renderCbbNovigBulkModal();
        });
      });
      el.querySelector("#nbm-select-all").addEventListener("click", () => {
        const { matched } = getCbbUnconfirmedNovigSingles();
        const visible = _cbbNbmState.scope === "ALL" ? matched : matched.filter(x => x.scope === _cbbNbmState.scope);
        visible.forEach(x => _cbbNbmState.excluded.delete(x.uid));
        renderCbbNovigBulkModal();
      });
      el.querySelector("#nbm-clear-all").addEventListener("click", () => {
        const { matched } = getCbbUnconfirmedNovigSingles();
        const visible = _cbbNbmState.scope === "ALL" ? matched : matched.filter(x => x.scope === _cbbNbmState.scope);
        visible.forEach(x => _cbbNbmState.excluded.add(x.uid));
        renderCbbNovigBulkModal();
      });
      return el;
    }

    function updateCbbNovigBulkSummaryAndActions(cachedData = null) {
      const el = ensureCbbNovigBulkModal();
      const { all, matched } = cachedData || getCbbUnconfirmedNovigSingles();
      const defaultStake = Math.max(1, Math.min(5000, Number(_cbbNbmState.defaultStake || FLAT_STAKE)));
      const targetAttr = IS_MOBILE_UA ? "" : ' target="_blank" rel="noopener noreferrer"';
      const visibleMatched = _cbbNbmState.scope === "ALL" ? matched : matched.filter(x => x.scope === _cbbNbmState.scope);
      const selected = visibleMatched.filter(x => !_cbbNbmState.excluded.has(x.uid));
      const totalRisk = selected.reduce((acc, item) => acc + getCbbNovigRowStake(item.uid), 0);

      el.querySelector("#nbm-title").textContent = all.length === 0
        ? "All Recommended CBB Bets Confirmed"
        : `${selected.length} Unconfirmed CBB ${selected.length === 1 ? "Bet" : "Bets"} Ready for Novig`;
      el.querySelector("#nbm-sub").textContent = all.length === 0
        ? "Every active CBB recommendation is already confirmed & locked in your tracker."
        : `$${fmtStake(totalRisk)} total across ${selected.length} single ${selected.length === 1 ? "bet" : "bets"} (default $${fmtStake(defaultStake)}/bet · edit any bet below)`;

      // Sync individual row Novig links with any edited stake without redrawing inputs
      for (const item of visibleMatched) {
        const safeUid = (typeof CSS !== "undefined" && typeof CSS.escape === "function")
          ? CSS.escape(item.uid)
          : String(item.uid).replace(/"/g, '\\"');
        const linkEl = el.querySelector(`[data-nbm-single-uid="${safeUid}"]`);
        if (linkEl) {
          const rowStake = getCbbNovigRowStake(item.uid);
          linkEl.href = buildCbbNovigSingleHref(item, rowStake);
          linkEl.title = `Open just this $${fmtStake(rowStake)} single bet on Novig`;
        }
      }

      const openBtn = el.querySelector("#nbm-open");
      const confirmBtn = el.querySelector("#nbm-confirm-all");
      const batchesEl = el.querySelector("#nbm-batches");
      const slipStake = Math.round(defaultStake);
      if (selected.length) {
        openBtn.href = buildCbbNovigSlipHref(selected, slipStake);
        openBtn.textContent = `Open All ${selected.length} ${selected.length === 1 ? "Single" : "Singles"} in Novig App \u2197`;
        openBtn.style.pointerEvents = "auto";
        openBtn.style.opacity = "1";
        confirmBtn.disabled = false;
        confirmBtn.textContent = `Confirm & Lock In All ${selected.length} ${selected.length === 1 ? "Bet" : "Bets"} ($${fmtStake(totalRisk)}) \u2713`;
        confirmBtn.onclick = () => confirmBulkCbbNovigBets(selected, confirmBtn);
      } else {
        openBtn.href = IS_MOBILE_UA ? "novigapp://" : "https://novig.com/markets";
        openBtn.textContent = "No Unconfirmed Bets Selected";
        openBtn.style.pointerEvents = "none";
        openBtn.style.opacity = "0.5";
        confirmBtn.disabled = true;
        confirmBtn.textContent = "Confirm & Lock In Selected Bets \u2713";
        confirmBtn.onclick = null;
      }

      const waves = partitionIntoCbbGameSafeWaves(selected, 10);
      if (waves.length > 1) {
        batchesEl.style.display = "flex";
        batchesEl.innerHTML = `<span style="font-size:11px;color:#94a3b8;align-self:center;">1-per-game waves (avoids same-game parlay grouping):</span>` + waves.map((w, idx) =>
          `<a href="${esc(buildCbbNovigSlipHref(w, slipStake))}"${targetAttr} class="btn btn-xs" style="background:rgba(168,85,247,0.18);color:#e9d5ff;border-color:rgba(168,85,247,0.45);text-decoration:none;">Wave ${idx + 1} (${w.length}) &#8599;</a>`
        ).join("");
      } else {
        batchesEl.style.display = "none";
        batchesEl.innerHTML = "";
      }
    }

    function renderCbbNovigBulkModal() {
      const el = ensureCbbNovigBulkModal();
      const data = getCbbUnconfirmedNovigSingles();
      const { all, matched, unmatched } = data;
      const targetAttr = IS_MOBILE_UA ? "" : ' target="_blank" rel="noopener noreferrer"';

      const cntAll = matched.length;
      const cntSpreads = matched.filter(x => x.scope === "SPREAD").length;
      const cntTotals = matched.filter(x => x.scope === "TOTAL").length;
      el.querySelectorAll("[data-nbm-scope]").forEach(b => {
        const sc = b.dataset.nbmScope;
        b.classList.toggle("pill-active", sc === _cbbNbmState.scope);
        if (sc === "ALL") b.textContent = `All (${cntAll})`;
        else if (sc === "SPREAD") b.textContent = `Spreads (${cntSpreads})`;
        else if (sc === "TOTAL") b.textContent = `O/U (${cntTotals})`;
      });

      const visibleMatched = _cbbNbmState.scope === "ALL" ? matched : matched.filter(x => x.scope === _cbbNbmState.scope);
      const visibleUnmatched = _cbbNbmState.scope === "ALL" ? unmatched : unmatched.filter(x => x.scope === _cbbNbmState.scope);

      const listEl = el.querySelector("#nbm-list");
      if (!visibleMatched.length) {
        listEl.innerHTML = `<div class="text-center text-muted" style="padding:18px;font-size:12.5px;">${
          all.length === 0
            ? "Nothing to add — all recommended CBB picks are already confirmed &amp; locked in!"
            : "No unconfirmed CBB picks in this tab have a live Novig market right now."
        }</div>`;
      } else {
        listEl.innerHTML = visibleMatched.map(item => {
          const checked = !_cbbNbmState.excluded.has(item.uid);
          const rowStake = getCbbNovigRowStake(item.uid);
          const catCls = item.catTag === "O/U" ? "badge-sky" : "badge-amber";
          const singleHref = buildCbbNovigSingleHref(item, rowStake);
          return `
            <div style="display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:9px;border:1px solid ${checked ? "rgba(168,85,247,0.45)" : "#1e293b"};background:#020617;">
              <label style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex:1;min-width:0;cursor:pointer;">
                <span style="display:flex;align-items:center;gap:8px;min-width:0;">
                  <input type="checkbox" data-nbm-uid="${esc(item.uid)}" ${checked ? "checked" : ""} style="accent-color:#a855f7;width:15px;height:15px;flex-shrink:0;" />
                  <span style="min-width:0;">
                    <span style="display:block;font-weight:700;font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(item.label)}</span>
                    <span style="display:block;font-size:11px;color:#94a3b8;">${esc(item.matchup)}${item.timeLabel ? ` &middot; ${esc(item.timeLabel)}` : ""}</span>
                  </span>
                </span>
                <span style="text-align:right;white-space:nowrap;flex-shrink:0;">
                  <span class="badge ${catCls}" style="font-size:9.5px;padding:1px 6px;">${item.catTag}</span>
                  <span class="num fw-bold" style="font-size:12px;margin-left:4px;">${fmtOdds(item.odds)}</span>
                  <span class="num text-emerald" style="font-size:11px;display:block;">${fmtSign(item.evPct, 1)}% EV</span>
                </span>
              </label>
              <span style="display:inline-flex;align-items:center;gap:2px;background:#0b1220;border:1px solid #334155;border-radius:7px;padding:2px 5px;flex-shrink:0;" title="Custom stake ($) for this bet">
                <span style="font-size:11px;color:#94a3b8;font-weight:700;">$</span>
                <input type="number" inputmode="decimal" min="1" max="5000" step="1" data-nbm-stake-uid="${esc(item.uid)}" value="${fmtStake(rowStake)}" style="width:44px;background:transparent;border:none;outline:none;color:#f8fafc;font-weight:800;font-size:12px;font-variant-numeric:tabular-nums;" />
              </span>
              <a href="${esc(singleHref)}"${targetAttr} data-nbm-single-uid="${esc(item.uid)}" class="venue-badge-novig" style="text-decoration:none;flex-shrink:0;" title="Open just this $${fmtStake(rowStake)} single bet on Novig">Novig &#8599;</a>
            </div>`;
        }).join("");

        listEl.querySelectorAll("[data-nbm-uid]").forEach(cb => {
          cb.addEventListener("change", () => {
            const uid = cb.dataset.nbmUid;
            if (cb.checked) _cbbNbmState.excluded.delete(uid);
            else _cbbNbmState.excluded.add(uid);
            renderCbbNovigBulkModal();
          });
        });

        listEl.querySelectorAll("[data-nbm-stake-uid]").forEach(inp => {
          inp.addEventListener("input", () => {
            const uid = inp.dataset.nbmStakeUid;
            const raw = Number(inp.value);
            if (!Number.isFinite(raw) || raw < 1) return;
            _cbbNbmState.stakeByUid.set(uid, Math.min(5000, Math.round(raw * 100) / 100));
            updateCbbNovigBulkSummaryAndActions();
          });
        });
      }

      const unmEl = el.querySelector("#nbm-unmatched");
      if (visibleUnmatched.length) {
        unmEl.style.display = "block";
        unmEl.innerHTML = `<strong style="color:#cbd5e1;">Not currently listed on Novig (${visibleUnmatched.length}):</strong> ${visibleUnmatched.map(u => esc(u.label)).join(" &middot; ")}`;
      } else {
        unmEl.style.display = "none";
      }

      updateCbbNovigBulkSummaryAndActions(data);
    }

    async function confirmBulkCbbNovigBets(selectedItems, btnEl) {
      const items = (selectedItems || []).filter(x => x && x.rowRef && x.rowRef.game);
      if (!items.length) return;
      if (btnEl) {
        btnEl.disabled = true;
        btnEl.textContent = `Locking ${items.length} ${items.length === 1 ? "bet" : "bets"}...`;
      }
      const nowIso = new Date().toISOString();
      let added = 0;
      for (const it of items) {
        const r = it.rowRef;
        const g = r.game;
        if (getTrackedBet(r.betId)) continue;
        const rowStake = getCbbNovigRowStake(it.uid);
        const nv = r.nv;
        const entryLine = (nv && nv.line != null && !isNaN(Number(nv.line)))
          ? Number(nv.line)
          : (!isNaN(r.line) ? r.line : r.rec.line);
        const entryOdds = (nv && nv.american_odds != null && !isNaN(Number(nv.american_odds)))
          ? Number(nv.american_odds)
          : r.odds;
        const entryProb = (nv && nv.model_prob != null && !isNaN(Number(nv.model_prob)))
          ? Number(nv.model_prob)
          : (r.activeQuote ? r.activeQuote.modelProb : r.rec.model_prob);
        TRACKER_STATE.deleted_ids = (TRACKER_STATE.deleted_ids || []).filter(id => id !== r.betId);
        TRACKER_STATE.tracked_bets.unshift({
          bet_id: r.betId,
          game_id: g.game_id,
          game_date: g.game_date,
          matchup: g.matchup,
          market: r.market,
          side: r.side,
          label: it.label || r.label,
          entry_line: entryLine,
          entry_odds: entryOdds,
          venue: "Novig",
          stake_dollars: rowStake,
          model_prob: entryProb,
          ev_pct: it.evPct != null ? it.evPct : r.evPct,
          kelly_pct: r.rec.kelly_pct,
          confirmed_at: nowIso,
          result: "PENDING",
        });
        added++;
      }
      if (added > 0) {
        await saveTrackerState();
      }
      const modal = document.getElementById("novig-bulk-modal");
      if (modal) modal.style.display = "none";
      if (added > 0) {
        showToast(`Confirmed & locked in ${added} CBB Novig ${added === 1 ? "bet" : "bets"} — removed from future Novig slips.`, "ok");
        renderAll();
      } else {
        showToast("All selected bets were already confirmed & locked in.", "");
      }
    }

    function openNovigBulkSlip() {
      _cbbNbmState.excluded = new Set();
      _cbbNbmState.stakeByUid = new Map();
      _cbbNbmState.defaultStake = FLAT_STAKE;
      const el = ensureCbbNovigBulkModal();
      el.querySelector("#nbm-stake").value = String(FLAT_STAKE);
      renderCbbNovigBulkModal();
      el.style.display = "flex";
    }

    function getCbbUnconfirmedKalshiSingles(recData = null) {
      const data = recData || getRecommendedRows();
      const unconfAll = [...(data.spreads || []), ...(data.totals || [])].filter(
        r => !r.isConfirmed && !r.isBuyout && !r.isStarted && r.game && !isCbbGameStarted(r.game)
      );
      const matched = [];
      const unmatched = [];
      for (const r of unconfAll) {
        const g = r.game;
        const ka = r.ka;
        const tk = ka ? String(ka.ticker || "").trim() : "";
        const side = ka && String(ka.contract_side || "").trim().toLowerCase() === "no" ? "no" : "yes";
        const item = {
          uid: r.betId,
          scope: r.market === "TOTAL" ? "TOTAL" : "SPREAD",
          catTag: r.market === "TOTAL" ? "O/U" : "SPREAD",
          label: r.label,
          matchup: g.matchup,
          timeLabel: g.status_detail || g.game_date || "",
          evPct: ka && ka.net_ev_pct != null ? Number(ka.net_ev_pct) : Number(r.evPct || 0),
          askCents: ka && ka.entry_price != null ? Math.round(Number(ka.entry_price) * 100) : null,
          odds: ka && ka.american_equiv != null ? Number(ka.american_equiv) : Number(r.odds || -110),
          stakeMult: r.stakeDollars > FLAT_STAKE ? Number((r.stakeDollars / FLAT_STAKE).toFixed(2)) : 1.0,
          ticker: tk,
          side,
          url: buildCbbKalshiUrl(ka),
          rowRef: r,
        };
        if (tk && tk.includes("-")) matched.push(item);
        else unmatched.push(item);
      }
      return { all: unconfAll, matched, unmatched };
    }

    async function confirmBulkCbbBets(selectedItems, _btnEl, orderResByUid) {
      const items = (selectedItems || []).filter(x => x && x.rowRef && x.rowRef.game);
      if (!items.length) return;
      const nowIso = new Date().toISOString();
      let added = 0;
      for (const it of items) {
        const r = it.rowRef;
        const g = r.game;
        if (getTrackedBet(r.betId)) continue;
        const ord = orderResByUid && typeof orderResByUid.get === "function" ? orderResByUid.get(String(it.uid)) : null;
        TRACKER_STATE.deleted_ids = (TRACKER_STATE.deleted_ids || []).filter(id => id !== r.betId);
        TRACKER_STATE.tracked_bets.unshift({
          bet_id: r.betId,
          game_id: g.game_id,
          game_date: g.game_date,
          matchup: g.matchup,
          market: r.market,
          side: r.side,
          label: r.label,
          entry_line: !isNaN(r.line) ? r.line : r.rec.line,
          entry_odds: ord && ord.ok && ord.american_odds != null ? Number(ord.american_odds) : r.odds,
          venue: "Kalshi",
          stake_dollars: ord && ord.ok && ord.stake_dollars != null ? Number(ord.stake_dollars) : (it.customStake != null ? Number(it.customStake) : r.stakeDollars),
          model_prob: r.activeQuote ? r.activeQuote.modelProb : r.rec.model_prob,
          ev_pct: r.evPct,
          kelly_pct: r.rec.kelly_pct,
          confirmed_at: nowIso,
          result: "PENDING",
        });
        added++;
      }
      if (added > 0) {
        await saveTrackerState();
        showToast(`Confirmed & locked in ${added} CBB Kalshi ${added === 1 ? "bet" : "bets"}.`, "ok");
        renderAll();
      }
    }

    function openKalshiBulkSlip() {
      if (!window.KalshiBulkSlip) {
        showToast("Kalshi Bulk Slip is still loading — try again in a second.", "");
        return;
      }
      const { matched, unmatched } = getCbbUnconfirmedKalshiSingles();
      window.KalshiBulkSlip.open({
        league: "CBB",
        items: matched,
        unmatched,
        defaultStake: FLAT_STAKE,
        browseUrl: CBB_KALSHI_BROWSE_URL,
        scopes: [
          { key: "ALL", label: "All" },
          { key: "SPREAD", label: "Spreads" },
          { key: "TOTAL", label: "O/U" },
        ],
        onToast: showToast,
        onConfirmAll: confirmBulkCbbBets,
      });
    }

    function summarizeBets(bets) {
      let wins = 0, losses = 0, pushes = 0, pending = 0, staked = 0, net = 0;
      for (const b of bets) {
        const res = String(b.result || "PENDING").toUpperCase();
        const st = Number(b.stake_dollars || (b.market === "TEASER" ? TEASER_STAKE : FLAT_STAKE));
        if (res === "WIN") { wins++; staked += st; net += calcBetPnl(b); }
        else if (res === "LOSS") { losses++; staked += st; net += calcBetPnl(b); }
        else if (res === "PUSH") { pushes++; }
        else { pending++; }
      }
      return { wins, losses, pushes, pending, staked, net };
    }

    function fmtRec(s) {
      return `${s.wins}-${s.losses}${s.pushes ? "-" + s.pushes : ""}`;
    }

    function renderHeaderAndSummaries(recData) {
      const bets = TRACKER_STATE.tracked_bets || [];
      const spBets = bets.filter(b => b.market === "SPREAD");
      const totBets = bets.filter(b => b.market === "TOTAL");
      const tsBets = bets.filter(b => b.market === "TEASER");
      const allS = summarizeBets(bets);
      const spS = summarizeBets(spBets);
      const totS = summarizeBets(totBets);
      const buyOuts = bets.filter(isBetBuyoutAlert);

      // Header Tracker pill
      const fwdPill = document.getElementById("hdr-fwd-pill");
      if (fwdPill) {
        fwdPill.textContent = `Tracker: ${fmtRec(allS)} (${allS.pending} pend) \u00b7 ${fmtDollars(allS.net, true)}`;
        fwdPill.className = "badge badge-clickable " + (allS.net > 0 ? "badge-emerald" : allS.net < 0 ? "badge-rose" : "badge-sky");
      }

      // Header Buy Out pill
      const boPill = document.getElementById("hdr-buyout-pill");
      if (boPill) {
        if (buyOuts.length > 0) {
          boPill.textContent = `\u26a0 ${buyOuts.length} Buy Out`;
          boPill.classList.remove("hidden");
        } else {
          boPill.classList.add("hidden");
        }
      }

      // Header updated meta
      const upd = document.getElementById("hdr-updated-meta");
      if (upd) {
        const dtStr = SLATE.generated_at ? new Date(SLATE.generated_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "";
        upd.textContent = `${dtStr ? "Updated " + dtStr + " \u00b7 " : ""}${SLATE.n_games || 0} D1 Games \u00b7 BPI ${SLATE.n_bpi_matched || 0} \u00b7 Novig ${SLATE.n_novig_matched || 0} \u00b7 Kalshi ${SLATE.n_kalshi_matched || 0}`;
      }

      // Tab badges
      const totalRecs = recData.spreads.length + recData.totals.length;
      document.getElementById("badge-games-cnt").textContent = String(totalRecs);
      document.getElementById("badge-tracker-cnt").textContent = String(bets.length);

      // Novig bulk button
      const nvBulk = getCbbUnconfirmedNovigSingles(recData);
      const unconfAll = nvBulk.all;
      const bulkBtn = document.getElementById("btn-novig-bulk-slip");
      if (bulkBtn) {
        if (totalRecs > 0 && unconfAll.length === 0) {
          bulkBtn.innerHTML = `All Bets Confirmed &#10003;`;
          bulkBtn.style.background = "rgba(16,185,129,0.16)";
          bulkBtn.style.color = "#a7f3d0";
          bulkBtn.style.borderColor = "rgba(16,185,129,0.45)";
        } else {
          bulkBtn.innerHTML = `Bet All on Novig (<span id="novig-bulk-cnt" class="num">${nvBulk.matched.length}</span>) &#8599;`;
          bulkBtn.style.background = "rgba(168,85,247,0.22)";
          bulkBtn.style.color = "#e9d5ff";
          bulkBtn.style.borderColor = "rgba(168,85,247,0.55)";
        }
      }

      // Kalshi bulk button
      const kBulk = getCbbUnconfirmedKalshiSingles(recData);
      const kBulkBtn = document.getElementById("btn-kalshi-bulk-slip");
      if (kBulkBtn) {
        if (totalRecs > 0 && unconfAll.length === 0) {
          kBulkBtn.innerHTML = `All Bets Confirmed &#10003;`;
          kBulkBtn.style.background = "rgba(16,185,129,0.16)";
          kBulkBtn.style.color = "#a7f3d0";
          kBulkBtn.style.borderColor = "rgba(16,185,129,0.45)";
        } else {
          kBulkBtn.innerHTML = `Bet All on Kalshi (<span id="kalshi-bulk-cnt" class="num">${kBulk.matched.length}</span>) &#8599;`;
          kBulkBtn.style.background = "rgba(16,185,129,0.22)";
          kBulkBtn.style.color = "#a7f3d0";
          kBulkBtn.style.borderColor = "rgba(16,185,129,0.55)";
        }
      }

      // Tab 1 Summary Strip (5 tiles — exact NBA & NFL visual layout)
      const bpiStrongCnt = recData.spreads.filter(r => r.isBpiStrong && !r.isBuyout).length;
      const activeRisk = [...recData.spreads, ...recData.totals]
        .filter(r => !r.isBuyout)
        .reduce((acc, r) => acc + r.stakeDollars, 0);
      const gRoi = allS.staked > 0 ? `${allS.net >= 0 ? "+" : ""}${((allS.net / allS.staked) * 100).toFixed(1)}%` : "\u2014";
      const gCls = allS.net > 0 ? "text-emerald" : allS.net < 0 ? "text-rose" : "text-muted";
      const gamesSum = document.getElementById("tab-games-summary");
      if (gamesSum) {
        gamesSum.innerHTML = `
          <div class="tab-summary-tile">
            <div class="tab-summary-kicker text-sky">Spreads Record</div>
            <div class="tab-summary-val ${spS.net > 0 ? "text-sky" : spS.net < 0 ? "text-rose" : ""}">${fmtRec(spS)}</div>
            <div class="tab-summary-sub">${fmtUnitsVal(spS.net)}${spS.pending ? ` \u00b7 ${spS.pending} pend` : ""} \u00b7 ${recData.spreads.length} plays today</div>
          </div>
          <div class="tab-summary-tile">
            <div class="tab-summary-kicker text-amber">Over / Unders Record</div>
            <div class="tab-summary-val ${totS.net > 0 ? "text-amber" : totS.net < 0 ? "text-rose" : ""}">${fmtRec(totS)}</div>
            <div class="tab-summary-sub">${fmtUnitsVal(totS.net)}${totS.pending ? ` \u00b7 ${totS.pending} pend` : ""} \u00b7 ${recData.totals.length} plays today</div>
          </div>
          <div class="tab-summary-tile">
            <div class="tab-summary-kicker text-emerald">BPI Strong Gate</div>
            <div class="tab-summary-val text-emerald">${bpiStrongCnt} Strong</div>
            <div class="tab-summary-sub">56.1% 4-yr ATS &middot; BPI Traps filtered</div>
          </div>
          <div class="tab-summary-tile">
            <div class="tab-summary-kicker">Units ($${FLAT_STAKE}/u)</div>
            <div class="tab-summary-val ${gCls}">${fmtUnitsVal(allS.net)}</div>
            <div class="tab-summary-sub">${fmtDollars(allS.net, true)} net &middot; ROI ${gRoi}</div>
          </div>
          <div class="tab-summary-tile">
            <div class="tab-summary-kicker">Pending / Card Risk</div>
            <div class="tab-summary-val text-amber">${allS.pending}</div>
            <div class="tab-summary-sub">$${fmtStake(activeRisk)} slate card (+$${TEASER_STAKE} teaser)</div>
          </div>`;
      }

      // Section record badges
      const setRecBadge = (elId, s) => {
        const el = document.getElementById(elId);
        if (!el) return;
        el.textContent = `W-L: ${fmtRec(s)}${s.pending ? ` (${s.pending}p)` : ""}`;
        el.className = "badge num " + (s.net > 0 ? "badge-emerald" : s.net < 0 ? "badge-rose" : "badge-muted");
      };
      setRecBadge("hc-spreads-rec-badge", spS);
      setRecBadge("hc-totals-rec-badge", totS);
    }

    function renderRecommendedTables(recData) {
      const venue = getVenue();
      const renderRows = (list, emptyMsg) => {
        if (!list.length) {
          return `<tr><td colspan="8" class="text-center text-muted" style="padding: 18px;">${emptyMsg}</td></tr>`;
        }
        return list.map(r => {
          const g = r.game;
          const mktTag = r.market === "TOTAL" ? "OVER/UNDER" : "SPREAD";
          const bpiHtml = r.market === "SPREAD" ? bpiBadgeHtml(r.rec) : "";
          const steamHtml = steamBadgeHtml(r.rec);
          const lockedLiveBadge = r.isStarted
            ? `<span class="badge badge-sky" title="Game started — pre-tipoff line locked &amp; Buy Out disabled">&#128274; ${g.state === "post" ? "FINAL" : "LIVE &middot; LOCKED"}</span>`
            : "";
          const buyoutBtn = (!r.isStarted && r.isBuyout)
            ? `<button type="button" class="badge-buyout btn-buyout-action" title="${esc(r.buyoutMsg)} — click to buy out &amp; remove" onclick="event.stopPropagation(); buyOutBet('${esc(r.betId)}')">&#9888; BUY OUT</button>`
            : "";
          const highConfBadge = (!r.isBuyout && r.isHighConf)
            ? `<span class="badge badge-emerald" style="font-weight:800;">STRONG</span>`
            : "";
          const rowStyle = (!r.isStarted && r.isBuyout)
            ? ""
            : (r.isHighConf ? ` style="border-left: 3px solid #10b981; background: rgba(16, 185, 129, 0.055);"` : "");
          const evHtml = (!r.isStarted && r.isBuyout)
            ? `<span class="text-rose fw-bold">EXIT</span><div class="fs-11 text-rose fw-bold">${esc(r.buyoutMsg)}</div>`
            : `${fmtSign(r.evPct, 1)}%<div class="fs-11 text-muted">${r.isStarted ? "Line locked" : `${fmtSign(r.edgePts, 1)}-pt edge`}</div>`;
          const venueCellHtml = r.isStarted
            ? `<span class="badge badge-muted" title="Tipoff passed — pre-game line locked">&#128274; Locked</span>`
            : venueCellBtnHtml(venue, r.nv, r.ka, g.matchup);
          const liveScoreSub = (r.isStarted && g.away_score != null && g.home_score != null)
            ? `${g.away_abbr} ${g.away_score}\u2013${g.home_score} ${g.home_abbr} \u00b7 ${g.status_detail || "Live"}`
            : `${g.status_detail || g.game_date} \u00b7 ${g.conf_tier_label || "D1"}`;
          const confirmBtn = (!r.isStarted && r.isBuyout)
            ? `<button type="button" class="btn btn-xs btn-danger" onclick="event.stopPropagation(); buyOutBet('${esc(r.betId)}')">Buy Out</button>`
            : (r.isStarted && r.isConfirmed
              ? `<span class="badge badge-emerald" title="Game started — bet locked in">&#128274; Locked In</span>`
              : (r.isConfirmed
                ? `<button type="button" class="btn btn-xs btn-locked" title="Click to remove confirmed bet" onclick="event.stopPropagation(); confirmMarketBet(${g.game_id}, '${r.market}')">&#10003; Confirmed</button>`
                : `<button type="button" class="btn btn-xs btn-confirm" onclick="event.stopPropagation(); confirmMarketBet(${g.game_id}, '${r.market}')">Confirm Bet</button>`));
          return `
            <tr class="clickable-row${(!r.isStarted && r.isBuyout) ? " row-buyout" : ""}" onclick="jumpToGameCard(${g.game_id})"${rowStyle}>
              <td>
                <div class="fw-bold">${esc(r.label)} ${lockedLiveBadge} ${highConfBadge} ${bpiHtml} ${steamHtml} ${buyoutBtn}</div>
                <div class="why-subline">${esc(mktTag)} &middot; ${esc(r.rec.tier_reason || "")}</div>
              </td>
              <td class="fs-12 text-muted">
                <div class="fw-bold" style="color:var(--fg);">${esc(g.away_short || g.away_abbr)} @ ${esc(g.home_short || g.home_abbr)}</div>
                <div class="fs-11 text-muted">${esc(liveScoreSub)}</div>
              </td>
              <td class="num fw-bold">${fmtOdds(r.odds)}</td>
              <td class="num fs-12 text-sky fw-bold">
                <div>${esc(r.fairLineStr)}</div>
                <div class="fs-11 text-muted">${esc(r.fairSubStr)}</div>
              </td>
              <td class="num fw-extra ${(!r.isStarted && r.isBuyout) ? "text-rose" : (r.evPct >= 0 ? "text-emerald" : "text-amber")}">${evHtml}</td>
              <td>${venueCellHtml}</td>
              <td class="text-right num fw-bold">$${fmtStake(r.stakeDollars)}</td>
              <td class="text-right">${confirmBtn}</td>
            </tr>`;
        }).join("");
      };

      const spBpiCnt = recData.spreads.filter(r => r.isBpiStrong && !r.isBuyout).length;
      document.getElementById("hc-spreads-badge").textContent =
        `${recData.spreads.length} ${recData.spreads.length === 1 ? "PICK" : "PICKS"}${spBpiCnt ? ` \u00b7 ${spBpiCnt} BPI STRONG` : ""}`;
      document.getElementById("hc-totals-badge").textContent =
        `${recData.totals.length} ${recData.totals.length === 1 ? "PICK" : "PICKS"}`;

      document.getElementById("highConfSpreadsBody").innerHTML = renderRows(
        recData.spreads,
        "No qualifying CBB spreads right now (BPI Traps &amp; steamed lines filtered out). Check Today's Games below."
      );
      document.getElementById("highConfTotalsBody").innerHTML = renderRows(
        recData.totals,
        "No qualifying CBB over/unders right now. Fresh early lines appear as books open."
      );

      // Watch strip (top 4 upcoming games quick-jump)
      const watchGames = (SLATE.games || []).filter(g => !isCbbGameStarted(g) && g.home_spread != null).slice(0, 4);
      const watchHtml = watchGames.map(g =>
        `<button type="button" class="link-btn" onclick="jumpToGameCard(${g.game_id})">${esc(g.matchup)} (${esc(g.home_abbr)} ${fmtSign(g.fair_home_spread, 1)} &middot; O/U ${Number(g.model_total).toFixed(1)})</button>`
      ).join(" &middot; ");
      document.getElementById("totalsWatchStrip").innerHTML = watchHtml
        ? `<strong class="text-amber">BPI Consensus Gate:</strong> ${watchHtml}`
        : `<span class="text-muted">BPI Strong Agree &ge; +1.5 pts: 56.1% ATS &middot; BPI Traps &le; -2.5 filtered</span>`;

      const spRisk = recData.spreads.filter(r => !r.isBuyout).reduce((a, r) => a + r.stakeDollars, 0);
      const totRisk = recData.totals.filter(r => !r.isBuyout).reduce((a, r) => a + r.stakeDollars, 0);
      document.getElementById("spreadsRiskSummary").textContent = `Spreads Risk: $${fmtStake(spRisk)} (+ $${TEASER_STAKE} opt. Teaser)`;
      document.getElementById("totalsRiskSummary").textContent = `Over/Unders Risk: $${fmtStake(totRisk)}`;
    }

    function renderDailyTeaser() {
      const listEl = document.getElementById("teaserLegsList");
      const confirmBtn = document.getElementById("btn-confirm-teaser");
      const teaser = computeDailyTeaser();
      CURRENT_TEASER = teaser;

      const tsBets = (TRACKER_STATE.tracked_bets || []).filter(b => b.market === "TEASER");
      const tsS = summarizeBets(tsBets);
      document.getElementById("teaserTrackStrip").textContent =
        `Teaser Record: ${fmtRec(tsS)}${tsS.pending ? ` (${tsS.pending} pend)` : ""} \u00b7 ${fmtDollars(tsS.net, true)}`;

      if (!teaser) {
        listEl.innerHTML = `<div class="fs-12 text-muted">Fewer than 3 upcoming pre-tipoff games with spreads available for today's 3-team 5-pt teaser.</div>`;
        document.getElementById("teaserEvBadge").textContent = "\u2014";
        document.getElementById("teaserLiveOdds").textContent = "\u2014";
        document.getElementById("teaserLivePct").textContent = "\u2014";
        document.getElementById("teaserModelPct").textContent = "\u2014";
        document.getElementById("teaserModelOdds").textContent = "\u2014";
        document.getElementById("teaserPayout").textContent = "\u2014";
        document.getElementById("teaserEvStat").textContent = "\u2014";
        if (confirmBtn) { confirmBtn.disabled = true; confirmBtn.className = "btn btn-xs btn-confirm"; confirmBtn.textContent = "Confirm Bet"; }
        return;
      }

      const evPct = teaser.ev * 100.0;
      const evBadge = document.getElementById("teaserEvBadge");
      evBadge.textContent = evPct >= 0 ? `3-LEG \u00b7 ${fmtSign(evPct, 1)}% EV` : `PASS \u00b7 ${fmtSign(evPct, 1)}% EV`;
      evBadge.className = "badge num " + (evPct >= 0 ? "badge-emerald" : "badge-amber");

      const isConf = Boolean(getTrackedBet(teaser.bet_id));
      if (confirmBtn) {
        confirmBtn.disabled = false;
        if (isConf) {
          confirmBtn.className = "btn btn-xs btn-locked";
          confirmBtn.innerHTML = "&#10003; Confirmed";
          confirmBtn.title = "Click to remove confirmed teaser";
        } else {
          confirmBtn.className = "btn btn-xs btn-confirm";
          confirmBtn.textContent = "Confirm Bet";
          confirmBtn.title = "Confirm you placed this 3-team 5-pt teaser";
        }
      }

      const venue = getVenue();
      const legsHtml = teaser.legs.map((leg, idx) => {
        const bpiTag = leg.bpi_edge >= 1.5
          ? `<span class="badge badge-emerald">BPI +${leg.bpi_edge.toFixed(1)}</span>`
          : (leg.steam_status === "FRESH LINE" ? `<span class="badge badge-sky">FRESH</span>` : `<span class="badge badge-muted">PRE-GAME</span>`);
        return `
          <div class="parlay-leg" onclick="jumpToGameCard(${leg.game_id})">
            <span class="parlay-leg-left">
              <span class="badge badge-muted num">#${idx + 1}</span>
              <span>
                <span class="fw-bold">${esc(leg.teased_label)}</span>
                <span class="text-emerald fw-bold num" style="margin-left: 4px;">${fmtPct(leg.teased_model_prob, 1)}</span>
                <div class="fs-11 text-muted">From ${esc(leg.orig_label)} &middot; ${esc(leg.game)} &middot; ${esc(leg.status)}</div>
              </span>
            </span>
            <span class="num fs-12 text-right" style="white-space: nowrap;">
              <div>${bpiTag}</div>
              <div class="fs-11 text-muted">+5.0 pts</div>
            </span>
          </div>`;
      }).join("");
      const evNoteHtml = evPct < 0
        ? `<div class="fs-11 text-amber" style="padding:4px 2px 0;">Standard +140 teaser requires &gt;74.7% per leg to break even &mdash; PASS unless boosted or priced better on exchange.</div>`
        : "";
      const targetAttr = IS_MOBILE_UA ? "" : ' target="_blank" rel="noopener noreferrer"';
      const slipHref = venue === "kalshi"
        ? CBB_KALSHI_BROWSE_URL
        : (teaser.legs.find(l => l.novig_url)?.novig_url || (IS_MOBILE_UA ? "novigapp://" : "https://novig.com"));
      const slipBtnHtml = venue === "kalshi"
        ? `<a href="${esc(slipHref)}"${targetAttr} class="btn btn-xs" style="width:100%;margin-top:6px;background:rgba(16,185,129,0.18);color:#a7f3d0;border:1px solid rgba(16,185,129,0.45);text-decoration:none;text-align:center;">Kalshi CBB Markets &#8599;</a>`
        : `<a href="${esc(slipHref)}"${targetAttr} class="btn btn-xs btn-sky" style="width:100%;margin-top:6px;text-decoration:none;text-align:center;">Novig Slip &#8599;</a>`;
      listEl.innerHTML = legsHtml + evNoteHtml + slipBtnHtml;

      document.getElementById("teaserLiveOdds").textContent = fmtOdds(teaser.teaser_odds);
      document.getElementById("teaserLivePct").textContent = `${TEASER_DEC.toFixed(2)}x`;
      document.getElementById("teaserModelPct").textContent = fmtPct(teaser.joint_prob, 1);
      document.getElementById("teaserModelOdds").textContent = `Fair ${fmtOdds(teaser.fair_odds)}`;
      document.getElementById("teaserPayout").textContent = fmtDollars(teaser.payout_10);
      const evStat = document.getElementById("teaserEvStat");
      evStat.textContent = `${fmtSign(evPct, 1)}% EV`;
      evStat.className = "fs-11 fw-bold num " + (evPct >= 0 ? "text-emerald" : "text-rose");
    }

    function filterGamesList() {
      const games = SLATE.games || [];
      const confVal = (document.getElementById("confFilter") || {}).value || "all";
      const q = ((document.getElementById("gameSearchInput") || {}).value || "").trim().toLowerCase();

      const filtered = games.filter(g => {
        const sp = g.spread_rec ? resolveMarketRow(g, "SPREAD") : null;
        const tot = g.total_rec ? resolveMarketRow(g, "TOTAL") : null;
        const hasAction = Boolean((sp && (sp.qualifies || sp.isConfirmed)) || (tot && (tot.qualifies || tot.isConfirmed)));
        if (GAME_FILTERS.tier === "actionable" && !hasAction) return false;
        if (GAME_FILTERS.bpi === "confirmed") {
          const ok = g.spread_rec && ["STRONG AGREE", "AGREES"].includes(g.spread_rec.bpi_status);
          if (!ok) return false;
        }
        if (GAME_FILTERS.steam === "fresh") {
          const ok = (g.spread_rec && g.spread_rec.steam_status === "FRESH LINE")
            || (g.total_rec && g.total_rec.steam_status === "FRESH LINE");
          if (!ok) return false;
        }
        if (confVal === "high" && g.conf_tier_label !== "High-Major") return false;
        if (confVal === "mid" && g.conf_tier_label !== "Mid/Low-Major") return false;
        if (q) {
          const hay = `${g.away_name || ""} ${g.home_name || ""} ${g.away_short || ""} ${g.home_short || ""} ${g.matchup || ""}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      // Sort: Buy Out / Confirmed -> Recommended -> BPI Strong -> Pre-game chronological -> Final
      filtered.sort((a, b) => {
        const score = (g) => {
          const sp = resolveMarketRow(g, "SPREAD");
          const tot = resolveMarketRow(g, "TOTAL");
          if ((sp && sp.isBuyout) || (tot && tot.isBuyout)) return 5;
          if ((sp && sp.isConfirmed) || (tot && tot.isConfirmed)) return 4;
          if ((sp && sp.isHighConf && sp.qualifies) || (tot && tot.isHighConf && tot.qualifies)) return 3;
          if ((sp && sp.qualifies) || (tot && tot.qualifies)) return 2;
          if (!isCbbGameStarted(g)) return 1;
          return 0;
        };
        const diff = score(b) - score(a);
        if (diff !== 0) return diff;
        const ta = a.start_time_utc ? Date.parse(a.start_time_utc) : 9e15;
        const tb = b.start_time_utc ? Date.parse(b.start_time_utc) : 9e15;
        return ta - tb;
      });
      return filtered;
    }

    function renderGamesSection() {
      const venue = getVenue();
      const filtered = filterGamesList();
      const totalN = (SLATE.games || []).length;
      document.getElementById("games-section-title").textContent =
        `Today's Games (${filtered.length}${filtered.length !== totalN ? " of " + totalN : ""})`;

      if (GAMES_VIEW === "table") {
        renderSlateTable(filtered, venue);
        return;
      }

      const grid = document.getElementById("gamesGrid");
      if (!filtered.length) {
        grid.innerHTML = `<div class="panel text-muted fs-12" style="grid-column: 1 / -1; text-align: center; padding: 24px;">No CBB games match your current filters.</div>`;
        return;
      }

      grid.innerHTML = filtered.map(g => {
        const isPre = !isCbbGameStarted(g);
        const sp = resolveMarketRow(g, "SPREAD");
        const tot = resolveMarketRow(g, "TOTAL");
        const activeRows = [sp, tot].filter(x => x && (x.qualifies || x.isConfirmed));
        const buyouts = isPre ? [sp, tot].filter(x => x && x.isBuyout) : [];
        const hasConfirmed = [sp, tot].some(x => x && x.isConfirmed);
        const hasQual = [sp, tot].some(x => x && x.qualifies);
        const hasLean = [sp, tot].some(x => x && x.rec && x.rec.tier === "LEAN");

        const recCls = !isPre ? "rec-pass" : (hasQual || hasConfirmed ? "rec-high" : (hasLean ? "rec-med" : "rec-pass"));
        const badgeCls = !isPre ? "badge-sky" : (hasQual || hasConfirmed ? "badge-emerald" : (hasLean ? "badge-sky" : "badge-amber"));
        const tierLbl = !isPre
          ? (g.state === "post" ? "FINAL \u00b7 LOCKED" : "LIVE \u00b7 LINE LOCKED")
          : (hasConfirmed ? "CONFIRMED" : (hasQual ? "RECOMMENDED" : (hasLean ? "LEAN" : "PASS")));

        // Projected or Final Score
        const projAway = (Number(g.model_total || 145) - Number(g.model_margin || 0)) / 2.0;
        const projHome = (Number(g.model_total || 145) + Number(g.model_margin || 0)) / 2.0;
        const scoreKicker = g.state === "post" ? "Final Score" : (!isPre ? "Live Score" : "Projected Score");
        const scoreDisplay = (!isPre && g.away_score != null && g.home_score != null)
          ? `${g.away_abbr} ${g.away_score} \u2013 ${g.home_abbr} ${g.home_score}`
          : `${g.away_abbr} ${projAway.toFixed(1)} \u2013 ${g.home_abbr} ${projHome.toFixed(1)}`;

        // 4-Box Hero Grid values
        const mktSpVal = g.home_spread != null ? `${g.home_abbr} ${fmtSign(g.home_spread, 1)}` : "\u2014";
        const mktSpSub = !isPre
          ? "\ud83d\udd12 Locked pre-tipoff"
          : (g.open_home_spread != null ? `Open ${fmtSign(g.open_home_spread, 1)}` : (g.odds_provider || "No line"));
        const fairSpVal = g.fair_home_spread != null ? `${g.home_abbr} ${fmtSign(g.fair_home_spread, 1)}` : "\u2014";
        const fairSpSub = g.bpi_fair_home_spread != null
          ? `BPI Fair ${g.home_abbr} ${fmtSign(g.bpi_fair_home_spread, 1)}`
          : (sp ? `${fmtSign(sp.edgePts, 1)}-pt edge` : "Model fair line");

        const mktTotVal = g.total != null ? Number(g.total).toFixed(1) : "\u2014";
        const mktTotSub = !isPre
          ? "\ud83d\udd12 Locked pre-tipoff"
          : (g.open_total != null ? `Open ${Number(g.open_total).toFixed(1)}` : "No line");
        const fairTotVal = g.model_total != null ? Number(g.model_total).toFixed(1) : "\u2014";
        const totDiff = (g.model_total != null && g.total != null) ? (Number(g.model_total) - Number(g.total)) : null;
        const totSub = totDiff == null
          ? "Model fair total"
          : (totDiff >= 1.0
              ? `<span class="text-emerald fw-bold">+${totDiff.toFixed(1)} Over lean</span>`
              : (totDiff <= -1.0
                  ? `<span class="text-sky fw-bold">${totDiff.toFixed(1)} Under lean</span>`
                  : `<span class="text-muted">In line with market</span>`));

        // Buyout banner
        const buyoutBannerHtml = buyouts.length
          ? `<div class="buyout-banner">
              <div><strong>Confirmed Position Exit:</strong> ${buyouts.map(b => `${esc(b.label)} &mdash; ${esc(b.buyoutMsg)}`).join(" &middot; ")}</div>
              <div class="badge-row" style="gap:6px;">
                ${buyouts.map(b => `<button type="button" class="badge-buyout btn-buyout-action" onclick="buyOutBet('${esc(b.betId)}')">&#9888; Buy Out ${esc(b.label)}</button>`).join("")}
              </div>
            </div>`
          : "";

        // Recommendation Banner
        const recHeadline = !isPre
          ? (g.state === "post" ? "Game final \u2014 pre-tipoff line locked" : "Game live \u2014 pre-tipoff line locked (no Buy Out)")
          : (activeRows.length
              ? activeRows.map(r => `${r.label} (${fmtSign(r.evPct, 1)}% EV)`).join(" \u00b7 ")
              : (hasLean
                  ? [sp, tot].filter(x => x && x.rec.tier === "LEAN").map(r => `Lean: ${r.label} (${fmtSign(r.evPct, 1)}%)`).join(" \u00b7 ")
                  : "PASS \u2014 No qualifying pre-game edge"));
        const recSub = !isPre
          ? (hasConfirmed ? `Confirmed position locked in (${activeRows.map(r => r.label).join(" \u00b7 ")}) \u2014 auto-grading from ESPN scoreboard.` : "Auto-grading confirmed positions from ESPN scoreboard.")
          : (activeRows.length
              ? activeRows.map(r => r.rec.tier_reason).filter(Boolean).join(" \u00b7 ")
              : ([sp?.rec?.tier_reason, tot?.rec?.tier_reason].filter(Boolean)[0] || "Market line aligned with Ridge efficiency + BPI."));

        const primaryNv = (sp && sp.qualifies && sp.nv) || (tot && tot.qualifies && tot.nv) || g.novig_spread || g.novig_total;
        const primaryKa = (sp && sp.qualifies && sp.ka) || (tot && tot.qualifies && tot.ka) || g.kalshi_spread || g.kalshi_total;
        const venueBtn = isPre ? venueCellBtnHtml(venue, primaryNv, primaryKa, g.matchup) : `<span class="badge badge-muted">&#128274; Locked</span>`;

        const confirmBtns = isPre
          ? [
              sp ? `<button type="button" class="btn btn-xs ${sp.isConfirmed ? "btn-locked" : "btn-confirm"}" onclick="confirmMarketBet(${g.game_id}, 'SPREAD')">${sp.isConfirmed ? "&#10003; Spread" : "Confirm Spread"}</button>` : "",
              tot ? `<button type="button" class="btn btn-xs ${tot.isConfirmed ? "btn-locked" : "btn-confirm"}" onclick="confirmMarketBet(${g.game_id}, 'TOTAL')">${tot.isConfirmed ? "&#10003; O/U" : "Confirm O/U"}</button>` : "",
            ].filter(Boolean).join("")
          : "";

        // Exchange & BPI bottom subpanel lines
        const nvLine = [
          g.novig_spread ? `${g.novig_spread.label} (${fmtOdds(g.novig_spread.american_odds)}, ${fmtSign(g.novig_spread.net_ev_pct, 1)}%)` : null,
          g.novig_total ? `${g.novig_total.label} (${fmtOdds(g.novig_total.american_odds)}, ${fmtSign(g.novig_total.net_ev_pct, 1)}%)` : null,
        ].filter(Boolean).join(" \u00b7 ") || "No Novig book matched";
        const kaLine = [
          g.kalshi_spread ? `${g.kalshi_spread.label} @ ${Math.round(g.kalshi_spread.entry_price * 100)}\u00a2 (${fmtSign(g.kalshi_spread.net_ev_pct, 1)}%)` : null,
          g.kalshi_total ? `${g.kalshi_total.label} @ ${Math.round(g.kalshi_total.entry_price * 100)}\u00a2 (${fmtSign(g.kalshi_total.net_ev_pct, 1)}%)` : null,
        ].filter(Boolean).join(" \u00b7 ") || "No Kalshi book matched";

        return `
          <article id="game-${g.game_id}" class="panel stack-md">
            <div class="sec-head">
              <div>
                <div class="badge-row" style="margin-bottom: 4px;">
                  <span class="badge ${badgeCls}">${tierLbl}</span>
                  ${buyouts.map(b => `<button type="button" class="badge-buyout btn-buyout-action" onclick="buyOutBet('${esc(b.betId)}')">&#9888; BUY OUT</button>`).join("")}
                  <span class="badge badge-muted">${esc(g.status_detail || g.game_date)}</span>
                  ${g.spread_rec ? bpiBadgeHtml(g.spread_rec) : ""}
                  ${g.spread_rec ? steamBadgeHtml(g.spread_rec) : ""}
                  ${g.neutral_site ? '<span class="badge badge-amber">NEUTRAL</span>' : ""}
                  ${g.venue_altitude_ft >= 4000 ? `<span class="badge badge-amber">ALT ${Math.round(g.venue_altitude_ft)}ft</span>` : ""}
                </div>
                <h3 class="sec-title" style="font-size: 19px;">${esc(g.away_short || g.away_abbr)} @ ${esc(g.home_short || g.home_abbr)}</h3>
                <div class="fs-11 text-muted">${esc(g.conf_tier_label || "D1")} &middot; Pace ${esc(g.proj_pace)} &middot; Rest ${g.a_rest_days}d vs ${g.h_rest_days}d${g.bpi_matchup_quality != null ? ` &middot; BPI MQ ${g.bpi_matchup_quality}` : ""}</div>
              </div>
              <div class="text-right">
                <div class="fs-11 text-muted">${scoreKicker}</div>
                <div class="fw-extra text-sky num" style="font-size: 15px;">${esc(scoreDisplay)}</div>
              </div>
            </div>

            <!-- 4-BOX HERO GRID (IDENTICAL TO NBA & NFL) -->
            <div class="hero-grid-4">
              <div class="hero-box">
                <div class="hero-kicker">Market Spread</div>
                <div class="hero-val num">${esc(mktSpVal)}</div>
                <div class="hero-sub">${esc(mktSpSub)}</div>
              </div>
              <div class="hero-box hero-box-emerald">
                <div class="hero-kicker text-emerald">Fair Spread</div>
                <div class="hero-val text-emerald num">${esc(fairSpVal)}</div>
                <div class="hero-sub">${esc(fairSpSub)}</div>
              </div>
              <div class="hero-box">
                <div class="hero-kicker">Market Total</div>
                <div class="hero-val num">${esc(mktTotVal)}</div>
                <div class="hero-sub">${esc(mktTotSub)}</div>
              </div>
              <div class="hero-box hero-box-highlight">
                <div class="hero-kicker text-sky">Fair Total</div>
                <div class="hero-val text-sky num">${esc(fairTotVal)}</div>
                <div class="hero-sub">${totSub}</div>
              </div>
            </div>

            ${buyoutBannerHtml}

            <!-- Recommendation Banner -->
            <div class="rec-banner ${recCls}">
              <div>
                <div class="fw-extra" style="font-size: 13.5px;">${esc(recHeadline)}</div>
                <div class="fs-11 text-muted">${esc(recSub)}</div>
              </div>
              <div class="badge-row" style="gap: 6px;">${venueBtn}${confirmBtns}</div>
            </div>

            <!-- Efficiency & Exchange Breakdown (2-col subpanel matching NBA/NFL) -->
            <div class="meta-grid-2">
              <div class="subpanel">
                <div class="fs-11 fw-bold text-muted" style="text-transform: uppercase; margin-bottom: 4px;">Efficiency Ratings (Ridge AdjEM)</div>
                <div class="fs-12 num"><strong>${esc(g.away_abbr)}:</strong> ${fmtSign(g.away_adj_em, 1)} <span class="text-muted">(O: ${g.away_adj_o} / D: ${g.away_adj_d} / T: ${g.away_adj_t})</span></div>
                <div class="fs-12 num" style="margin-top: 3px;"><strong>${esc(g.home_abbr)}:</strong> ${fmtSign(g.home_adj_em, 1)} <span class="text-muted">(O: ${g.home_adj_o} / D: ${g.home_adj_d} / T: ${g.home_adj_t})</span></div>
              </div>
              <div class="subpanel">
                <div class="fs-11 fw-bold text-muted" style="text-transform: uppercase; margin-bottom: 4px;">${!isPre ? "Locked Pre-Tipoff Exchange Books" : "Live Exchange Books"}</div>
                <div class="fs-12 num"><strong>Novig:</strong> <span class="text-muted">${esc(nvLine)}</span></div>
                <div class="fs-12 num" style="margin-top: 3px;"><strong>Kalshi:</strong> <span class="text-muted">${esc(kaLine)}</span></div>
              </div>
            </div>
          </article>`;
      }).join("");
    }

    function renderSlateTable(rows, venue) {
      const tb = document.getElementById("slate-tbody");
      if (!tb) return;
      tb.innerHTML = rows.map(g => {
        const isStarted = isCbbGameStarted(g);
        const sp = g.spread_rec;
        const tot = g.total_rec;
        const scoreTxt = (g.away_score != null && g.home_score != null && isStarted) ? `${g.away_score}-${g.home_score} ` : "";
        return `<tr class="clickable-row" onclick="setGamesView('cards'); jumpToGameCard(${g.game_id})">
          <td class="num fs-12">${esc(g.game_date)} <span class="text-muted">${esc(scoreTxt + (g.status_detail || g.state))}</span>${isStarted ? ' <span class="badge badge-muted">&#128274;</span>' : ""}</td>
          <td><strong>${esc(g.away_short || g.away_abbr)} @ ${esc(g.home_short || g.home_abbr)}</strong>${g.neutral_site ? ' <span class="badge badge-amber">N</span>' : ""}</td>
          <td class="fs-12 text-muted">${esc(g.conf_tier_label)}</td>
          <td class="num fs-12">${fmtSign(g.away_adj_em, 1)} / ${fmtSign(g.home_adj_em, 1)}</td>
          <td class="num fs-12">${g.proj_pace}</td>
          <td class="num fs-12">${g.home_spread != null ? esc(g.home_abbr) + " " + fmtSign(g.home_spread, 1) : "\u2014"}${g.open_home_spread != null ? ` <span class="text-muted">(${fmtSign(g.open_home_spread, 1)})</span>` : ""}</td>
          <td class="num fs-12 text-emerald fw-bold">${esc(g.home_abbr)} ${fmtSign(g.fair_home_spread, 1)}${g.bpi_fair_home_spread != null ? ` <span class="text-muted">(BPI ${fmtSign(g.bpi_fair_home_spread, 1)})</span>` : ""}</td>
          <td class="num fs-12 ${sp && sp.ev_110_pct >= 2.5 ? "text-emerald fw-bold" : "text-muted"}">${sp ? esc(sp.label) + " (" + fmtSign(sp.ev_110_pct, 1) + "%) " + bpiBadgeHtml(sp) : "\u2014"}</td>
          <td class="num fs-12">${g.total != null ? Number(g.total).toFixed(1) : "\u2014"}${g.open_total != null ? ` <span class="text-muted">(${Number(g.open_total).toFixed(1)})</span>` : ""}</td>
          <td class="num fs-12 text-sky fw-bold">${Number(g.model_total).toFixed(1)}</td>
          <td class="num fs-12 ${tot && tot.ev_110_pct >= 2.5 ? "text-emerald fw-bold" : "text-muted"}">${tot ? esc(tot.label) + " (" + fmtSign(tot.ev_110_pct, 1) + "%)" : "\u2014"}</td>
          <td>${isStarted ? '<span class="badge badge-muted">&#128274; Locked</span>' : venueCellBtnHtml(venue, g.novig_spread || g.novig_total, g.kalshi_spread || g.kalshi_total, g.matchup)}</td>
        </tr>`;
      }).join("");
    }

    function toggleManualForm() {
      const f = document.getElementById("manual-bet-form");
      if (!f) return;
      f.classList.toggle("hidden");
      const dt = document.getElementById("mb-date");
      if (dt && !dt.value) dt.value = SLATE.slate_date || new Date().toISOString().slice(0, 10);
    }

    async function submitManualBet(ev) {
      ev.preventDefault();
      const dateVal = document.getElementById("mb-date").value.trim();
      const matchup = document.getElementById("mb-matchup").value.trim().toUpperCase();
      const market = document.getElementById("mb-market").value;
      const side = document.getElementById("mb-side").value;
      const label = document.getElementById("mb-label").value.trim();
      const line = parseFloat(document.getElementById("mb-line").value);
      const odds = parseInt(document.getElementById("mb-odds").value, 10) || -110;
      const stake = parseFloat(document.getElementById("mb-stake").value) || FLAT_STAKE;
      const betId = `cbb_manual_${Date.now()}`;
      TRACKER_STATE.tracked_bets.unshift({
        bet_id: betId,
        game_id: 0,
        game_date: dateVal,
        matchup,
        market,
        side,
        label,
        entry_line: isNaN(line) ? null : line,
        entry_odds: odds,
        venue: getVenue() === "kalshi" ? "Kalshi" : "Novig",
        stake_dollars: stake,
        confirmed_at: new Date().toISOString(),
        result: "PENDING",
      });
      await saveTrackerState();
      document.getElementById("manual-bet-form").reset();
      document.getElementById("manual-bet-form").classList.add("hidden");
      showToast("Saved manual CBB bet: " + label, "ok");
      renderAll();
    }

    function exportTrackerCsv() {
      const bets = TRACKER_STATE.tracked_bets || [];
      const hdr = ["bet_id", "game_date", "matchup", "market", "side", "label", "venue", "entry_line", "entry_odds", "stake_dollars", "result", "pnl"];
      const lines = [hdr.join(",")];
      for (const b of bets) {
        const vals = [
          b.bet_id, b.game_date, b.matchup, b.market, b.side, b.label, b.venue,
          b.entry_line ?? "", b.entry_odds ?? "", b.stake_dollars ?? FLAT_STAKE,
          b.result || "PENDING", calcBetPnl(b).toFixed(2),
        ].map(v => `"${String(v).replace(/"/g, '""')}"`);
        lines.push(vals.join(","));
      }
      const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `cbb_bet_ledger_${SLATE.slate_date || "export"}.csv`;
      a.click();
    }

    function renderTracker() {
      const allBets = TRACKER_STATE.tracked_bets || [];
      const spS = summarizeBets(allBets.filter(b => b.market === "SPREAD"));
      const totS = summarizeBets(allBets.filter(b => b.market === "TOTAL"));
      const tsS = summarizeBets(allBets.filter(b => b.market === "TEASER"));
      const ovS = summarizeBets(allBets);
      const buyOuts = allBets.filter(isBetBuyoutAlert);
      const roiPct = ovS.staked > 0 ? ((ovS.net / ovS.staked) * 100).toFixed(1) + "%" : "\u2014";
      const ovCls = ovS.net > 0 ? "text-emerald" : ovS.net < 0 ? "text-rose" : "text-muted";

      const sumStrip = document.getElementById("tab-results-summary");
      if (sumStrip) {
        sumStrip.innerHTML = `
          <div class="tab-summary-tile">
            <div class="tab-summary-kicker">Overall Record</div>
            <div class="tab-summary-val">${fmtRec(ovS)}</div>
            <div class="tab-summary-sub">${ovS.pending} pending</div>
          </div>
          <div class="tab-summary-tile">
            <div class="tab-summary-kicker">Net P&amp;L</div>
            <div class="tab-summary-val ${ovCls}">${fmtDollars(ovS.net, true)}</div>
            <div class="tab-summary-sub">${fmtUnitsVal(ovS.net)}</div>
          </div>
          <div class="tab-summary-tile">
            <div class="tab-summary-kicker">Overall ROI</div>
            <div class="tab-summary-val ${ovCls}">${roiPct}</div>
            <div class="tab-summary-sub">${fmtDollars(ovS.staked)} settled risk</div>
          </div>
          <div class="tab-summary-tile">
            <div class="tab-summary-kicker text-rose">Buy Out Alerts</div>
            <div class="tab-summary-val ${buyOuts.length ? "text-rose" : "text-emerald"}">${buyOuts.length}</div>
            <div class="tab-summary-sub">Active bets where edge flipped</div>
          </div>
          <div class="tab-summary-tile">
            <div class="tab-summary-kicker text-sky">Cloud Persistence</div>
            <div class="tab-summary-val text-sky">Railway Sync</div>
            <div class="tab-summary-sub">Auto-graded via ESPN scores</div>
          </div>`;
      }

      const kpiEl = document.getElementById("tracker-kpis");
      if (kpiEl) {
        kpiEl.innerHTML = `
          <div class="kpi-box" style="border-color: rgba(56, 189, 248, 0.35);">
            <div class="kpi-label text-sky">Spreads</div>
            <div class="kpi-val num">${fmtRec(spS)}</div>
            <div class="kpi-sub">${fmtDollars(spS.net, true)} &middot; ${spS.pending} pend</div>
          </div>
          <div class="kpi-box" style="border-color: rgba(245, 158, 11, 0.35);">
            <div class="kpi-label text-amber">Over / Unders</div>
            <div class="kpi-val num">${fmtRec(totS)}</div>
            <div class="kpi-sub">${fmtDollars(totS.net, true)} &middot; ${totS.pending} pend</div>
          </div>
          <div class="kpi-box" style="border-color: rgba(168, 85, 247, 0.4);">
            <div class="kpi-label" style="color: #c084fc;">5-Pt Teasers</div>
            <div class="kpi-val num">${fmtRec(tsS)}</div>
            <div class="kpi-sub">${fmtDollars(tsS.net, true)} &middot; ${tsS.pending} pend</div>
          </div>
          <div class="kpi-box" style="border-color: rgba(244, 63, 94, 0.35);">
            <div class="kpi-label text-rose">Buy Out Alerts</div>
            <div class="kpi-val num ${buyOuts.length ? "text-rose" : "text-emerald"}">${buyOuts.length}</div>
            <div class="kpi-sub">Click Buy Out to remove</div>
          </div>
          <div class="kpi-box">
            <div class="kpi-label">Overall ROI</div>
            <div class="kpi-val num ${ovCls}">${roiPct}</div>
            <div class="kpi-sub">${fmtDollars(ovS.net, true)} on ${fmtDollars(ovS.staked)}</div>
          </div>`;
      }

      const filtered = allBets.filter(b => {
        if (TRACKER_FILTER === "all") return true;
        if (TRACKER_FILTER === "PENDING") return String(b.result || "PENDING").toUpperCase() === "PENDING";
        if (TRACKER_FILTER === "SETTLED") return String(b.result || "PENDING").toUpperCase() !== "PENDING";
        return b.market === TRACKER_FILTER;
      });

      const tb = document.getElementById("tracker-tbody");
      if (!filtered.length) {
        tb.innerHTML = `<tr><td colspan="9" class="text-center text-muted" style="padding: 24px;">No confirmed CBB bets in this filter yet. Click "Confirm Bet" on any Spread, Over/Under, or Teaser to track CLV &amp; Buy Out alerts.</td></tr>`;
        return;
      }

      tb.innerHTML = filtered.map(b => {
        const g = (SLATE.games || []).find(x => String(x.game_id) === String(b.game_id));
        const gStarted = Boolean(g && isCbbGameStarted(g));
        const curLine = g
          ? (b.market === "SPREAD"
              ? (b.side === "HOME" ? g.home_spread : (g.home_spread != null ? -g.home_spread : null))
              : (b.market === "TOTAL" ? g.total : null))
          : null;
        let clvHtml = '<span class="text-muted">\u2014</span>';
        if (curLine != null && b.entry_line != null && b.market !== "TEASER") {
          const clv = b.market === "SPREAD"
            ? (Number(b.entry_line) - Number(curLine))
            : (b.side === "OVER" ? (Number(curLine) - Number(b.entry_line)) : (Number(b.entry_line) - Number(curLine)));
          clvHtml = `<span class="${clv >= 0 ? "text-emerald" : "text-rose"} fw-bold">${fmtSign(clv, 1)} pts</span>`;
        }
        const bo = !gStarted && isBetBuyoutAlert(b);
        const resUp = String(b.result || "PENDING").toUpperCase();
        const stake = Number(b.stake_dollars || (b.market === "TEASER" ? TEASER_STAKE : FLAT_STAKE));
        const pnl = calcBetPnl(b);
        const pnlHtml = resUp === "PENDING"
          ? '<span class="text-muted">\u2014</span>'
          : `<span class="fw-bold ${pnl > 0 ? "text-emerald" : pnl < 0 ? "text-rose" : "text-muted"}">${fmtDollars(pnl, true)}</span>`;
        const resCls = resUp === "WIN" ? "badge-emerald" : resUp === "LOSS" ? "badge-rose" : resUp === "PUSH" ? "badge-amber" : "badge-sky";
        const scoreTag = (gStarted && resUp === "PENDING" && g && g.away_score != null && g.home_score != null)
          ? ` (${g.away_score}\u2013${g.home_score})`
          : "";
        const statusBadge = (resUp === "PENDING" && gStarted)
          ? `<span class="badge badge-sky" title="Game started — pre-tipoff line locked">&#128274; LIVE${esc(scoreTag)}</span>`
          : `<span class="badge ${resCls}">${esc(resUp)}</span>`;
        const curLineHtml = curLine != null
          ? `${esc(curLine)}${gStarted ? ' <span class="fs-11 text-muted" title="Locked pre-tipoff">&#128274;</span>' : ""}`
          : "\u2014";
        return `<tr class="${bo ? "row-buyout" : ""}">
          <td class="num fs-12">${esc(b.game_date)}</td>
          <td>
            <div class="fw-bold">${esc(b.label)} <span class="badge badge-muted">${esc(b.market)}</span></div>
            <div class="fs-11 text-muted">${esc(b.matchup)}${gStarted && g && g.status_detail ? ` &middot; ${esc(g.status_detail)}` : ""}</div>
          </td>
          <td class="fs-12">${esc(b.venue || "Novig")}</td>
          <td class="num fs-12">${b.entry_line != null ? esc(b.entry_line) : "\u2014"} (${fmtOdds(b.entry_odds)})</td>
          <td class="num fs-12">${curLineHtml}</td>
          <td class="num fs-12">${clvHtml}</td>
          <td class="text-right num fw-bold">$${fmtStake(stake)}</td>
          <td class="text-right num">${pnlHtml}</td>
          <td class="text-right">
            ${bo
              ? `<button type="button" class="badge-buyout btn-buyout-action" title="${esc(buyoutReason(b))}" onclick="buyOutBet('${esc(b.bet_id)}')">&#9888; Buy Out</button>`
              : `${statusBadge} <button type="button" class="btn btn-xs btn-danger" onclick="buyOutBet('${esc(b.bet_id)}')">Remove</button>`}
          </td>
        </tr>`;
      }).join("");
    }

    function renderBacktest() {
      const bt = SLATE.backtest_summary || {};
      const op = bt.vs_opening_line || {};
      const cl = bt.vs_closing_line || {};
      const acc = bt.accuracy || {};
      const bpiGate = op.spread_bpi_consensus_gate || {};
      const nGames = bt.total_oof_games || 0;
      document.getElementById("badge-bt-cnt").textContent = nGames >= 1000 ? (nGames / 1000).toFixed(1) + "K" : String(nGames);

      const sp4 = (op.spread_anchored_by_ev || {})["ev>=4.0%"] || {};
      const bpiStrong = bpiGate["V1 + BPI Strong Agree (>=+1.5)"] || {};
      const tot4 = (op.total_anchored_by_ev || {})["ev>=4.0%"] || {};
      document.getElementById("bt-kpis").innerHTML = `
        <div class="kpi-box"><div class="kpi-label">Walk-Forward OOF Sample</div><div class="kpi-val num">${nGames.toLocaleString()}</div><div class="kpi-sub">4 Seasons (${(bt.eval_seasons||[]).join(", ")}) &middot; 0% Leakage</div></div>
        <div class="kpi-box" style="border-color: rgba(16, 185, 129, 0.35);"><div class="kpi-label text-emerald">BPI Strong Agree Spreads</div><div class="kpi-val num text-emerald">${bpiStrong.win_rate ? fmtPct(bpiStrong.win_rate, 2) : fmtPct(sp4.win_rate, 2)}</div><div class="kpi-sub">ROI -110: ${fmtPct(bpiStrong.roi_110 ?? sp4.roi_110, 2)} &middot; 0% Exch: ${fmtPct(bpiStrong.roi_exchange_0pct ?? sp4.roi_exchange_0pct, 2)}</div></div>
        <div class="kpi-box" style="border-color: rgba(56, 189, 248, 0.35);"><div class="kpi-label text-sky">Totals EV &ge; 4% (Open)</div><div class="kpi-val num text-sky">${fmtPct(tot4.win_rate, 2)}</div><div class="kpi-sub">ROI -110: ${fmtPct(tot4.roi_110, 2)} &middot; 0% Exch: ${fmtPct(tot4.roi_exchange_0pct, 2)}</div></div>
        <div class="kpi-box"><div class="kpi-label">Mean Open&rarr;Close CLV</div><div class="kpi-val num text-emerald">${fmtSign(bpiStrong.mean_clv_pts ?? sp4.mean_clv_pts, 2)} pts</div><div class="kpi-sub">Totals EV&ge;4%: ${fmtSign(tot4.mean_clv_pts, 2)} pts</div></div>
        <div class="kpi-box"><div class="kpi-label">Beat Close Rate</div><div class="kpi-val num text-sky">${fmtPct(bpiStrong.beat_close_pct ?? tot4.beat_close_pct, 1)}</div><div class="kpi-sub">Totals: ${fmtPct(tot4.beat_close_pct, 1)} &middot; Spreads: ${fmtPct(sp4.beat_close_pct, 1)}</div></div>
      `;

      const rowHtml = (mapObj) => Object.entries(mapObj || {}).map(([k, v]) => `<tr>
        <td><strong>${esc(k)}</strong></td>
        <td class="num">${(v.bets || 0).toLocaleString()}</td>
        <td class="num">${v.wins || 0}-${v.losses || 0}</td>
        <td class="num ${v.win_rate >= 0.524 ? "text-emerald fw-bold" : "text-amber fw-bold"}">${fmtPct(v.win_rate, 2)} <span class="text-muted">[${fmtPct((v.wilson_95_ci || [])[0], 1)}&ndash;${fmtPct((v.wilson_95_ci || [])[1], 1)}]</span></td>
        <td class="num ${v.roi_110 >= 0 ? "text-emerald fw-bold" : "text-rose fw-bold"}">${fmtSign((v.roi_110 || 0) * 100, 2)}%</td>
        <td class="num ${v.roi_exchange_0pct >= 0 ? "text-emerald fw-bold" : "text-rose fw-bold"}">${fmtSign((v.roi_exchange_0pct || 0) * 100, 2)}%</td>
        <td class="num ${v.mean_clv_pts >= 0.25 ? "text-emerald fw-bold" : "text-muted"}">${fmtSign(v.mean_clv_pts, 3)} (${fmtPct(v.beat_close_pct, 1)})</td>
      </tr>`).join("");

      const bpiGateRows = Object.keys(bpiGate).length
        ? `<tr><td colspan="7" style="background:rgba(56,189,248,0.08);color:#7dd3fc;font-size:11px;font-weight:800;letter-spacing:0.05em;text-transform:uppercase;">ESPN BPI Pre-Game Consensus Confirmation &amp; Trap Filter (Applied to V1 EV &ge; 2.5%)</td></tr>` + rowHtml(bpiGate)
        : "";
      document.getElementById("bt-spread-tbody").innerHTML = rowHtml(op.spread_anchored_by_ev) + bpiGateRows;
      document.getElementById("bt-total-tbody").innerHTML = rowHtml(op.total_anchored_by_ev);

      document.getElementById("bt-season-tbody").innerHTML = Object.entries(op.by_season_ev25 || {}).map(([yr, obj]) => {
        const s = obj.spread || {};
        const t = obj.total || {};
        return `<tr>
          <td><strong>${esc(yr)}</strong></td>
          <td class="num ${s.win_rate >= 0.524 ? "text-emerald fw-bold" : "text-amber fw-bold"}">${fmtPct(s.win_rate, 2)} (${s.bets || 0})</td>
          <td class="num ${s.roi_exchange_0pct >= 0 ? "text-emerald fw-bold" : "text-rose fw-bold"}">${fmtSign((s.roi_exchange_0pct || 0) * 100, 2)}%</td>
          <td class="num text-emerald fw-bold">${fmtSign(s.mean_clv_pts, 2)}</td>
          <td class="num ${t.win_rate >= 0.524 ? "text-emerald fw-bold" : "text-amber fw-bold"}">${fmtPct(t.win_rate, 2)} (${t.bets || 0})</td>
          <td class="num ${t.roi_exchange_0pct >= 0 ? "text-emerald fw-bold" : "text-rose fw-bold"}">${fmtSign((t.roi_exchange_0pct || 0) * 100, 2)}%</td>
          <td class="num text-emerald fw-bold">${fmtSign(t.mean_clv_pts, 2)}</td>
        </tr>`;
      }).join("");

      const clSp = (cl.spread_anchored_by_ev || {})["ev>=2.5%"] || {};
      const clTot = (cl.total_anchored_by_ev || {})["ev>=2.5%"] || {};
      document.getElementById("bt-acc-tbody").innerHTML = `
        <tr><td>Spread &mdash; Anchored vs Open</td><td class="num">${(acc.spread_anchored_vs_open || {}).n || 0}</td><td class="num text-emerald fw-bold">${(acc.spread_anchored_vs_open || {}).mae || "\u2014"}</td><td class="num">${(acc.spread_anchored_vs_open || {}).rmse || "\u2014"}</td><td class="text-muted">Beats Vegas Open MAE (${(acc.spread_vegas_open || {}).mae || "\u2014"})</td></tr>
        <tr><td>Spread &mdash; Vegas Closing</td><td class="num">${(acc.spread_vegas_close || {}).n || 0}</td><td class="num">${(acc.spread_vegas_close || {}).mae || "\u2014"}</td><td class="num">${(acc.spread_vegas_close || {}).rmse || "\u2014"}</td><td class="text-muted">Efficient tipoff benchmark</td></tr>
        <tr><td>Total &mdash; Anchored vs Open</td><td class="num">${(acc.total_anchored_vs_open || {}).n || 0}</td><td class="num text-emerald fw-bold">${(acc.total_anchored_vs_open || {}).mae || "\u2014"}</td><td class="num">${(acc.total_anchored_vs_open || {}).rmse || "\u2014"}</td><td class="text-muted">Beats Vegas Open MAE (${(acc.total_vegas_open || {}).mae || "\u2014"})</td></tr>
        <tr><td>Total &mdash; Vegas Closing</td><td class="num">${(acc.total_vegas_close || {}).n || 0}</td><td class="num">${(acc.total_vegas_close || {}).mae || "\u2014"}</td><td class="num">${(acc.total_vegas_close || {}).rmse || "\u2014"}</td><td class="text-muted">Efficient tipoff benchmark</td></tr>
        <tr><td>Spread vs Closing Line (EV &ge; 2.5%)</td><td class="num">${clSp.bets || 0}</td><td class="num">\u2014</td><td class="num">${fmtPct(clSp.win_rate, 2)} (ROI -110: ${fmtSign((clSp.roi_110 || 0) * 100, 2)}%)</td><td class="text-muted">Why early / exchange execution matters</td></tr>
        <tr><td>Total vs Closing Line (EV &ge; 2.5%)</td><td class="num">${clTot.bets || 0}</td><td class="num">\u2014</td><td class="num">${fmtPct(clTot.win_rate, 2)} (ROI -110: ${fmtSign((clTot.roi_110 || 0) * 100, 2)}%)</td><td class="text-muted">Attack FRESH LINE &amp; Novig / Kalshi lag</td></tr>
      `;
    }

    function renderAll() {
      syncVenueUI();
      const recData = getRecommendedRows();
      renderHeaderAndSummaries(recData);
      renderRecommendedTables(recData);
      renderDailyTeaser();
      renderGamesSection();
      renderTracker();
      renderBacktest();
    }

    document.getElementById("venueSelect").addEventListener("change", (e) => {
      try { localStorage.setItem("edge_desk_venue", e.target.value === "kalshi" ? "kalshi" : "novig"); } catch (_e) {}
      renderAll();
    });
    loadLocalState();
    initVenueFromStorage();
    renderAll();
    refreshLiveData(false);
    if (window.location.protocol.startsWith("http")) {
      setInterval(() => refreshLiveData(false), 60000);
    }
  </script>
</body>
</html>
"""


def build_cbb_dashboard_html(
    payload: dict[str, Any],
    *,
    out_path: str | Path | None = None,
) -> Path | str:
    """Render self-contained interactive Men's CBB Spreads & Over/Unders Edge Desk HTML."""
    data_json = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    html = _HTML_TEMPLATE.replace("__DATA_JSON__", data_json)
    if out_path is not None:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(html, encoding="utf-8")
        return p
    return html
