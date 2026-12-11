"""Strictly Point-in-Time ESPN BPI Pre-Game Predictor & Live Power Index Loader.

Fetches ESPN's pre-game BPI matchup projection (`teampredmov`, `teampredwinpct`,
`matchupquality`) from ESPN Core API (`.../competitions/{gid}/predictor`) — which
incorporates preseason transfer-portal, recruiting, returning-minutes priors, and
play-by-play opponent-adjusted efficiency, frozen strictly pre-game without using Vegas lines.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import requests

from cbb_model.config import ODDS_SEASONS, RAW_DIR

ESPN_CORE_PREDICTOR_URL = (
    "https://sports.core.api.espn.com/v2/sports/basketball/leagues/"
    "mens-college-basketball/events/{gid}/competitions/{gid}/predictor"
)
ESPN_POWERINDEX_URL = (
    "https://site.web.api.espn.com/apis/fitt/v3/sports/basketball/"
    "mens-college-basketball/powerindex"
)


def _bpi_cache_path(season: int) -> Path:
    return RAW_DIR / f"espn_mbb_bpi_{int(season)}.parquet"


def parse_espn_predictor_json(game_id: int, season: int, body: dict[str, Any]) -> dict[str, Any] | None:
    """Extract strictly pre-game home BPI predicted margin, win probability, and matchup quality."""
    if not isinstance(body, dict):
        return None
    ht = body.get("homeTeam") or {}
    stats = ht.get("statistics") or []
    if not stats:
        return None
    stat_map: dict[str, float] = {}
    for s in stats:
        nm = str(s.get("name") or "").strip().lower()
        val = s.get("value")
        if nm and val is not None:
            try:
                stat_map[nm] = float(val)
            except (TypeError, ValueError):
                pass
    mov = stat_map.get("teampredmov")
    win_pct = stat_map.get("teampredwinpct") or stat_map.get("gameprojection")
    mq = stat_map.get("matchupquality")
    if mov is None and win_pct is None:
        return None
    return {
        "game_id": int(game_id),
        "season": int(season),
        "bpi_home_mov": round(float(mov), 4) if mov is not None else None,
        "bpi_home_win_prob": round(float(win_pct) / 100.0, 5) if win_pct is not None else None,
        "bpi_matchup_quality": round(float(mq), 2) if mq is not None else None,
    }


def fetch_season_bpi(
    season: int,
    game_ids: Iterable[int],
    *,
    max_workers: int = 50,
    checkpoint_every: int = 1500,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Concurrently fetch & cache point-in-time pre-game ESPN BPI predictors for a season."""
    cache_p = _bpi_cache_path(season)
    existing_df = pd.DataFrame()
    done_ids: set[int] = set()
    if cache_p.exists() and cache_p.stat().st_size > 100 and not force_refresh:
        existing_df = pd.read_parquet(cache_p)
        if "game_id" in existing_df.columns:
            done_ids = set(pd.to_numeric(existing_df["game_id"], errors="coerce").dropna().astype("int64").tolist())

    target_ids = [int(g) for g in sorted({int(x) for x in game_ids}) if int(g) not in done_ids]
    if not target_ids:
        return existing_df

    sess = requests.Session()
    adapter = requests.adapters.HTTPAdapter(pool_connections=max_workers + 8, pool_maxsize=max_workers + 8)
    sess.mount("https://", adapter)

    def _fetch_one(gid: int) -> dict[str, Any]:
        url = ESPN_CORE_PREDICTOR_URL.format(gid=gid)
        for attempt in range(2):
            try:
                r = sess.get(url, timeout=8)
                if r.status_code == 200:
                    rec = parse_espn_predictor_json(gid, season, r.json())
                    if rec is not None:
                        return rec
                    return {"game_id": gid, "season": season, "bpi_home_mov": None, "bpi_home_win_prob": None, "bpi_matchup_quality": None}
                if r.status_code == 404:
                    return {"game_id": gid, "season": season, "bpi_home_mov": None, "bpi_home_win_prob": None, "bpi_matchup_quality": None}
            except Exception:
                if attempt == 0:
                    continue
        return {"game_id": gid, "season": season, "bpi_home_mov": None, "bpi_home_win_prob": None, "bpi_matchup_quality": None}

    new_rows: list[dict[str, Any]] = []
    processed = 0
    total = len(target_ids)
    print(f"[bpi_loader] Season {season}: fetching {total} games ({len(done_ids)} cached)...", flush=True)

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(_fetch_one, gid): gid for gid in target_ids}
        for fut in as_completed(futs):
            new_rows.append(fut.result())
            processed += 1
            if processed % checkpoint_every == 0 or processed == total:
                chunk = pd.DataFrame(new_rows)
                combined = pd.concat([existing_df, chunk], ignore_index=True) if not existing_df.empty else chunk
                combined = combined.drop_duplicates(subset=["game_id"], keep="last")
                tmp = cache_p.with_suffix(".parquet.tmp")
                combined.to_parquet(tmp, index=False, compression="zstd")
                tmp.replace(cache_p)
                existing_df = combined
                new_rows = []
                n_ok = int(existing_df["bpi_home_mov"].notna().sum()) if "bpi_home_mov" in existing_df.columns else 0
                print(f"[bpi_loader] Season {season}: {processed}/{total} | cached={len(existing_df)} (with_bpi={n_ok})", flush=True)
    return existing_df


