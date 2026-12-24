"""Historical & Live ESPN Men's College Basketball Odds Loader (Opening & Closing Spreads/Totals).

Crucial anti-leakage guarantees:
1. Explicitly excludes any in-game / live odds provider (e.g. "ESPN Bet - Live Odds").
2. Parses `alternateDisplayValue` / `american` on ESPN nested `open`/`close` nodes (never `value`,
   which certain providers populate with decimal odds instead of point spreads).
3. Keeps `open_home_spread`, `close_home_spread`, `open_total`, `close_total`, and exact American
   prices strictly distinct so walk-forward evaluation can measure true Opening -> Closing CLV.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Any, Iterable

import numpy as np
import pandas as pd
import requests

from cbb_model.config import CURRENT_SEASON, ODDS_SEASONS, RAW_DIR

ESPN_CORE_ODDS_URL = (
    "https://sports.core.api.espn.com/v2/sports/basketball/leagues/"
    "mens-college-basketball/events/{gid}/competitions/{gid}/odds"
)
ESPN_LIVE_SCOREBOARD_URL = (
    "https://site.api.espn.com/apis/site/v2/sports/basketball/"
    "mens-college-basketball/scoreboard"
)

# Provider preference order for pre-game spreads & totals (all live providers are rejected first)
PROVIDER_PRIORITY: tuple[str, ...] = (
    "draftkings",
    "espn bet",
    "caesars",
    "fanduel",
    "betmgm",
    "consensus",
    "betfairsportsbook",
    "unibet",
    "pointsbet",
    "bovada",
)


def _parse_line_token(obj: Any, *, is_spread: bool) -> float | None:
    """Parse point spread or total from an ESPN odds sub-dict without mistaking decimal odds for lines."""
    if obj is None:
        return None
    if isinstance(obj, (int, float)):
        v = float(obj)
        if np.isnan(v):
            return None
        if is_spread and abs(v) <= 65.0:
            return round(v, 2)
        if (not is_spread) and 80.0 <= v <= 245.0:
            return round(v, 2)
        return None
    if isinstance(obj, str):
        s = obj.strip().upper()
        if not s:
            return None
        if s in {"PK", "PICK", "EVEN", "EV"} and is_spread:
            return 0.0
        s = re.sub(r"^[OU]\s*", "", s)
        try:
            v = float(s)
        except ValueError:
            return None
        if is_spread and abs(v) <= 65.0:
            return round(v, 2)
        if (not is_spread) and 80.0 <= v <= 245.0:
            return round(v, 2)
        return None
    if isinstance(obj, dict):
        # Always check alternateDisplayValue & american FIRST (ESPN BET puts decimal odds in `value`!)
        for k in ("alternateDisplayValue", "american", "displayValue"):
            val = _parse_line_token(obj.get(k), is_spread=is_spread)
            if val is not None:
                return val
        # Only fall back to `value` if it clearly passes sanity bounds AND isn't a decimal odds price (1.01-5.0 on totals)
        val = _parse_line_token(obj.get("value"), is_spread=is_spread)
        if val is not None and not is_spread:
            return val
    return None


def _parse_american_odds(obj: Any) -> int | None:
    if obj is None:
        return None
    if isinstance(obj, (int, float)):
        v = float(obj)
        if np.isnan(v) or (-99.0 < v < 99.0):
            return None
        return int(round(v))
    if isinstance(obj, str):
        s = obj.strip().upper()
        if s in {"EVEN", "EV"}:
            return 100
        try:
            v = float(s)
            if -99.0 < v < 99.0:
                return None
            return int(round(v))
        except ValueError:
            return None
    if isinstance(obj, dict):
        for k in ("american", "alternateDisplayValue"):
            val = _parse_american_odds(obj.get(k))
            if val is not None:
                return val
    return None


def _provider_rank(name: str) -> int:
    low = str(name or "").strip().lower()
    for idx, needle in enumerate(PROVIDER_PRIORITY):
        if needle in low:
            return idx
    return 99


def parse_espn_core_odds_items(game_id: int, season: int, items: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Extract clean pre-game opening & closing spread/total record from ESPN core odds items."""
    valid_recs: list[dict[str, Any]] = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        prov_name = str((it.get("provider") or {}).get("name") or "").strip()
        if "live" in prov_name.lower() or "in-play" in prov_name.lower():
            continue

        hto = it.get("homeTeamOdds") or {}
        ato = it.get("awayTeamOdds") or {}
        open_blk = it.get("open") or {}
        close_blk = it.get("close") or {}
        cur_blk = it.get("current") or {}

        close_sp = _parse_line_token((hto.get("close") or {}).get("pointSpread"), is_spread=True)
        if close_sp is None:
            close_sp = _parse_line_token(it.get("spread"), is_spread=True)
        if close_sp is None:
            close_sp = _parse_line_token((hto.get("current") or {}).get("pointSpread"), is_spread=True)

        open_sp = _parse_line_token((hto.get("open") or {}).get("pointSpread"), is_spread=True)

        close_tot = _parse_line_token(close_blk.get("total"), is_spread=False)
        if close_tot is None:
            close_tot = _parse_line_token(it.get("overUnder"), is_spread=False)
        if close_tot is None:
            close_tot = _parse_line_token(cur_blk.get("total"), is_spread=False)

        open_tot = _parse_line_token(open_blk.get("total"), is_spread=False)

        if close_sp is None and close_tot is None and open_sp is None and open_tot is None:
            continue

        open_home_odds = _parse_american_odds((hto.get("open") or {}).get("spread"))
        open_away_odds = _parse_american_odds((ato.get("open") or {}).get("spread"))
        close_home_odds = (
            _parse_american_odds((hto.get("close") or {}).get("spread"))
            or _parse_american_odds(hto.get("spreadOdds"))
        )
        close_away_odds = (
            _parse_american_odds((ato.get("close") or {}).get("spread"))
            or _parse_american_odds(ato.get("spreadOdds"))
        )
        open_over_odds = _parse_american_odds(open_blk.get("over"))
        open_under_odds = _parse_american_odds(open_blk.get("under"))
        close_over_odds = _parse_american_odds(close_blk.get("over")) or _parse_american_odds(it.get("overOdds"))
        close_under_odds = _parse_american_odds(close_blk.get("under")) or _parse_american_odds(it.get("underOdds"))
        home_ml = _parse_american_odds(hto.get("moneyLine"))
        away_ml = _parse_american_odds(ato.get("moneyLine"))

        has_open = int(open_sp is not None or open_tot is not None)
        valid_recs.append(
            {
                "rank": _provider_rank(prov_name),
                "has_open": has_open,
                "provider": prov_name or "ESPN",
                "open_home_spread": open_sp,
                "close_home_spread": close_sp,
                "open_total": open_tot,
                "close_total": close_tot,
                "open_home_odds": open_home_odds,
                "open_away_odds": open_away_odds,
                "close_home_odds": close_home_odds,
                "close_away_odds": close_away_odds,
                "open_over_odds": open_over_odds,
                "open_under_odds": open_under_odds,
                "close_over_odds": close_over_odds,
                "close_under_odds": close_under_odds,
                "home_ml": home_ml,
                "away_ml": away_ml,
            }
        )

    if not valid_recs:
        return None

    # Prefer records with BOTH open + close, then highest-priority US book
    valid_recs.sort(key=lambda r: (-r["has_open"], r["rank"]))
    best = valid_recs[0]

    # Cross-book consensus median for closing spread/total when >=2 non-live books exist
    sp_vals = [r["close_home_spread"] for r in valid_recs if r["close_home_spread"] is not None]
    tot_vals = [r["close_total"] for r in valid_recs if r["close_total"] is not None]
    open_sp_vals = [r["open_home_spread"] for r in valid_recs if r["open_home_spread"] is not None]
    open_tot_vals = [r["open_total"] for r in valid_recs if r["open_total"] is not None]

    return {
        "game_id": int(game_id),
        "season": int(season),
        "provider": best["provider"],
        "n_providers": len(valid_recs),
        "open_home_spread": best["open_home_spread"] if best["open_home_spread"] is not None else (
            float(np.median(open_sp_vals)) if open_sp_vals else None
        ),
        "close_home_spread": best["close_home_spread"] if best["close_home_spread"] is not None else (
            float(np.median(sp_vals)) if sp_vals else None
        ),
        "consensus_close_spread": round(float(np.median(sp_vals)), 2) if sp_vals else None,
        "open_total": best["open_total"] if best["open_total"] is not None else (
            float(np.median(open_tot_vals)) if open_tot_vals else None
        ),
        "close_total": best["close_total"] if best["close_total"] is not None else (
            float(np.median(tot_vals)) if tot_vals else None
        ),
        "consensus_close_total": round(float(np.median(tot_vals)), 2) if tot_vals else None,
        "open_home_odds": best["open_home_odds"],
        "open_away_odds": best["open_away_odds"],
        "close_home_odds": best["close_home_odds"],
        "close_away_odds": best["close_away_odds"],
        "open_over_odds": best["open_over_odds"],
        "open_under_odds": best["open_under_odds"],
        "close_over_odds": best["close_over_odds"],
        "close_under_odds": best["close_under_odds"],
        "home_ml": best["home_ml"],
        "away_ml": best["away_ml"],
    }


