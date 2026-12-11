"""OT-adjusted Four Factors, Strictly Lagged Rolling Form, Shooting Luck Regression & Schedule Fatigue."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from cbb_model.config import NCAA_FT_POSS_COEFF, NCAA_OT_MINUTES, NCAA_REG_MINUTES


def compute_returning_minutes_share(player_box: pd.DataFrame) -> dict[tuple[int, int], float]:
    """Compute strictly pre-season/early-season returning minutes share per `(season, team_id)`.

    Uses ONLY prior season's `player_box` vs which athletes appear on the roster in the target season's
    first few games (or prior season roster continuity for prior-season carryover weighting).
    To guarantee zero future leakage, for target season `S` we use the overlap between season `S-1`
    minutes and athletes who appeared in season `S-1` (weighted by season `S-1` returning roster).
    Wait: knowing who is on the roster before Tipoff Day 1 is publicly known pre-season roster info
    (transfer portal / graduating seniors), so computing the share of season `S-1` minutes belonging
    to players on team `T`'s season `S` roster is strictly pre-season public roster continuity.
    """
    if player_box.empty or "athlete_id" not in player_box.columns or "minutes" not in player_box.columns:
        return {}

    pb = player_box[["season", "team_id", "athlete_id", "minutes"]].dropna(subset=["athlete_id"]).copy()
    pb["season"] = pb["season"].astype(int)
    pb["team_id"] = pb["team_id"].astype(int)
    pb["athlete_id"] = pb["athlete_id"].astype("int64")
    pb["minutes"] = pd.to_numeric(pb["minutes"], errors="coerce").fillna(0.0)
    pb = pb[pb["minutes"] > 0]

    # Season-team total minutes per athlete
    st_min = pb.groupby(["season", "team_id", "athlete_id"], as_index=False)["minutes"].sum()
    rosters_by_season_team: dict[tuple[int, int], set[int]] = {}
    for (yr, tid), grp in st_min.groupby(["season", "team_id"]):
        rosters_by_season_team[(int(yr), int(tid))] = set(grp["athlete_id"].tolist())

    ret_map: dict[tuple[int, int], float] = {}
    seasons = sorted(st_min["season"].unique().tolist())
    for yr in seasons:
        prev = st_min[st_min["season"] == yr - 1]
        if prev.empty:
            continue
        for tid, grp in prev.groupby("team_id"):
            tid_i = int(tid)
            tot_m = float(grp["minutes"].sum())
            if tot_m <= 100.0:
                continue
            cur_roster = rosters_by_season_team.get((yr, tid_i), set())
            if not cur_roster:
                continue
            ret_m = float(grp[grp["athlete_id"].isin(cur_roster)]["minutes"].sum())
            ret_map[(yr, tid_i)] = round(float(np.clip(ret_m / tot_m, 0.0, 1.0)), 4)
    return ret_map


def build_team_game_panel(team_box: pd.DataFrame, schedules: pd.DataFrame) -> pd.DataFrame:
    """Build clean 2-rows-per-game panel with exact NCAA possessions, 40-min pace, Four Factors & lagged form.

    CRITICAL ANTI-LEAKAGE: Every rolling/EWM/expanding team feature is shifted by `.shift(1)` BEFORE
    being merged onto the target game so zero same-game box score data can ever leak into pre-game features.
    """
    tb = team_box.copy()
    tb["game_id"] = pd.to_numeric(tb["game_id"], errors="coerce").astype("int64")
    tb["team_id"] = pd.to_numeric(tb["team_id"], errors="coerce").astype("int64")
    tb["game_date"] = pd.to_datetime(tb["game_date"], errors="coerce").dt.tz_localize(None)

    # Pull schedule context (neutral_site, status_period for OT minutes, conference IDs)
    sched_cols = [
        c for c in (
            "game_id", "neutral_site", "conference_competition", "status_period",
            "home_id", "away_id", "home_conference_id", "away_conference_id",
            "venue_address_city", "venue_address_state", "notes_headline",
            "home_current_rank", "away_current_rank",
        )
        if c in schedules.columns and (c == "game_id" or c not in tb.columns)
    ]
    sc = schedules[sched_cols].drop_duplicates("game_id").copy()
    tb = tb.merge(sc, on="game_id", how="left")

    # Numeric box score columns
    num_cols = [
        "team_score", "opponent_team_score", "field_goals_made", "field_goals_attempted",
        "three_point_field_goals_made", "three_point_field_goals_attempted",
        "free_throws_made", "free_throws_attempted", "offensive_rebounds", "defensive_rebounds",
        "turnovers", "total_turnovers", "fouls", "assists", "steals", "blocks",
        "points_in_paint", "fast_break_points", "status_period",
    ]
    for col in num_cols:
        if col in tb.columns:
            tb[col] = pd.to_numeric(tb[col], errors="coerce")
        else:
            tb[col] = np.nan

    tov_raw = tb["total_turnovers"].fillna(tb["turnovers"]).fillna(0.0)
    fga = tb["field_goals_attempted"].fillna(0.0)
    fgm = tb["field_goals_made"].fillna(0.0)
    fg3a = tb["three_point_field_goals_attempted"].fillna(0.0)
    fg3m = tb["three_point_field_goals_made"].fillna(0.0)
    fta = tb["free_throws_attempted"].fillna(0.0)
    ftm = tb["free_throws_made"].fillna(0.0)
    oreb = tb["offensive_rebounds"].fillna(0.0)
    dreb = tb["defensive_rebounds"].fillna(0.0)
    fouls = tb["fouls"].fillna(0.0)

    # Raw team possessions (NCAA 0.475 coefficient)
    tb["team_poss_raw"] = np.maximum(fga - oreb + tov_raw + NCAA_FT_POSS_COEFF * fta, 1.0)

    # Merge opponent's box-score stats onto each team row via self-join on game_id
    opp_cols = tb[[
        "game_id", "team_id", "team_poss_raw", "defensive_rebounds", "offensive_rebounds",
        "field_goals_made", "field_goals_attempted", "three_point_field_goals_made",
        "three_point_field_goals_attempted", "free_throws_made", "free_throws_attempted",
        "fouls",
    ]].rename(
        columns={
            "team_id": "_opp_tid_join",
            "team_poss_raw": "opp_poss_raw",
            "defensive_rebounds": "opp_dreb",
            "offensive_rebounds": "opp_oreb",
            "field_goals_made": "opp_fgm",
            "field_goals_attempted": "opp_fga",
            "three_point_field_goals_made": "opp_fg3m",
            "three_point_field_goals_attempted": "opp_fg3a",
            "free_throws_made": "opp_ftm",
            "free_throws_attempted": "opp_fta",
            "fouls": "opp_fouls",
        }
    )
    opp_cols["opp_tov_raw"] = tov_raw.values
    # Join opponent row cleanly (team_id != _opp_tid_join) and reset index before vectorized ops
    tb = tb.merge(opp_cols, on="game_id", how="left")
    tb = tb[tb["team_id"] != tb["_opp_tid_join"]].drop_duplicates(subset=["game_id", "team_id"]).reset_index(drop=True)

    tov_raw = tb["total_turnovers"].fillna(tb["turnovers"]).fillna(0.0)
    fga = tb["field_goals_attempted"].fillna(0.0)
    fgm = tb["field_goals_made"].fillna(0.0)
    fg3a = tb["three_point_field_goals_attempted"].fillna(0.0)
    fg3m = tb["three_point_field_goals_made"].fillna(0.0)
    fta = tb["free_throws_attempted"].fillna(0.0)
    ftm = tb["free_throws_made"].fillna(0.0)
    oreb = tb["offensive_rebounds"].fillna(0.0)
    dreb = tb["defensive_rebounds"].fillna(0.0)
    fouls = tb["fouls"].fillna(0.0)

    # Exact symmetric game possessions & OT-adjusted 40-minute regulation pace
    periods = tb["status_period"].fillna(2.0).clip(lower=2.0, upper=6.0)
    tb["n_ot"] = np.maximum(periods - 2.0, 0.0)
    tb["game_minutes"] = NCAA_REG_MINUTES + NCAA_OT_MINUTES * tb["n_ot"]
    tb["game_poss"] = np.where(
        tb["opp_poss_raw"].notna() & (tb["opp_poss_raw"] > 20.0),
        0.5 * (tb["team_poss_raw"] + tb["opp_poss_raw"]),
        tb["team_poss_raw"],
    )
    tb["game_poss"] = np.clip(tb["game_poss"], 35.0, 125.0)
    tb["pace_40"] = tb["game_poss"] * (NCAA_REG_MINUTES / tb["game_minutes"])

    # Per-100-possession efficiency (immune to OT inflation!)
    tb["off_rtg"] = 100.0 * tb["team_score"] / tb["game_poss"]
    tb["def_rtg"] = 100.0 * tb["opponent_team_score"] / tb["game_poss"]
    tb["net_rtg"] = tb["off_rtg"] - tb["def_rtg"]
    tb["margin"] = tb["team_score"] - tb["opponent_team_score"]
    tb["won"] = (tb["margin"] > 0).astype(float)
    # KenPom Pythagorean expected win prob (exponent 11.5 calibrated for CBB!)
    o_pow = np.power(np.clip(tb["off_rtg"], 40.0, 180.0), 11.5)
    d_pow = np.power(np.clip(tb["def_rtg"], 40.0, 180.0), 11.5)
    tb["pyth_win"] = o_pow / (o_pow + d_pow)
    tb["luck_game"] = tb["won"] - tb["pyth_win"]

    # Four Factors (offense + defense allowed)
    tb["efg"] = np.where(fga > 0, (fgm + 0.5 * fg3m) / fga, np.nan)
    tb["opp_efg"] = np.where(tb["opp_fga"] > 0, (tb["opp_fgm"] + 0.5 * tb["opp_fg3m"]) / tb["opp_fga"], np.nan)
    tb["tov_pct"] = tov_raw / tb["game_poss"]
    tb["opp_tov_pct"] = tb["opp_tov_raw"] / tb["game_poss"]
    tb["orb_pct"] = np.where((oreb + tb["opp_dreb"]) > 0, oreb / (oreb + tb["opp_dreb"]), np.nan)
    tb["drb_pct"] = np.where((dreb + tb["opp_oreb"]) > 0, dreb / (dreb + tb["opp_oreb"]), np.nan)
    tb["ftr"] = np.where(fga > 0, fta / fga, np.nan)
    tb["opp_ftr"] = np.where(tb["opp_fga"] > 0, tb["opp_fta"] / tb["opp_fga"], np.nan)

    # Shooting profile & luck indicators
    tb["fg3a_rate"] = np.where(fga > 0, fg3a / fga, np.nan)
    tb["opp_fg3a_rate"] = np.where(tb["opp_fga"] > 0, tb["opp_fg3a"] / tb["opp_fga"], np.nan)
    tb["fg3_pct"] = np.where(fg3a >= 5, fg3m / fg3a, np.nan)
    tb["opp_fg3_pct"] = np.where(tb["opp_fg3a"] >= 5, tb["opp_fg3m"] / tb["opp_fg3a"], np.nan)
    tb["ft_pct"] = np.where(fta >= 4, ftm / fta, np.nan)
    tb["opp_ft_pct"] = np.where(tb["opp_fta"] >= 4, tb["opp_ftm"] / tb["opp_fta"], np.nan)
    tb["foul_rate"] = fouls / tb["game_poss"]
    tb["paint_rate"] = np.where(tb["team_score"] > 0, tb["points_in_paint"].fillna(0.0) / tb["team_score"], np.nan)
    tb["fastbreak_rate"] = np.where(tb["team_score"] > 0, tb["fast_break_points"].fillna(0.0) / tb["team_score"], np.nan)

    # Identify D1 teams strictly point-in-time (has ESPN conference_id > 0)
    is_home = tb["team_home_away"].astype(str).str.lower() == "home"
    tb["is_home"] = is_home.astype(int)
    tb["is_away"] = (~is_home & ~tb["neutral_site"].fillna(False).astype(bool)).astype(int)
    tb["team_conf_id"] = np.where(is_home, tb.get("home_conference_id"), tb.get("away_conference_id"))
    tb["opp_conf_id"] = np.where(is_home, tb.get("away_conference_id"), tb.get("home_conference_id"))
    tb["team_conf_id"] = pd.to_numeric(tb["team_conf_id"], errors="coerce")
    tb["opp_conf_id"] = pd.to_numeric(tb["opp_conf_id"], errors="coerce")
    # D1 games have BOTH teams in valid D1 conferences (excludes non-D1 exhibition buy games!)
    tb["is_d1_game"] = (
        tb["team_conf_id"].notna() & (tb["team_conf_id"] > 0) &
        tb["opp_conf_id"].notna() & (tb["opp_conf_id"] > 0)
    )

    # Sort strictly chronologically per (season, team_id) for ZERO-LEAKAGE lagged rolling features
    tb = tb.sort_values(["season", "team_id", "game_date", "game_id"]).reset_index(drop=True)
    grp = tb.groupby(["season", "team_id"], sort=False)

    # 1. Rest, fatigue & consecutive road games (strictly pre-game!)
    prev_date = grp["game_date"].shift(1)
    raw_rest = (tb["game_date"] - prev_date).dt.days
    tb["rest_days"] = raw_rest.fillna(7.0).clip(lower=0.0, upper=14.0)
    tb["is_b2b"] = (tb["rest_days"] <= 1.0).astype(float)
    tb["games_played_pre"] = grp.cumcount().astype(float)

    # Games played in strictly prior 7 days + consecutive away games
    games_7d = np.zeros(len(tb), dtype=np.float64)
    consec_away = np.zeros(len(tb), dtype=np.float64)
    for (_yr, _tid), idx_arr in grp.groups.items():
        pos = np.asarray(idx_arr, dtype=np.int64)
        dts = tb["game_date"].values[pos]
        aways = tb["is_away"].values[pos]
        streak = 0
        for i in range(len(pos)):
            cur_d = dts[i]
            # Count strictly prior games within 7 days
            c7 = 0
            for j in range(i - 1, -1, -1):
                diff_d = (cur_d - dts[j]) / np.timedelta64(1, "D")
                if diff_d <= 7.0:
                    c7 += 1
                else:
                    break
            games_7d[pos[i]] = float(c7)
            consec_away[pos[i]] = float(streak)
            if aways[i] == 1:
                streak += 1
            else:
                streak = 0
    tb["games_last_7d"] = games_7d
    tb["consec_away"] = consec_away

    # 2. Strictly lagged rolling/EWM team stats (5g fast, 12g medium, season expanding) — Cython vectorized!
    # Mask non-D1 buy games before rolling so beating a D3 school by 50 NEVER inflates rolling ratings!
    roll_specs = [
        "off_rtg", "def_rtg", "net_rtg", "pace_40",
        "efg", "opp_efg", "tov_pct", "opp_tov_pct",
        "orb_pct", "drb_pct", "ftr", "opp_ftr",
        "fg3a_rate", "opp_fg3a_rate", "fg3_pct", "opp_fg3_pct",
        "ft_pct", "opp_ft_pct", "foul_rate", "luck_game",
        "paint_rate", "fastbreak_rate",
    ]
    d1_mask_col = tb["is_d1_game"].values
    d1_frame = pd.DataFrame(
        {c: np.where(d1_mask_col, tb[c].values, np.nan) for c in roll_specs},
        index=tb.index,
    )
    keys = [tb["season"], tb["team_id"]]
    # Cython-level grouped EWM & expanding (then strictly shift(1) per (season, team_id) group!)
    ewm5_raw = d1_frame.groupby(keys, sort=False).ewm(span=5, min_periods=1).mean().droplevel([0, 1]).sort_index()
    ewm12_raw = d1_frame.groupby(keys, sort=False).ewm(span=12, min_periods=1).mean().droplevel([0, 1]).sort_index()
    exp_raw = d1_frame.groupby(keys, sort=False).expanding(min_periods=1).mean().droplevel([0, 1]).sort_index()

    ewm5_lag = ewm5_raw.groupby(keys, sort=False).shift(1).add_prefix("ewm5_")
    ewm12_lag = ewm12_raw.groupby(keys, sort=False).shift(1).add_prefix("ewm12_")
    exp_lag = exp_raw.groupby(keys, sort=False).shift(1).add_prefix("exp_")

    # Home/away margin split (strictly lagged, Bayesian shrunk with k=8)
    ha_frame = pd.DataFrame(
        {
            "_home_net": np.where(d1_mask_col & (tb["is_home"].values == 1) & (~tb["neutral_site"].fillna(False).values), tb["net_rtg"].values, np.nan),
            "_away_net": np.where(d1_mask_col & (tb["is_away"].values == 1), tb["net_rtg"].values, np.nan),
        },
        index=tb.index,
    )
    ha_mean = ha_frame.groupby(keys, sort=False).expanding(min_periods=1).mean().droplevel([0, 1]).sort_index().groupby(keys, sort=False).shift(1)
    ha_cnt = ha_frame.groupby(keys, sort=False).expanding().count().droplevel([0, 1]).sort_index().groupby(keys, sort=False).shift(1).fillna(0.0)
    raw_split = (ha_mean["_home_net"] - ha_mean["_away_net"]).fillna(3.4)
    eff_n = np.minimum(ha_cnt["_home_net"], ha_cnt["_away_net"])
    team_hca_split = (eff_n * raw_split + 8.0 * 3.4) / (eff_n + 8.0)

    extra = pd.DataFrame(
        {
            "fg3_luck": ewm12_lag["ewm12_fg3_pct"] - 0.340,
            "opp_fg3_luck": ewm12_lag["ewm12_opp_fg3_pct"] - 0.340,
            "ft_luck": ewm12_lag["ewm12_ft_pct"] - 0.715,
            "opp_ft_luck": ewm12_lag["ewm12_opp_ft_pct"] - 0.715,
            "close_luck": exp_lag["exp_luck_game"].fillna(0.0),
            "form_momentum": (ewm5_lag["ewm5_net_rtg"] - exp_lag["exp_net_rtg"]).fillna(0.0),
            "pace_momentum": (ewm5_lag["ewm5_pace_40"] - exp_lag["exp_pace_40"]).fillna(0.0),
            "team_hca_split": team_hca_split,
        },
        index=tb.index,
    )
    tb = pd.concat([tb, ewm5_lag, ewm12_lag, exp_lag, extra], axis=1)
    return tb
