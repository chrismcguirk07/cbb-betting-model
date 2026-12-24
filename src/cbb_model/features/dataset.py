"""Master Leakage-Free Game Modeling Dataset Builder & Live Team Feature Store."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from cbb_model.data.venues import conference_tier, venue_elevation_ft
from cbb_model.features.efficiency import build_team_game_panel, compute_returning_minutes_share
from cbb_model.features.ratings import SeasonRatingState, compute_walkforward_opponent_adjusted_ratings


@dataclass
class CBBFeatureBundle:
    """Master historical game modeling table + latest state for live slate feature generation."""

    games_df: pd.DataFrame
    rating_state: SeasonRatingState | None
    latest_team_stats: dict[int, dict[str, Any]]
    team_home_altitude: dict[int, float]
    returning_share_map: dict[tuple[int, int], float]


def _extract_latest_team_stats(panel: pd.DataFrame, target_season: int) -> dict[int, dict[str, Any]]:
    """Compute each D1 team's strictly post-last-game state for scoring TODAY's upcoming games."""
    sub = panel[panel["season"] == int(target_season)].sort_values(["team_id", "game_date", "game_id"])
    if sub.empty:
        return {}

    latest: dict[int, dict[str, Any]] = {}
    roll_cols = [
        "off_rtg", "def_rtg", "net_rtg", "pace_40",
        "efg", "opp_efg", "tov_pct", "opp_tov_pct",
        "orb_pct", "drb_pct", "ftr", "opp_ftr",
        "fg3a_rate", "opp_fg3a_rate", "fg3_pct", "opp_fg3_pct",
        "ft_pct", "opp_ft_pct", "foul_rate", "luck_game",
        "paint_rate", "fastbreak_rate",
    ]
    for tid, grp in sub.groupby("team_id", sort=False):
        tid_i = int(tid)
        d1_grp = grp[grp["is_d1_game"]]
        rec: dict[str, Any] = {
            "team_id": tid_i,
            "team_name": str(grp["team_display_name"].iloc[-1]) if "team_display_name" in grp.columns else "",
            "team_abbr": str(grp["team_abbreviation"].iloc[-1]) if "team_abbreviation" in grp.columns else "",
            "conf_id": int(grp["team_conf_id"].dropna().iloc[-1]) if grp["team_conf_id"].notna().any() else None,
            "last_game_date": grp["game_date"].iloc[-1],
            "all_game_dates": grp["game_date"].tolist(),
            "games_played": float(len(grp)),
            "d1_games_played": float(len(d1_grp)),
        }
        # Consecutive away streak heading into next game
        streak = 0
        for aw in reversed(grp["is_away"].tolist()):
            if int(aw) == 1:
                streak += 1
            else:
                break
        rec["consec_away"] = float(streak)

        for col in roll_cols:
            s = grp[col].where(grp["is_d1_game"].fillna(False), np.nan)
            rec[f"ewm5_{col}"] = float(s.ewm(span=5, min_periods=1).mean().iloc[-1]) if s.notna().any() else np.nan
            rec[f"ewm12_{col}"] = float(s.ewm(span=12, min_periods=1).mean().iloc[-1]) if s.notna().any() else np.nan
            rec[f"exp_{col}"] = float(s.mean()) if s.notna().any() else np.nan

        rec["fg3_luck"] = (rec["ewm12_fg3_pct"] - 0.340) if np.isfinite(rec.get("ewm12_fg3_pct", np.nan)) else 0.0
        rec["opp_fg3_luck"] = (rec["ewm12_opp_fg3_pct"] - 0.340) if np.isfinite(rec.get("ewm12_opp_fg3_pct", np.nan)) else 0.0
        rec["ft_luck"] = (rec["ewm12_ft_pct"] - 0.715) if np.isfinite(rec.get("ewm12_ft_pct", np.nan)) else 0.0
        rec["opp_ft_luck"] = (rec["ewm12_opp_ft_pct"] - 0.715) if np.isfinite(rec.get("ewm12_opp_ft_pct", np.nan)) else 0.0
        _cl = rec.get("exp_luck_game", 0.0)
        rec["close_luck"] = float(_cl) if (_cl is not None and np.isfinite(_cl)) else 0.0
        e5n = rec.get("ewm5_net_rtg", np.nan)
        exn = rec.get("exp_net_rtg", np.nan)
        rec["form_momentum"] = float(e5n - exn) if (np.isfinite(e5n) and np.isfinite(exn)) else 0.0
        e5p = rec.get("ewm5_pace_40", np.nan)
        exp_p = rec.get("exp_pace_40", np.nan)
        rec["pace_momentum"] = float(e5p - exp_p) if (np.isfinite(e5p) and np.isfinite(exp_p)) else 0.0

        # Home/away split
        hm = d1_grp[(d1_grp["is_home"] == 1) & (~d1_grp["neutral_site"].fillna(False))]["net_rtg"].dropna()
        aw = d1_grp[d1_grp["is_away"] == 1]["net_rtg"].dropna()
        eff_n = float(min(len(hm), len(aw)))
        raw_split = float(hm.mean() - aw.mean()) if (len(hm) > 0 and len(aw) > 0) else 3.4
        rec["team_hca_split"] = (eff_n * raw_split + 8.0 * 3.4) / (eff_n + 8.0)
        latest[tid_i] = rec
    return latest


def build_modeling_dataset(
    schedules: pd.DataFrame,
    team_box: pd.DataFrame,
    odds_df: pd.DataFrame | None = None,
    player_box: pd.DataFrame | None = None,
) -> CBBFeatureBundle:
    """Build complete strictly pre-game historical modeling frame + live team feature bundle."""
    # Zero-leakage default: do NOT peek at full-season future player_box rosters!
    ret_map: dict[tuple[int, int], float] = {}
    panel = build_team_game_panel(team_box, schedules)

    # Split into home & away rows per game_id
    home_rows = panel[panel["is_home"] == 1].copy()
    away_rows = panel[panel["is_home"] == 0].copy()

    # Keep only valid 2-sided games
    shared_gids = set(home_rows["game_id"]).intersection(set(away_rows["game_id"]))
    home_rows = home_rows[home_rows["game_id"].isin(shared_gids)].drop_duplicates("game_id")
    away_rows = away_rows[away_rows["game_id"].isin(shared_gids)].drop_duplicates("game_id")

    # Build base game-level frame for point-in-time Ridge ratings solver
    base_h = home_rows[[
        "game_id", "season", "season_type", "game_date", "team_id", "team_abbreviation",
        "team_display_name", "team_score", "off_rtg", "def_rtg", "pace_40", "n_ot",
        "efg", "tov_pct", "orb_pct", "neutral_site", "conference_competition",
        "team_conf_id", "is_d1_game", "venue_address_city", "venue_address_state",
        "notes_headline",
    ]].rename(
        columns={
            "team_id": "home_team_id",
            "team_abbreviation": "home_abbr",
            "team_display_name": "home_name",
            "team_score": "home_score",
            "off_rtg": "home_off_rtg",
            "def_rtg": "home_def_rtg",
            "efg": "home_efg",
            "tov_pct": "home_tov_pct",
            "orb_pct": "home_orb_pct",
            "team_conf_id": "home_conf_id",
        }
    )
    base_a = away_rows[[
        "game_id", "team_id", "team_abbreviation", "team_display_name", "team_score",
        "off_rtg", "def_rtg", "efg", "tov_pct", "orb_pct", "team_conf_id",
    ]].rename(
        columns={
            "team_id": "away_team_id",
            "team_abbreviation": "away_abbr",
            "team_display_name": "away_name",
            "team_score": "away_score",
            "off_rtg": "away_off_rtg",
            "def_rtg": "away_def_rtg",
            "efg": "away_efg",
            "tov_pct": "away_tov_pct",
            "orb_pct": "away_orb_pct",
            "team_conf_id": "away_conf_id",
        }
    )
    games = base_h.merge(base_a, on="game_id", how="inner")
    games["actual_margin"] = games["home_score"] - games["away_score"]
    games["actual_total"] = games["home_score"] + games["away_score"]
    games["neutral_site"] = games["neutral_site"].fillna(False).astype(bool)
    games["conference_game"] = games["conference_competition"].fillna(False).astype(bool)
    games["is_tournament"] = (
        (pd.to_numeric(games["season_type"], errors="coerce").fillna(2) == 3)
        | games["notes_headline"].fillna("").astype(str).str.contains("tournament|championship|nit|classic|invitational", case=False, regex=True)
    ).astype(float)

    # Compute venue altitude & team home altitude map (purely geographic!)
    games["venue_altitude_ft"] = [
        venue_elevation_ft(c, s)
        for c, s in zip(games["venue_address_city"].values, games["venue_address_state"].values)
    ]
    non_neutral_home = games[~games["neutral_site"]]
    team_home_alt: dict[int, float] = (
        non_neutral_home.groupby("home_team_id")["venue_altitude_ft"].median().to_dict()
        if not non_neutral_home.empty else {}
    )
    games["away_home_alt_ft"] = games["away_team_id"].map(team_home_alt).fillna(0.0)
    games["altitude_edge_kft"] = np.where(
        games["neutral_site"],
        0.0,
        np.maximum(games["venue_altitude_ft"] - games["away_home_alt_ft"], 0.0) / 1000.0,
    )
    games["is_high_altitude"] = (games["venue_altitude_ft"] >= 4000.0).astype(float)

    # Conference tiers
    games["home_conf_tier"] = games["home_conf_id"].map(conference_tier).astype(float)
    games["away_conf_tier"] = games["away_conf_id"].map(conference_tier).astype(float)
    games["is_high_major_game"] = ((games["home_conf_tier"] == 1) & (games["away_conf_tier"] == 1)).astype(float)
    games["is_mid_major_game"] = ((games["home_conf_tier"] >= 2) & (games["away_conf_tier"] >= 2)).astype(float)
    games["conf_tier_diff"] = games["away_conf_tier"] - games["home_conf_tier"]  # positive = home in stronger conf

    # Season day index (days since Nov 1 of season-1)
    season_start = pd.to_datetime((games["season"] - 1).astype(str) + "-11-01")
    games["season_day"] = (games["game_date"] - season_start).dt.days.clip(lower=0, upper=180).astype(float)
    games["is_early_season"] = (games["season_day"] <= 45).astype(float)
    games["is_march"] = (games["game_date"].dt.month == 3).astype(float)

    # Neutral constant placeholders (removed full-season player_box lookahead)
    games["home_ret_share"] = 0.45
    games["away_ret_share"] = 0.45
    games["diff_ret_share"] = 0.0
    games["sum_ret_share"] = 0.90

    # 1. Compute strictly point-in-time opponent-adjusted Ridge ratings (KenPom/Torvik clone!)
    ratings_df, latest_rating_state = compute_walkforward_opponent_adjusted_ratings(
        games,
        returning_share_map=ret_map,
    )
    games = games.merge(ratings_df, on="game_id", how="left")

    # 2. Merge strictly lagged team-level rolling features (home & away)
    lag_cols = [
        "rest_days", "is_b2b", "games_played_pre", "games_last_7d", "consec_away",
        "ewm5_off_rtg", "ewm5_def_rtg", "ewm5_net_rtg", "ewm5_pace_40",
        "ewm12_off_rtg", "ewm12_def_rtg", "ewm12_net_rtg", "ewm12_pace_40",
        "ewm12_efg", "ewm12_opp_efg", "ewm12_tov_pct", "ewm12_opp_tov_pct",
        "ewm12_orb_pct", "ewm12_drb_pct", "ewm12_ftr", "ewm12_opp_ftr",
        "ewm12_fg3a_rate", "ewm12_opp_fg3a_rate", "ewm12_foul_rate",
        "ewm12_paint_rate", "ewm12_fastbreak_rate",
        "fg3_luck", "opp_fg3_luck", "ft_luck", "opp_ft_luck",
        "close_luck", "form_momentum", "pace_momentum", "team_hca_split",
    ]
    h_lag = home_rows[["game_id"] + lag_cols].rename(columns={c: f"h_{c}" for c in lag_cols})
    a_lag = away_rows[["game_id"] + lag_cols].rename(columns={c: f"a_{c}" for c in lag_cols})
    games = games.merge(h_lag, on="game_id", how="left").merge(a_lag, on="game_id", how="left")

    # 3. Derived matchup differentials (for Spreads) & sums/interactions (for Totals)
    games["is_home_court"] = (~games["neutral_site"]).astype(float)
    games["hca_expected_pts"] = games["is_home_court"] * (
        0.75 * games["solved_hca_eff"].fillna(3.4) * (games["kp_proj_pace"].fillna(68.0) / 100.0)
        + 0.25 * games["h_team_hca_split"].fillna(3.4)
    )
    games["diff_ewm5_net"] = games["h_ewm5_net_rtg"] - games["a_ewm5_net_rtg"]
    games["diff_ewm12_net"] = games["h_ewm12_net_rtg"] - games["a_ewm12_net_rtg"]
    games["diff_ewm12_efg"] = (games["h_ewm12_efg"] - games["h_ewm12_opp_efg"]) - (games["a_ewm12_efg"] - games["a_ewm12_opp_efg"])
    games["diff_ewm12_tov"] = (games["h_ewm12_opp_tov_pct"] - games["h_ewm12_tov_pct"]) - (games["a_ewm12_opp_tov_pct"] - games["a_ewm12_tov_pct"])
    games["diff_ewm12_orb"] = games["h_ewm12_orb_pct"] - games["a_ewm12_orb_pct"]
    games["diff_ewm12_ftr"] = (games["h_ewm12_ftr"] - games["h_ewm12_opp_ftr"]) - (games["a_ewm12_ftr"] - games["a_ewm12_opp_ftr"])
    games["diff_fg3_luck"] = games["h_fg3_luck"] - games["a_fg3_luck"]
    games["diff_opp_fg3_luck"] = games["h_opp_fg3_luck"] - games["a_opp_fg3_luck"]
    games["diff_ft_luck"] = games["h_ft_luck"] - games["a_ft_luck"]
    games["diff_close_luck"] = games["h_close_luck"] - games["a_close_luck"]
    games["diff_form_mom"] = games["h_form_momentum"] - games["a_form_momentum"]
    games["diff_rest_days"] = games["h_rest_days"] - games["a_rest_days"]
    games["diff_b2b"] = games["h_is_b2b"] - games["a_is_b2b"]
    games["diff_games_7d"] = games["h_games_last_7d"] - games["a_games_last_7d"]
    games["diff_consec_away"] = games["a_consec_away"] - games["h_consec_away"]  # positive = away team road-weary

    # Totals matchup features
    games["sum_ewm5_pace"] = games["h_ewm5_pace_40"] + games["a_ewm5_pace_40"]
    games["sum_ewm12_pace"] = games["h_ewm12_pace_40"] + games["a_ewm12_pace_40"]
    games["sum_ewm5_eff"] = (games["h_ewm5_off_rtg"] + games["a_ewm5_def_rtg"] + games["a_ewm5_off_rtg"] + games["h_ewm5_def_rtg"]) * 0.25
    games["sum_ewm12_eff"] = (games["h_ewm12_off_rtg"] + games["a_ewm12_def_rtg"] + games["a_ewm12_off_rtg"] + games["h_ewm12_def_rtg"]) * 0.25
    games["sum_ewm12_efg"] = games["h_ewm12_efg"] + games["a_ewm12_efg"] + games["h_ewm12_opp_efg"] + games["a_ewm12_opp_efg"]
    games["sum_ewm12_tov"] = games["h_ewm12_tov_pct"] + games["a_ewm12_tov_pct"] + games["h_ewm12_opp_tov_pct"] + games["a_ewm12_opp_tov_pct"]
    games["sum_ewm12_orb"] = games["h_ewm12_orb_pct"] + games["a_ewm12_orb_pct"]
    games["sum_ewm12_ftr"] = games["h_ewm12_ftr"] + games["a_ewm12_ftr"] + games["h_ewm12_opp_ftr"] + games["a_ewm12_opp_ftr"]
    games["sum_fg3a_rate"] = games["h_ewm12_fg3a_rate"] + games["a_ewm12_fg3a_rate"]
    games["sum_foul_rate"] = games["h_ewm12_foul_rate"] + games["a_ewm12_foul_rate"]
    games["sum_fastbreak_rate"] = games["h_ewm12_fastbreak_rate"] + games["a_ewm12_fastbreak_rate"]
    games["sum_fg3_luck"] = games["h_fg3_luck"] + games["a_fg3_luck"]
    games["sum_opp_fg3_luck"] = games["h_opp_fg3_luck"] + games["a_opp_fg3_luck"]
    games["sum_ft_luck"] = games["h_ft_luck"] + games["a_ft_luck"]
    games["sum_pace_mom"] = games["h_pace_momentum"] + games["a_pace_momentum"]
    games["sum_b2b"] = games["h_is_b2b"] + games["a_is_b2b"]
    games["sum_games_7d"] = games["h_games_last_7d"] + games["a_games_last_7d"]
    games["min_rest_days"] = np.minimum(games["h_rest_days"], games["a_rest_days"])
    games["abs_kp_margin"] = games["kp_proj_margin"].abs()  # Close-game foul inflation vs blowout pace drop!
    games["neutral_f"] = games["neutral_site"].astype(float)
    games["conf_f"] = games["conference_game"].astype(float)

    # 4. Merge historical ESPN opening & closing odds (kept strictly separate + scrub corrupted ESPN sign flips!)
    if odds_df is not None and not odds_df.empty:
        o_cols = [
            c for c in (
                "game_id", "provider", "n_providers",
                "open_home_spread", "close_home_spread", "consensus_close_spread",
                "open_total", "close_total", "consensus_close_total",
                "open_home_odds", "open_away_odds", "close_home_odds", "close_away_odds",
                "open_over_odds", "open_under_odds", "close_over_odds", "close_under_odds",
                "home_ml", "away_ml",
            )
            if c in odds_df.columns
        ]
        games = games.merge(odds_df[o_cols].drop_duplicates("game_id"), on="game_id", how="left")
        open_sp = pd.to_numeric(games["open_home_spread"], errors="coerce")
        close_sp = pd.to_numeric(games["close_home_spread"], errors="coerce")
        open_tot = pd.to_numeric(games["open_total"], errors="coerce")
        close_tot = pd.to_numeric(games["close_total"], errors="coerce")

        # Scrub ~0.7% ESPN Core Odds inverted-sign opening spread data glitches & >=10pt open/close total anomalies
        bad_open_sp = (open_sp * close_sp < 0) & ((open_sp - close_sp).abs() >= 6.0)
        bad_open_tot = (open_tot - close_tot).abs() >= 10.0
        games.loc[bad_open_sp, "open_home_spread"] = np.nan
        games.loc[bad_open_tot, "open_total"] = np.nan

        # Market-implied expected home margin is -home_spread (e.g. home_spread=-8.5 => home expected +8.5)
        games["open_mkt_margin"] = -pd.to_numeric(games["open_home_spread"], errors="coerce")
        games["close_mkt_margin"] = -pd.to_numeric(games["close_home_spread"], errors="coerce")
        games["open_mkt_total"] = pd.to_numeric(games["open_total"], errors="coerce")
        games["close_mkt_total"] = pd.to_numeric(games["close_total"], errors="coerce")
        # Line movement (Close - Open) purely for post-hoc CLV grading — NEVER used as a pre-game input feature!
        games["spread_line_move"] = games["close_mkt_margin"] - games["open_mkt_margin"]
        games["total_line_move"] = games["close_mkt_total"] - games["open_mkt_total"]

    games = games.sort_values(["season", "game_date", "game_id"]).reset_index(drop=True)
    max_season = int(games["season"].max()) if not games.empty else 2027
    latest_team_stats = _extract_latest_team_stats(panel, max_season)

    return CBBFeatureBundle(
        games_df=games,
        rating_state=latest_rating_state,
        latest_team_stats=latest_team_stats,
        team_home_altitude=team_home_alt,
        returning_share_map=ret_map,
    )


def build_live_game_feature_row(
    game: dict[str, Any],
    bundle: CBBFeatureBundle,
) -> dict[str, Any]:
    """Build exact model feature dictionary for an upcoming live NCAA D1 game."""
    rs = bundle.rating_state
    htid = int(game.get("home_team_id") or 0)
    atid = int(game.get("away_team_id") or 0)
    g_date = pd.to_datetime(game.get("game_date"))
    neutral = bool(game.get("neutral_site", False))
    conf_g = bool(game.get("conference_competition", False))

    mu_eff = rs.league_avg_eff if rs else 104.0
    mu_t = rs.league_avg_tempo if rs else 68.0
    hca_eff = rs.hca_eff if rs else 3.4

    def _get_r(tid: int, cid: int | None) -> dict[str, float]:
        if rs and tid in rs.ratings_by_team:
            return rs.ratings_by_team[tid]
        c_pr = (rs.conf_priors.get(int(cid)) if (rs and cid) else None) or {}
        o = 0.65 * c_pr.get("o", -4.0) - 2.0
        d = 0.65 * c_pr.get("d", -4.0) - 2.0
        t = 0.50 * c_pr.get("t", 0.0)
        return {
            "o": o, "d": d, "t": t,
            "adj_o": mu_eff + o, "adj_d": mu_eff - d, "adj_em": o + d, "adj_t": mu_t + t,
            "efg_o": 0.0, "efg_d": 0.0, "tov_o": 0.0, "tov_d": 0.0, "orb_o": 0.0, "orb_d": 0.0,
            "sos": 0.0, "d1_gp": 0.0,
        }

    hr = _get_r(htid, game.get("home_conf_id"))
    ar = _get_r(atid, game.get("away_conf_id"))
    hs = bundle.latest_team_stats.get(htid, {})
    as_ = bundle.latest_team_stats.get(atid, {})

    hc_f = 0.0 if neutral else 1.0
    proj_pace = 0.5 * ((hr["adj_t"] + ar["adj_t"] - mu_t) + (hr["adj_t"] * ar["adj_t"] / max(mu_t, 50.0)))
    exp_h_eff = mu_eff + hr["o"] - ar["d"] + 0.5 * hca_eff * hc_f
    exp_a_eff = mu_eff + ar["o"] - hr["d"] - 0.5 * hca_eff * hc_f
    kp_home_pts = proj_pace * exp_h_eff / 100.0
    kp_away_pts = proj_pace * exp_a_eff / 100.0
    kp_margin = kp_home_pts - kp_away_pts
    kp_total = kp_home_pts + kp_away_pts

    def _rest_and_7d(st: dict[str, Any]) -> tuple[float, float, float]:
        dts = st.get("all_game_dates") or []
        prior = [d for d in dts if d < g_date]
        if not prior:
            return 7.0, 0.0, 0.0
        rest = float(np.clip((g_date - prior[-1]).days, 0.0, 14.0))
        b2b = 1.0 if rest <= 1.0 else 0.0
        c7 = float(sum(1 for d in prior if 0 < (g_date - d).days <= 7))
        return rest, b2b, c7

    h_rest, h_b2b, h_g7 = _rest_and_7d(hs)
    a_rest, a_b2b, a_g7 = _rest_and_7d(as_)

    v_alt = venue_elevation_ft(game.get("venue_city"), game.get("venue_state"))
    a_alt = float(bundle.team_home_altitude.get(atid, 0.0))
    alt_edge = 0.0 if neutral else max(v_alt - a_alt, 0.0) / 1000.0

    h_tier = float(conference_tier(game.get("home_conf_id") or hs.get("conf_id")))
    a_tier = float(conference_tier(game.get("away_conf_id") or as_.get("conf_id")))

    yr = rs.season if rs else 2027
    season_start = pd.Timestamp(f"{yr - 1}-11-01")
    season_day = float(np.clip((g_date - season_start).days, 0, 180))

    h_ret = float(bundle.returning_share_map.get((yr, htid), 0.45))
    a_ret = float(bundle.returning_share_map.get((yr, atid), 0.45))

    def _g(d: dict[str, Any], k: str, default: float = np.nan) -> float:
        v = d.get(k, default)
        return float(v) if v is not None else float(default)

    h_hca_split = _g(hs, "team_hca_split", 3.4)
    hca_expected_pts = hc_f * (0.75 * hca_eff * (proj_pace / 100.0) + 0.25 * h_hca_split)

    return {
        "home_adj_o": hr["adj_o"],
        "home_adj_d": hr["adj_d"],
        "home_adj_em": hr["adj_em"],
        "home_adj_t": hr["adj_t"],
        "away_adj_o": ar["adj_o"],
        "away_adj_d": ar["adj_d"],
        "away_adj_em": ar["adj_em"],
        "away_adj_t": ar["adj_t"],
        "diff_adj_em": hr["adj_em"] - ar["adj_em"],
        "diff_adj_o": hr["adj_o"] - ar["adj_o"],
        "diff_adj_d": ar["adj_d"] - hr["adj_d"],
        "sum_adj_o": hr["adj_o"] + ar["adj_o"],
        "sum_adj_d": hr["adj_d"] + ar["adj_d"],
        "sum_adj_t": hr["adj_t"] + ar["adj_t"],
        "tempo_clash": abs(hr["adj_t"] - ar["adj_t"]),
        "min_adj_t": min(hr["adj_t"], ar["adj_t"]),
        "kp_proj_pace": proj_pace,
        "kp_proj_margin": kp_margin,
        "kp_proj_total": kp_total,
        "abs_kp_margin": abs(kp_margin),
        "diff_sos": hr["sos"] - ar["sos"],
        "diff_adj_efg_o": hr["efg_o"] - ar["efg_o"],
        "diff_adj_efg_d": hr["efg_d"] - ar["efg_d"],
        "sum_adj_efg": (hr["efg_o"] - ar["efg_d"]) + (ar["efg_o"] - hr["efg_d"]),
        "diff_adj_tov_o": hr["tov_o"] - ar["tov_o"],
        "diff_adj_tov_d": hr["tov_d"] - ar["tov_d"],
        "sum_adj_tov": (hr["tov_o"] - ar["tov_d"]) + (ar["tov_o"] - hr["tov_d"]),
        "diff_adj_orb_o": hr["orb_o"] - ar["orb_o"],
        "diff_adj_orb_d": hr["orb_d"] - ar["orb_d"],
        "sum_adj_orb": (hr["orb_o"] - ar["orb_d"]) + (ar["orb_o"] - hr["orb_d"]),
        "is_home_court": hc_f,
        "neutral_f": 1.0 if neutral else 0.0,
        "conf_f": 1.0 if conf_g else 0.0,
        "is_tournament": 1.0 if (
            int(game.get("season_type") or 2) == 3
            or bool(
                __import__("re").search(
                    r"tournament|championship|nit|classic|invitational",
                    str(game.get("notes_headline") or ""),
                    __import__("re").I,
                )
            )
            or (g_date.month == 3 and neutral)
        ) else 0.0,
        "hca_expected_pts": hca_expected_pts,
        "altitude_edge_kft": alt_edge,
        "is_high_altitude": 1.0 if v_alt >= 4000.0 else 0.0,
        "is_high_major_game": 1.0 if (h_tier == 1 and a_tier == 1) else 0.0,
        "is_mid_major_game": 1.0 if (h_tier >= 2 and a_tier >= 2) else 0.0,
        "conf_tier_diff": a_tier - h_tier,
        "season_day": season_day,
        "is_early_season": 1.0 if season_day <= 45 else 0.0,
        "is_march": 1.0 if g_date.month == 3 else 0.0,
        "home_d1_gp": hr["d1_gp"],
        "away_d1_gp": ar["d1_gp"],
        "min_d1_gp": min(hr["d1_gp"], ar["d1_gp"]),
        "diff_ret_share": h_ret - a_ret,
        "sum_ret_share": h_ret + a_ret,
        "diff_ewm5_net": _g(hs, "ewm5_net_rtg") - _g(as_, "ewm5_net_rtg"),
        "diff_ewm12_net": _g(hs, "ewm12_net_rtg") - _g(as_, "ewm12_net_rtg"),
        "diff_ewm12_efg": (_g(hs, "ewm12_efg") - _g(hs, "ewm12_opp_efg")) - (_g(as_, "ewm12_efg") - _g(as_, "ewm12_opp_efg")),
        "diff_ewm12_tov": (_g(hs, "ewm12_opp_tov_pct") - _g(hs, "ewm12_tov_pct")) - (_g(as_, "ewm12_opp_tov_pct") - _g(as_, "ewm12_tov_pct")),
        "diff_ewm12_orb": _g(hs, "ewm12_orb_pct") - _g(as_, "ewm12_orb_pct"),
        "diff_ewm12_ftr": (_g(hs, "ewm12_ftr") - _g(hs, "ewm12_opp_ftr")) - (_g(as_, "ewm12_ftr") - _g(as_, "ewm12_opp_ftr")),
        "diff_fg3_luck": _g(hs, "fg3_luck", 0.0) - _g(as_, "fg3_luck", 0.0),
        "diff_opp_fg3_luck": _g(hs, "opp_fg3_luck", 0.0) - _g(as_, "opp_fg3_luck", 0.0),
        "diff_ft_luck": _g(hs, "ft_luck", 0.0) - _g(as_, "ft_luck", 0.0),
        "diff_close_luck": _g(hs, "close_luck", 0.0) - _g(as_, "close_luck", 0.0),
        "diff_form_mom": _g(hs, "form_momentum", 0.0) - _g(as_, "form_momentum", 0.0),
        "diff_rest_days": h_rest - a_rest,
        "diff_b2b": h_b2b - a_b2b,
        "diff_games_7d": h_g7 - a_g7,
        "diff_consec_away": _g(as_, "consec_away", 0.0) - _g(hs, "consec_away", 0.0),
        "sum_ewm5_pace": _g(hs, "ewm5_pace_40") + _g(as_, "ewm5_pace_40"),
        "sum_ewm12_pace": _g(hs, "ewm12_pace_40") + _g(as_, "ewm12_pace_40"),
        "sum_ewm5_eff": (_g(hs, "ewm5_off_rtg") + _g(as_, "ewm5_def_rtg") + _g(as_, "ewm5_off_rtg") + _g(hs, "ewm5_def_rtg")) * 0.25,
        "sum_ewm12_eff": (_g(hs, "ewm12_off_rtg") + _g(as_, "ewm12_def_rtg") + _g(as_, "ewm12_off_rtg") + _g(hs, "ewm12_def_rtg")) * 0.25,
        "sum_ewm12_efg": _g(hs, "ewm12_efg") + _g(as_, "ewm12_efg") + _g(hs, "ewm12_opp_efg") + _g(as_, "ewm12_opp_efg"),
        "sum_ewm12_tov": _g(hs, "ewm12_tov_pct") + _g(as_, "ewm12_tov_pct") + _g(hs, "ewm12_opp_tov_pct") + _g(as_, "ewm12_opp_tov_pct"),
        "sum_ewm12_orb": _g(hs, "ewm12_orb_pct") + _g(as_, "ewm12_orb_pct"),
        "sum_ewm12_ftr": _g(hs, "ewm12_ftr") + _g(as_, "ewm12_ftr") + _g(hs, "ewm12_opp_ftr") + _g(as_, "ewm12_opp_ftr"),
        "sum_fg3a_rate": _g(hs, "ewm12_fg3a_rate") + _g(as_, "ewm12_fg3a_rate"),
        "sum_foul_rate": _g(hs, "ewm12_foul_rate") + _g(as_, "ewm12_foul_rate"),
        "sum_fastbreak_rate": _g(hs, "ewm12_fastbreak_rate") + _g(as_, "ewm12_fastbreak_rate"),
        "sum_fg3_luck": _g(hs, "fg3_luck", 0.0) + _g(as_, "fg3_luck", 0.0),
        "sum_opp_fg3_luck": _g(hs, "opp_fg3_luck", 0.0) + _g(as_, "opp_fg3_luck", 0.0),
        "sum_ft_luck": _g(hs, "ft_luck", 0.0) + _g(as_, "ft_luck", 0.0),
        "sum_pace_mom": _g(hs, "pace_momentum", 0.0) + _g(as_, "pace_momentum", 0.0),
        "sum_b2b": h_b2b + a_b2b,
        "sum_games_7d": h_g7 + a_g7,
        "min_rest_days": min(h_rest, a_rest),
        "h_rest_days": h_rest,
        "a_rest_days": a_rest,
        "h_is_b2b": h_b2b,
        "a_is_b2b": a_b2b,
        "h_games_last_7d": h_g7,
        "a_games_last_7d": a_g7,
    }
