"""Strictly Zero-Leakage Transfer-Portal & Returning-Roster Player Impact Engine.

Uses ONLY:
  1. Prior season `S - 1` player box scores (to rate every returning & transferring player's
     prior-season opponent-adjusted per-40 impact `prior_player_val`).
  2. Current season `S` player appearances STRICTLY BEFORE `game_date` (`.shift(1)` lagged!)
     to identify each team's active rotation, incoming transfers, and roster continuity.

ZERO full-season lookahead — every single feature at `(season=S, game_date=d)` is 100%
computable before tipoff on date `d`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def compute_strict_portal_roster_features(
    player_box: pd.DataFrame,
    team_end_em_by_season: dict[tuple[int, int], float] | None = None,
) -> tuple[pd.DataFrame, dict[int, dict[str, float]]]:
    """Compute strictly lagged team-game transfer-portal & returning-roster features.

    Returns:
      - `team_game_df`: DataFrame indexed by `(game_id, team_id)` with strictly pre-game columns:
          `roster_prior_val`, `transfer_in_val`, `transfer_min_share`,
          `returning_min_share_pre`, `retained_prior_val_pct`
      - `latest_team_portal`: `{team_id: {...}}` post-last-game snapshot for live slate prediction.
    """
    cols_needed = [
        "game_id", "season", "game_date", "team_id", "athlete_id",
        "minutes", "points", "rebounds", "assists", "steals", "blocks",
        "turnovers", "field_goals_made", "field_goals_attempted",
        "free_throws_made", "free_throws_attempted",
    ]
    avail = [c for c in cols_needed if c in player_box.columns]
    pb = player_box[avail].copy()
    pb["game_id"] = pd.to_numeric(pb["game_id"], errors="coerce")
    pb["season"] = pd.to_numeric(pb["season"], errors="coerce")
    pb["team_id"] = pd.to_numeric(pb["team_id"], errors="coerce")
    pb["athlete_id"] = pd.to_numeric(pb["athlete_id"], errors="coerce")
    pb["minutes"] = pd.to_numeric(pb["minutes"], errors="coerce").fillna(0.0)
    pb = pb.dropna(subset=["game_id", "season", "team_id", "athlete_id"]).copy()
    pb = pb[pb["minutes"] > 0.0].copy()
    pb["game_id"] = pb["game_id"].astype("int64")
    pb["season"] = pb["season"].astype("int64")
    pb["team_id"] = pb["team_id"].astype("int64")
    pb["athlete_id"] = pb["athlete_id"].astype("int64")
    pb["game_date"] = pd.to_datetime(pb["game_date"])

    # Compute simple Hollinger GameScore per 40 min as player-level productivity proxy
    for c in ("points", "rebounds", "assists", "steals", "blocks", "turnovers",
              "field_goals_made", "field_goals_attempted", "free_throws_made", "free_throws_attempted"):
        if c not in pb.columns:
            pb[c] = 0.0
        else:
            pb[c] = pd.to_numeric(pb[c], errors="coerce").fillna(0.0)

    pb["gmsc"] = (
        pb["points"]
        + 0.4 * pb["field_goals_made"]
        - 0.7 * pb["field_goals_attempted"]
        - 0.4 * (pb["free_throws_attempted"] - pb["free_throws_made"])
        + 0.5 * pb["rebounds"]
        + 0.7 * pb["assists"]
        + 1.0 * pb["steals"]
        + 0.7 * pb["blocks"]
        - 1.0 * pb["turnovers"]
    )

    # 1. Aggregate prior-season player value strictly within each completed season S-1
    p_season = (
        pb.groupby(["season", "athlete_id", "team_id"], as_index=False)
        .agg(tot_min=("minutes", "sum"), tot_gmsc=("gmsc", "sum"))
    )
    # Keep each athlete's primary team per season (highest minutes)
    p_season = p_season.sort_values("tot_min", ascending=False).drop_duplicates(["season", "athlete_id"])
    # Bayesian-shrunk per-40 GameScore adjusted for prior team strength (if supplied)
    raw_per40 = (p_season["tot_gmsc"] / p_season["tot_min"].clip(lower=1.0)) * 40.0
    # Shrink low-minute players toward D1 replacement baseline (6.5 per 40)
    shrunk_per40 = (p_season["tot_min"] * raw_per40 + 180.0 * 6.5) / (p_season["tot_min"] + 180.0)
    if team_end_em_by_season:
        tm_em = [
            float(team_end_em_by_season.get((int(s), int(t)), 0.0))
            for s, t in zip(p_season["season"].values, p_season["team_id"].values)
        ]
        # Competition-level adjustment: playing well on a +20 AdjEM team translates much higher than on a -15 team
        p_season["prior_val"] = shrunk_per40 + 0.18 * np.array(tm_em, dtype=float)
    else:
        p_season["prior_val"] = shrunk_per40

    # Prior season total team value (denominator for how much of prior roster was retained)
    p_season["min_x_val"] = p_season["tot_min"] * np.maximum(p_season["prior_val"], 1.0)
    team_prior_total = (
        p_season.groupby(["season", "team_id"], as_index=False)
        .agg(prev_team_min=("tot_min", "sum"), prev_team_val_mass=("min_x_val", "sum"))
    )
    prev_team_map: dict[tuple[int, int], tuple[float, float]] = {
        (int(r.season) + 1, int(r.team_id)): (float(r.prev_team_min), float(r.prev_team_val_mass))
        for r in team_prior_total.itertuples(index=False)
    }

    # Shift player prior stats forward by +1 season so season S ONLY sees season S-1 stats!
    prev_p = p_season[["season", "athlete_id", "team_id", "tot_min", "prior_val", "min_x_val"]].copy()
    prev_p["season"] = prev_p["season"] + 1
    prev_p = prev_p.rename(columns={
        "team_id": "prev_team_id",
        "tot_min": "prev_min",
        "prior_val": "prev_val",
        "min_x_val": "prev_val_mass",
    })

    # 2. Merge strictly prior-season player ratings onto current-season appearances
    cur = pb[["season", "game_date", "game_id", "team_id", "athlete_id", "minutes"]].merge(
        prev_p, on=["season", "athlete_id"], how="left"
    )
    # Classify each player-appearance strictly using season S-1 info:
    #   is_ret: played for SAME team in S-1
    #   is_xfer: played for DIFFERENT D1 team in S-1 (transfer portal!)
    #   freshman/juco/d2: prev_val missing -> conservative replacement baseline 6.5
    cur["is_ret"] = (cur["prev_team_id"].notna() & (cur["prev_team_id"] == cur["team_id"])).astype(float)
    cur["is_xfer"] = (cur["prev_team_id"].notna() & (cur["prev_team_id"] != cur["team_id"])).astype(float)
    cur["eff_prev_val"] = cur["prev_val"].fillna(6.5)

    # Collapse to per-(season, game_date, game_id, team_id) game totals FIRST, then strictly shift(1) expanding!
    cur["w_val"] = cur["minutes"] * cur["eff_prev_val"]
    cur["w_ret_min"] = cur["minutes"] * cur["is_ret"]
    cur["w_xfer_min"] = cur["minutes"] * cur["is_xfer"]
    cur["w_xfer_val"] = cur["minutes"] * cur["is_xfer"] * cur["eff_prev_val"]

    tg = (
        cur.groupby(["season", "team_id", "game_date", "game_id"], as_index=False)
        .agg(
            g_min=("minutes", "sum"),
            g_w_val=("w_val", "sum"),
            g_ret_min=("w_ret_min", "sum"),
            g_xfer_min=("w_xfer_min", "sum"),
            g_xfer_val=("w_xfer_val", "sum"),
        )
        .sort_values(["season", "team_id", "game_date", "game_id"])
        .reset_index(drop=True)
    )

    # Strictly cumulative BEFORE current game (shift(1) per (season, team_id)) -> ZERO same-game leakage!
    grp = tg.groupby(["season", "team_id"], sort=False)
    for col in ("g_min", "g_w_val", "g_ret_min", "g_xfer_min", "g_xfer_val"):
        tg[f"cum_{col}"] = grp[col].cumsum() - tg[col]

    # Wait: if a team played 0 prior games this season (Game 1), cum_g_min == 0 -> NaN (neutral prior)
    denom = tg["cum_g_min"].replace(0.0, np.nan)
    tg["roster_prior_val"] = tg["cum_g_w_val"] / denom
    tg["returning_min_share_pre"] = tg["cum_g_ret_min"] / denom
    tg["transfer_min_share"] = tg["cum_g_xfer_min"] / denom
    tg["transfer_in_val"] = (tg["cum_g_xfer_val"] / tg["cum_g_xfer_min"].replace(0.0, np.nan)).fillna(6.5)

    # Latest post-last-game state for live slate prediction (uses full cumulative including last completed game!)
    max_s = int(tg["season"].max()) if not tg.empty else 2027
    latest: dict[int, dict[str, float]] = {}
    sub_max = tg[tg["season"] == max_s]
    for tid, g_df in sub_max.groupby("team_id", sort=False):
        tot_m = float(g_df["g_min"].sum())
        if tot_m <= 0:
            continue
        x_m = float(g_df["g_xfer_min"].sum())
        latest[int(tid)] = {
            "roster_prior_val": float(g_df["g_w_val"].sum() / tot_m),
            "returning_min_share_pre": float(g_df["g_ret_min"].sum() / tot_m),
            "transfer_min_share": float(x_m / tot_m),
            "transfer_in_val": float(g_df["g_xfer_val"].sum() / x_m) if x_m > 0 else 6.5,
        }

    keep_cols = [
        "game_id", "team_id",
        "roster_prior_val", "returning_min_share_pre", "transfer_min_share", "transfer_in_val",
    ]
    return tg[keep_cols].copy(), latest