def load_historical_bpi(seasons: Iterable[int] = ODDS_SEASONS) -> pd.DataFrame:
    """Load locally cached ESPN pre-game BPI predictors across seasons."""
    frames: list[pd.DataFrame] = []
    for yr in sorted({int(s) for s in seasons}):
        p = _bpi_cache_path(yr)
        if p.exists() and p.stat().st_size > 100:
            frames.append(pd.read_parquet(p))
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    out["game_id"] = pd.to_numeric(out["game_id"], errors="coerce").astype("Int64")
    out = out.dropna(subset=["game_id"]).copy()
    out["game_id"] = out["game_id"].astype("int64")
    return out.drop_duplicates(subset=["game_id"], keep="last").reset_index(drop=True)


def fetch_live_bpi_for_games(game_ids: Iterable[int], *, max_workers: int = 16, timeout: int = 8) -> dict[int, dict[str, Any]]:
    """Concurrently fetch live pre-game ESPN BPI `predictor` for today's & tomorrow's scheduled games."""
    ids = [int(g) for g in sorted({int(x) for x in game_ids})]
    if not ids:
        return {}
    sess = requests.Session()
    out: dict[int, dict[str, Any]] = {}

    def _one(gid: int) -> tuple[int, dict[str, Any] | None]:
        try:
            r = sess.get(ESPN_CORE_PREDICTOR_URL.format(gid=gid), timeout=timeout)
            if r.status_code == 200:
                return gid, parse_espn_predictor_json(gid, 0, r.json())
        except Exception:
            pass
        return gid, None

    with ThreadPoolExecutor(max_workers=min(max_workers, len(ids))) as ex:
        for gid, rec in ex.map(_one, ids):
            if rec is not None:
                out[gid] = rec
    return out


def fetch_live_espn_bpi_table(season: int, *, timeout: int = 10) -> dict[int, dict[str, float]]:
    """Fetch current season ESPN BPI power index (`bpi`, `bpi_off`, `bpi_def`, `bpi_rank`) for all ~365 D1 teams."""
    out: dict[int, dict[str, float]] = {}
    for page in range(1, 10):
        try:
            r = requests.get(
                ESPN_POWERINDEX_URL,
                params={"region": "us", "lang": "en", "season": int(season), "limit": 50, "page": page},
                timeout=timeout,
            )
            if r.status_code != 200:
                break
            d = r.json()
            cats = d.get("categories") or []
            bpi_names = next((c.get("names") or [] for c in cats if c.get("name") == "bpi"), [])
            idx_map = {nm: i for i, nm in enumerate(bpi_names)}
            teams = d.get("teams") or []
            if not teams:
                break
            for t in teams:
                tid = int((t.get("team") or {}).get("id") or 0)
                if not tid:
                    continue
                b_vals = next((c.get("values") or [] for c in (t.get("categories") or []) if c.get("name") == "bpi"), [])
                def _gv(k: str) -> float | None:
                    ix = idx_map.get(k)
                    if ix is not None and ix < len(b_vals) and b_vals[ix] is not None:
                        return float(b_vals[ix])
                    return None
                bpi_v = _gv("bpi")
                if bpi_v is not None:
                    out[tid] = {
                        "bpi": round(bpi_v, 3),
                        "bpi_off": round(_gv("bpioffense") or 0.0, 3),
                        "bpi_def": round(_gv("bpidefense") or 0.0, 3),
                        "bpi_rank": float(_gv("bpirank") or 200.0),
                    }
            pages = int((d.get("pagination") or {}).get("pages") or 1)
            if page >= pages:
                break
        except Exception:
            break
    return out
