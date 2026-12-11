"""Cached SportsDataverse NCAA Men's Basketball data loader (schedules, team & player box scores)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pandas as pd
import requests

from cbb_model.config import (
    CURRENT_SEASON,
    DEFAULT_SEASONS,
    RAW_DIR,
    SDV_PLAYER_BOX_URL,
    SDV_SCHEDULE_URL,
    SDV_TEAM_BOX_URL,
)


def _download_parquet_cached(
    url: str,
    dest: Path,
    *,
    force_refresh: bool = False,
    timeout: int = 45,
) -> pd.DataFrame:
    if dest.exists() and dest.stat().st_size > 100 and not force_refresh:
        return pd.read_parquet(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    tmp = dest.with_suffix(".parquet.tmp")
    tmp.write_bytes(resp.content)
    tmp.replace(dest)
    return pd.read_parquet(dest)


def load_schedules(
    seasons: Iterable[int] = DEFAULT_SEASONS,
    *,
    refresh_current: bool = False,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Load & cache Men's CBB schedules across seasons (deduped by game_id)."""
    frames: list[pd.DataFrame] = []
    for yr in sorted({int(s) for s in seasons}):
        dest = RAW_DIR / f"mbb_schedule_{yr}.parquet"
        refresh = force_refresh or (refresh_current and yr >= CURRENT_SEASON)
        try:
            df = _download_parquet_cached(SDV_SCHEDULE_URL.format(season=yr), dest, force_refresh=refresh)
            df["season"] = yr
            frames.append(df)
        except Exception as exc:
            print(f"[loader] Warning: failed to load schedule {yr}: {exc}", flush=True)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    if "game_id" in out.columns:
        out["game_id"] = pd.to_numeric(out["game_id"], errors="coerce")
        out = out.dropna(subset=["game_id"]).copy()
        out["game_id"] = out["game_id"].astype("int64")
        out = out.drop_duplicates(subset=["game_id"], keep="last")
    if "game_date" in out.columns:
        out["game_date"] = pd.to_datetime(out["game_date"], errors="coerce").dt.tz_localize(None)
    return out.reset_index(drop=True)


def load_team_boxscores(
    seasons: Iterable[int] = DEFAULT_SEASONS,
    *,
    refresh_current: bool = False,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Load & cache Men's CBB team box scores (2 rows per game) across seasons."""
    frames: list[pd.DataFrame] = []
    for yr in sorted({int(s) for s in seasons}):
        dest = RAW_DIR / f"team_box_{yr}.parquet"
        refresh = force_refresh or (refresh_current and yr >= CURRENT_SEASON)
        try:
            df = _download_parquet_cached(SDV_TEAM_BOX_URL.format(season=yr), dest, force_refresh=refresh)
            df["season"] = yr
            frames.append(df)
        except Exception as exc:
            print(f"[loader] Warning: failed to load team_box {yr}: {exc}", flush=True)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    out["game_id"] = pd.to_numeric(out["game_id"], errors="coerce")
    out["team_id"] = pd.to_numeric(out["team_id"], errors="coerce")
    out = out.dropna(subset=["game_id", "team_id"]).copy()
    out["game_id"] = out["game_id"].astype("int64")
    out["team_id"] = out["team_id"].astype("int64")
    if "opponent_team_id" in out.columns:
        out["opponent_team_id"] = pd.to_numeric(out["opponent_team_id"], errors="coerce").fillna(-1).astype("int64")
    out["game_date"] = pd.to_datetime(out["game_date"], errors="coerce").dt.tz_localize(None)
    out = out.drop_duplicates(subset=["game_id", "team_id"], keep="last")
    return out.reset_index(drop=True)


def load_player_boxscores(
    seasons: Iterable[int] = DEFAULT_SEASONS,
    *,
    refresh_current: bool = False,
    force_refresh: bool = False,
    columns: list[str] | None = None,
) -> pd.DataFrame:
    """Load & cache Men's CBB player box scores (lightweight column subset for roster continuity)."""
    keep_cols = columns or [
        "game_id",
        "season",
        "game_date",
        "athlete_id",
        "team_id",
        "minutes",
        "points",
        "starter",
        "did_not_play",
    ]
    frames: list[pd.DataFrame] = []
    for yr in sorted({int(s) for s in seasons}):
        dest = RAW_DIR / f"player_box_{yr}.parquet"
        refresh = force_refresh or (refresh_current and yr >= CURRENT_SEASON)
        try:
            if dest.exists() and dest.stat().st_size > 100 and not refresh:
                df = pd.read_parquet(dest)
            else:
                df = _download_parquet_cached(SDV_PLAYER_BOX_URL.format(season=yr), dest, force_refresh=refresh)
            present = [c for c in keep_cols if c in df.columns]
            sub = df[present].copy()
            sub["season"] = yr
            frames.append(sub)
        except Exception as exc:
            print(f"[loader] Warning: failed to load player_box {yr}: {exc}", flush=True)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    out["game_id"] = pd.to_numeric(out["game_id"], errors="coerce")
    out["team_id"] = pd.to_numeric(out["team_id"], errors="coerce")
    if "athlete_id" in out.columns:
        out["athlete_id"] = pd.to_numeric(out["athlete_id"], errors="coerce")
    out = out.dropna(subset=["game_id", "team_id"]).copy()
    out["game_id"] = out["game_id"].astype("int64")
    out["team_id"] = out["team_id"].astype("int64")
    if "minutes" in out.columns:
        out["minutes"] = pd.to_numeric(out["minutes"], errors="coerce").fillna(0.0)
    if "points" in out.columns:
        out["points"] = pd.to_numeric(out["points"], errors="coerce").fillna(0.0)
    out["game_date"] = pd.to_datetime(out["game_date"], errors="coerce").dt.tz_localize(None)
    return out.reset_index(drop=True)