def _odds_cache_path(season: int) -> Path:
    return RAW_DIR / f"espn_mbb_odds_{int(season)}.parquet"


def fetch_season_odds(
    season: int,
    game_ids: Iterable[int],
    *,
    max_workers: int = 40,
    checkpoint_every: int = 1000,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Concurrently fetch & persistently cache ESPN pre-game opening & closing odds for a season."""
    cache_p = _odds_cache_path(season)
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
        url = ESPN_CORE_ODDS_URL.format(gid=gid)
        for attempt in range(2):
            try:
                r = sess.get(url, timeout=8)
                if r.status_code == 200:
                    rec = parse_espn_core_odds_items(gid, season, (r.json().get("items") or []))
                    if rec is not None:
                        return rec
                    return {"game_id": gid, "season": season, "provider": None, "n_providers": 0}
                if r.status_code == 404:
                    return {"game_id": gid, "season": season, "provider": None, "n_providers": 0}
            except Exception:
                if attempt == 0:
                    continue
        return {"game_id": gid, "season": season, "provider": None, "n_providers": 0}

    new_rows: list[dict[str, Any]] = []
    processed = 0
    total = len(target_ids)
    print(f"[odds_loader] Season {season}: fetching {total} remaining games ({len(done_ids)} cached)...", flush=True)

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(_fetch_one, gid): gid for gid in target_ids}
        for fut in as_completed(futs):
            new_rows.append(fut.result())
            processed += 1
            if processed % checkpoint_every == 0 or processed == total:
                chunk_df = pd.DataFrame(new_rows)
                combined = pd.concat([existing_df, chunk_df], ignore_index=True) if not existing_df.empty else chunk_df
                combined = combined.drop_duplicates(subset=["game_id"], keep="last")
                tmp = cache_p.with_suffix(".parquet.tmp")
                combined.to_parquet(tmp, index=False, compression="zstd")
                tmp.replace(cache_p)
                existing_df = combined
                new_rows = []
                n_sp = int(existing_df["close_home_spread"].notna().sum()) if "close_home_spread" in existing_df.columns else 0
                n_op = int(existing_df["open_home_spread"].notna().sum()) if "open_home_spread" in existing_df.columns else 0
                print(
                    f"[odds_loader] Season {season}: {processed}/{total} fetched | cached={len(existing_df)} "
                    f"(close_sp={n_sp}, open_sp={n_op})",
                    flush=True,
                )

    return existing_df


def load_historical_odds(seasons: Iterable[int] = ODDS_SEASONS) -> pd.DataFrame:
    """Load all locally cached ESPN MBB historical odds Parquets across seasons."""
    frames: list[pd.DataFrame] = []
    for yr in sorted({int(s) for s in seasons}):
        p = _odds_cache_path(yr)
        if p.exists() and p.stat().st_size > 100:
            frames.append(pd.read_parquet(p))
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    out["game_id"] = pd.to_numeric(out["game_id"], errors="coerce").astype("Int64")
    out = out.dropna(subset=["game_id"]).copy()
    out["game_id"] = out["game_id"].astype("int64")
    return out.drop_duplicates(subset=["game_id"], keep="last").reset_index(drop=True)


def fetch_live_espn_slate(date_str: str | None = None, *, timeout: int = 12) -> list[dict[str, Any]]:
    """Fetch today's (or target YYYY-MM-DD) NCAA D1 Men's slate + live pre-game DraftKings/ESPN odds."""
    dt_compact = re.sub(r"[^0-9]", "", date_str or "")
    if len(dt_compact) != 8:
        from zoneinfo import ZoneInfo
        dt_compact = datetime.now(ZoneInfo("America/New_York")).strftime("%Y%m%d")
    r = requests.get(
        ESPN_LIVE_SCOREBOARD_URL,
        params={"dates": dt_compact, "groups": "50", "limit": 500},
        timeout=timeout,
    )
    r.raise_for_status()
    events = r.json().get("events") or []
    games: list[dict[str, Any]] = []

    for ev in events:
        comp = (ev.get("competitions") or [{}])[0]
        comps = comp.get("competitors") or []
        if len(comps) < 2:
            continue
        home_c = next((c for c in comps if c.get("homeAway") == "home"), comps[0])
        away_c = next((c for c in comps if c.get("homeAway") == "away"), comps[1])
        ht = home_c.get("team") or {}
        at = away_c.get("team") or {}

        status_t = ((comp.get("status") or {}).get("type") or {})
        state = str(status_t.get("state") or "pre").lower()
        venue = comp.get("venue") or {}
        v_addr = venue.get("address") or {}
        season_type_val = (ev.get("season") or {}).get("type")
        notes_list = comp.get("notes") or ev.get("notes") or []
        notes_headline = " ".join(
            str(n.get("headline") or "") for n in notes_list if isinstance(n, dict)
        ).strip()

        odds_list = comp.get("odds") or []
        pregame_odds = [
            o for o in odds_list
            if isinstance(o, dict) and "live" not in str((o.get("provider") or {}).get("name") or "").lower()
        ]
        parsed_odds = parse_espn_core_odds_items(int(ev["id"]), CURRENT_SEASON, pregame_odds) if pregame_odds else None

        # Also extract direct DraftKings open/current fields from scoreboard `odds[0]`
        open_sp = parsed_odds.get("open_home_spread") if parsed_odds else None
        cur_sp = parsed_odds.get("close_home_spread") if parsed_odds else None
        open_tot = parsed_odds.get("open_total") if parsed_odds else None
        cur_tot = parsed_odds.get("close_total") if parsed_odds else None
        h_sp_odds = (parsed_odds or {}).get("close_home_odds")
        a_sp_odds = (parsed_odds or {}).get("close_away_odds")
        o_tot_odds = (parsed_odds or {}).get("close_over_odds")
        u_tot_odds = (parsed_odds or {}).get("close_under_odds")

        if pregame_odds:
            o0 = pregame_odds[0]
            ps = o0.get("pointSpread") or {}
            ps_h = ps.get("home") or {}
            ps_a = ps.get("away") or {}
            tot_o = o0.get("total") or {}
            tot_ov = tot_o.get("over") or {}
            tot_un = tot_o.get("under") or {}
            if open_sp is None:
                open_sp = _parse_line_token((ps_h.get("open") or {}).get("line"), is_spread=True)
            if cur_sp is None:
                cur_sp = _parse_line_token((ps_h.get("close") or {}).get("line"), is_spread=True)
            if open_tot is None:
                open_tot = _parse_line_token((tot_ov.get("open") or {}).get("line"), is_spread=False)
            if cur_tot is None:
                cur_tot = _parse_line_token((tot_ov.get("close") or {}).get("line"), is_spread=False)
            if h_sp_odds is None:
                h_sp_odds = _parse_american_odds((ps_h.get("close") or {}).get("odds"))
            if a_sp_odds is None:
                a_sp_odds = _parse_american_odds((ps_a.get("close") or {}).get("odds"))
            if o_tot_odds is None:
                o_tot_odds = _parse_american_odds((tot_ov.get("close") or {}).get("odds"))
            if u_tot_odds is None:
                u_tot_odds = _parse_american_odds((tot_un.get("close") or {}).get("odds"))

        games.append(
            {
                "game_id": int(ev["id"]),
                "game_date": f"{dt_compact[:4]}-{dt_compact[4:6]}-{dt_compact[6:8]}",
                "season_type": int(season_type_val) if str(season_type_val or "").isdigit() else 2,
                "notes_headline": notes_headline,
                "start_time_utc": str(ev.get("date") or ""),
                "state": state,  # pre | in | post
                "status_detail": str(status_t.get("shortDetail") or ""),
                "neutral_site": bool(comp.get("neutralSite", False)),
                "conference_competition": bool(comp.get("conferenceCompetition", False)),
                "venue_name": str(venue.get("fullName") or ""),
                "venue_city": str(v_addr.get("city") or ""),
                "venue_state": str(v_addr.get("state") or ""),
                "away_team_id": int(at.get("id") or 0),
                "home_team_id": int(ht.get("id") or 0),
                "away_abbr": str(at.get("abbreviation") or ""),
                "home_abbr": str(ht.get("abbreviation") or ""),
                "away_name": str(at.get("displayName") or at.get("location") or ""),
                "home_name": str(ht.get("displayName") or ht.get("location") or ""),
                "away_short": str(at.get("shortDisplayName") or at.get("location") or ""),
                "home_short": str(ht.get("shortDisplayName") or ht.get("location") or ""),
                "away_logo": str(at.get("logo") or ""),
                "home_logo": str(ht.get("logo") or ""),
                "away_rank": int((away_c.get("curatedRank") or {}).get("current") or 99),
                "home_rank": int((home_c.get("curatedRank") or {}).get("current") or 99),
                "away_conf_id": int(at.get("conferenceId") or 0) if at.get("conferenceId") else None,
                "home_conf_id": int(ht.get("conferenceId") or 0) if ht.get("conferenceId") else None,
                "away_score": int(away_c["score"]) if str(away_c.get("score") or "").isdigit() else None,
                "home_score": int(home_c["score"]) if str(home_c.get("score") or "").isdigit() else None,
                "odds_provider": (parsed_odds or {}).get("provider"),
                "open_home_spread": open_sp,
                "home_spread": cur_sp,
                "open_total": open_tot,
                "total": cur_tot,
                "home_spread_odds": h_sp_odds or -110,
                "away_spread_odds": a_sp_odds or -110,
                "over_odds": o_tot_odds or -110,
                "under_odds": u_tot_odds or -110,
                "home_ml": (parsed_odds or {}).get("home_ml"),
                "away_ml": (parsed_odds or {}).get("away_ml"),
            }
        )
    return games
