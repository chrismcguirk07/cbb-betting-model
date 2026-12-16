#!/usr/bin/env python3
"""Automated Men's CBB daily dashboard builder & publisher to Railway production.

Refreshes current-season SportsDataverse schedules & team boxscores, incrementally
fetches ESPN pre-game opening/closing odds for newly completed games, retrains the
walk-forward opening-line residual model through yesterday, scores today's (+ tomorrow's)
Men's D1 slate with live ESPN BPI + Kalshi + Novig + DraftKings odds, verifies JS syntax,
and atomically publishes the HTML to Railway's persistent volume via `POST /api/cbb/publish`.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from zoneinfo import ZoneInfo

import requests

from cbb_model.config import CURRENT_SEASON, DASHBOARDS_DIR, DEFAULT_SEASONS
from cbb_model.dashboard import build_cbb_dashboard_html
from cbb_model.data.loader import load_schedules, load_team_boxscores
from cbb_model.data.odds_loader import fetch_season_odds
from cbb_model.predict import build_live_cbb_slate

ET_TZ = ZoneInfo("America/New_York")


def _verify_html(html_path: Path) -> None:
    html = html_path.read_text(encoding="utf-8")
    if "EMBEDDED_PAYLOAD" not in html:
        raise RuntimeError(f"{html_path} is missing EMBEDDED_PAYLOAD.")
    m = re.search(r"<script>([\s\S]*?)</script>", html)
    if not m:
        raise RuntimeError(f"{html_path} is missing its inline <script> block.")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
        tf.write(m.group(1))
        js_tmp = Path(tf.name)
    try:
        res = subprocess.run(["node", "--check", str(js_tmp)], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"JS syntax check failed:\n{res.stderr or res.stdout}")
    finally:
        js_tmp.unlink(missing_ok=True)


def _publish_html(html_path: Path, publish_url: str, publish_token: str) -> dict:
    endpoint = f"{publish_url.rstrip('/')}/api/cbb/publish"
    html_bytes = html_path.read_bytes()
    headers = {
        "Content-Type": "text/html; charset=utf-8",
        "X-CBB-Publish-Token": publish_token,
        "X-NFL-Publish-Token": publish_token,
    }
    last_err: Exception | None = None
    for attempt in range(1, 4):
        try:
            resp = requests.post(endpoint, data=html_bytes, headers=headers, timeout=60)
            if resp.status_code == 200:
                body = resp.json()
                if not body.get("published"):
                    raise RuntimeError(f"Unexpected publish response: {body}")
                return body
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
        except Exception as exc:
            last_err = exc
            if attempt < 3:
                wait_s = attempt * 5
                print(f"[cbb-publish] attempt {attempt} failed ({exc}); retrying in {wait_s}s...", flush=True)
                time.sleep(wait_s)
    raise RuntimeError(f"Failed to publish CBB dashboard after 3 attempts: {last_err}")


def _refresh_current_season_odds(max_workers: int = 30) -> None:
    """Incrementally fetch ESPN odds for newly completed games in the current CBB season."""
    sched = load_schedules([CURRENT_SEASON], refresh_current=True)
    tbox = load_team_boxscores([CURRENT_SEASON], refresh_current=True)
    if sched.empty or tbox.empty:
        return
    sub_s = sched[sched["season"] == CURRENT_SEASON]
    if "status_type_completed" in sub_s.columns:
        sub_s = sub_s[sub_s["status_type_completed"] == True]
    valid_gids = set(tbox[tbox["season"] == CURRENT_SEASON]["game_id"].unique())
    gids = [int(g) for g in sub_s["game_id"].unique() if int(g) in valid_gids]
    if gids:
        fetch_season_odds(CURRENT_SEASON, gids, max_workers=max_workers)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and publish today's Men's CBB dashboard to Railway.")
    parser.add_argument("--date", type=str, default=None, help="Target date YYYY-MM-DD (default: today ET).")
    parser.add_argument("--skip-refresh", action="store_true", help="Skip refreshing current-season SportsDataverse data.")
    parser.add_argument("--skip-odds-ingest", action="store_true", help="Skip incremental current-season ESPN odds fetch.")
    parser.add_argument("--dry-run", action="store_true", help="Build and verify HTML locally without publishing.")
    parser.add_argument("--out", type=str, default=str(DASHBOARDS_DIR / "cbb_dashboard.html"))
    args = parser.parse_args()

    t0 = time.monotonic()
    now_et = datetime.now(ET_TZ)
    target_date = args.date or now_et.strftime("%Y-%m-%d")
    refresh_cur = not args.skip_refresh

    print(
        f"[cbb-auto] now_et={now_et.strftime('%Y-%m-%d %H:%M %Z')} | "
        f"target_date={target_date} | refresh_current={refresh_cur}",
        flush=True,
    )

    if refresh_cur and not args.skip_odds_ingest:
        try:
            _refresh_current_season_odds(max_workers=30)
        except Exception as exc:
            print(f"[cbb-auto] Warning: incremental current-season odds refresh failed ({exc}); continuing with cached odds.", flush=True)

    # Ensure historical seasons are warmed locally (cached once on disk / GitHub Actions cache)
    load_schedules(DEFAULT_SEASONS, refresh_current=False)
    load_team_boxscores(DEFAULT_SEASONS, refresh_current=False)

    payload = build_live_cbb_slate(date_str=target_date, include_tomorrow=False, refresh_current=refresh_cur)
    out_path = Path(build_cbb_dashboard_html(payload, out_path=args.out))
    _verify_html(out_path)
    build_s = time.monotonic() - t0

    bpi_strong = 0
    for g in payload.get("games") or []:
        sr = g.get("spread_rec") or {}
        if str(sr.get("bpi_status") or "").upper() == "STRONG AGREE":
            bpi_strong += 1

    print(
        f"[cbb-auto] built & verified {out_path.name} in {build_s:.1f}s | "
        f"dates={payload.get('dates_covered')} | games={payload.get('n_games')} "
        f"(pregame={payload.get('n_pregame')}) | bpi={payload.get('n_bpi_matched')} "
        f"(strong={bpi_strong}) | kalshi={payload.get('n_kalshi_matched')} | novig={payload.get('n_novig_matched')}",
        flush=True,
    )

    if args.dry_run:
        print("[cbb-auto] --dry-run set; skipping Railway publish.", flush=True)
        return 0

    publish_url = (
        os.getenv("CBB_PUBLISH_URL")
        or os.getenv("NFL_PUBLISH_URL")
        or "https://nba-prop-model-production.up.railway.app"
    ).strip()
    publish_token = (os.getenv("CBB_PUBLISH_TOKEN") or os.getenv("NFL_PUBLISH_TOKEN") or "").strip()
    if not publish_token:
        print("[cbb-auto] ERROR: CBB_PUBLISH_TOKEN (or NFL_PUBLISH_TOKEN) is not set.", file=sys.stderr)
        return 2

    res = _publish_html(out_path, publish_url, publish_token)
    print(
        f"[cbb-auto] PUBLISHED to {publish_url}/cbb -> slate_date={res.get('slate_date')} "
        f"dates={res.get('dates_covered')} games={res.get('n_games')} pregame={res.get('n_pregame')} "
        f"generated_at={res.get('generated_at')}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
