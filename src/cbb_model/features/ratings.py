"""Strictly Point-in-Time Opponent-Adjusted Ridge Efficiency & Tempo Engine (KenPom/Torvik Clone).

For every calendar game date `d` in season `S`:
- Uses ONLY completed D1 games strictly BEFORE `d` (`game_date < d`) within season `S`.
- Solves sparse time-decayed Ridge regression with Bayesian shrinkage toward roster-continuity-weighted
  prior-season ratings (and conference priors for first-time / low-continuity teams).
- Produces point-in-time:
  - `adj_o`: Opponent-adjusted Offensive Efficiency (pts / 100 poss)
  - `adj_d`: Opponent-adjusted Defensive Efficiency (pts allowed / 100 poss)
  - `adj_em`: Opponent-adjusted Efficiency Margin (`adj_o - adj_d`)
  - `adj_t`: Opponent-adjusted 40-min Regulation Tempo (possessions / 40 min)
  - `adj_efg_o`, `adj_efg_d`: Opponent-adjusted offensive/defensive eFG%
  - `adj_tov_o`, `adj_tov_d`: Opponent-adjusted offensive/defensive turnover rate
  - `adj_orb_o`, `adj_orb_d`: Opponent-adjusted offensive rebounding rate
  - `sos`: Point-in-time Strength of Schedule (average opponent `adj_em` faced strictly prior)
  - `hca_eff`: Endogenously solved season Home Court Advantage (pts / 100 poss)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.sparse.linalg import lsqr

from cbb_model.config import NCAA_LEAGUE_AVG_EFF, NCAA_LEAGUE_AVG_HCA, NCAA_LEAGUE_AVG_TEMPO


@dataclass
class SeasonRatingState:
    """Latest solved point-in-time opponent-adjusted ratings snapshot (for live slate prediction)."""

    season: int
    as_of_date: str
    league_avg_eff: float
    league_avg_tempo: float
    hca_eff: float
    ratings_by_team: dict[int, dict[str, float]]
    conf_priors: dict[int, dict[str, float]]


def _soft_cap(vals: np.ndarray, scale: float) -> np.ndarray:
    """Smoothly damp extreme blowout garbage-time outliers without hard discontinuity."""
    return scale * np.tanh(vals / scale)


def _solve_off_def_ridge(
    home_idx: np.ndarray,
    away_idx: np.ndarray,
    is_home_court: np.ndarray,
    y_home_eff: np.ndarray,
    y_away_eff: np.ndarray,
    weights: np.ndarray,
    n_teams: int,
    prior_o: np.ndarray,
    prior_d: np.ndarray,
    prior_mu: float,
    prior_hca: float,
    alpha: float = 14.0,
    d1_team_mask: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, float, float]:
    """Solve time-decayed Ridge regression for offensive & defensive ratings with non-zero priors.

    Model:
      y_home_eff ≈ mu + O[h] - D[a] + 0.5 * HCA * is_home_court
      y_away_eff ≈ mu + O[a] - D[h] - 0.5 * HCA * is_home_court
    Solved in prior-residual form `theta = prior + delta` so teams with 0 games stay smoothly at prior.
    """
    n_games = len(home_idx)
    if n_games == 0:
        return prior_o.copy(), prior_d.copy(), prior_mu, prior_hca

    # Columns: [0..T-1] = delta_O, [T..2T-1] = delta_D, [2T] = delta_mu, [2T+1] = delta_hca
    n_cols = 2 * n_teams + 2
    n_obs = 2 * n_games
    sqrt_w = np.sqrt(np.maximum(weights, 1e-6))

    # Prior baseline predictions
    pred_h0 = prior_mu + prior_o[home_idx] - prior_d[away_idx] + 0.5 * prior_hca * is_home_court
    pred_a0 = prior_mu + prior_o[away_idx] - prior_d[home_idx] - 0.5 * prior_hca * is_home_court

    res_h = _soft_cap(y_home_eff - pred_h0, scale=36.0)
    res_a = _soft_cap(y_away_eff - pred_a0, scale=36.0)

    r_h = np.arange(n_games, dtype=np.int32)
    r_a = np.arange(n_games, 2 * n_games, dtype=np.int32)

    rows = np.concatenate([r_h, r_h, r_h, r_h, r_a, r_a, r_a, r_a])
    cols = np.concatenate([
        home_idx,
        n_teams + away_idx,
        np.full(n_games, 2 * n_teams, dtype=np.int32),
        np.full(n_games, 2 * n_teams + 1, dtype=np.int32),
        away_idx,
        n_teams + home_idx,
        np.full(n_games, 2 * n_teams, dtype=np.int32),
        np.full(n_games, 2 * n_teams + 1, dtype=np.int32),
    ])
    vals = np.concatenate([
        sqrt_w,
        -sqrt_w,
        sqrt_w,
        0.5 * is_home_court * sqrt_w,
        sqrt_w,
        -sqrt_w,
        sqrt_w,
        -0.5 * is_home_court * sqrt_w,
    ])
    y_vec = np.concatenate([res_h * sqrt_w, res_a * sqrt_w])

    # Add separate ridge penalty rows (weak penalty on intercept & HCA, alpha on team deltas)
    reg_rows = np.arange(n_obs, n_obs + n_cols, dtype=np.int32)
    reg_cols = np.arange(n_cols, dtype=np.int32)
    reg_vals = np.full(n_cols, np.sqrt(alpha), dtype=np.float64)
    reg_vals[2 * n_teams] = np.sqrt(1.0)      # mu moves freely
    reg_vals[2 * n_teams + 1] = np.sqrt(25.0)  # HCA strongly stabilized near prior (~3.4)

    all_rows = np.concatenate([rows, reg_rows])
    all_cols = np.concatenate([cols, reg_cols])
    all_vals = np.concatenate([vals, reg_vals])
    y_aug = np.concatenate([y_vec, np.zeros(n_cols, dtype=np.float64)])

    X = sparse.csr_matrix((all_vals, (all_rows, all_cols)), shape=(n_obs + n_cols, n_cols))
    sol = lsqr(X, y_aug, atol=1e-5, btol=1e-5, iter_lim=180)[0]

    adj_o = prior_o + sol[:n_teams]
    adj_d = prior_d + sol[n_teams : 2 * n_teams]
    mu = float(prior_mu + sol[2 * n_teams])
    hca = float(np.clip(prior_hca + sol[2 * n_teams + 1], 1.5, 7.5))

    # Re-center O and D means strictly on D1 teams so non-D1 -14.0 priors never drift D1 AdjEM upward
    center_mask = d1_team_mask if (d1_team_mask is not None and np.any(d1_team_mask)) else np.ones(n_teams, dtype=bool)
    mean_o = float(np.mean(adj_o[center_mask]))
    mean_d = float(np.mean(adj_d[center_mask]))
    adj_o = adj_o - mean_o
    adj_d = adj_d - mean_d
    mu = mu + mean_o - mean_d

    return adj_o, adj_d, mu, hca


def _solve_tempo_ridge(
    home_idx: np.ndarray,
    away_idx: np.ndarray,
    y_pace: np.ndarray,
    weights: np.ndarray,
    n_teams: int,
    prior_t: np.ndarray,
    prior_mu_t: float,
    alpha: float = 10.0,
    d1_team_mask: np.ndarray | None = None,
) -> tuple[np.ndarray, float]:
    """Solve time-decayed Ridge regression for opponent-adjusted 40-min tempo."""
    n_games = len(home_idx)
    if n_games == 0:
        return prior_t.copy(), prior_mu_t

    n_cols = n_teams + 1
    sqrt_w = np.sqrt(np.maximum(weights, 1e-6))
    pred0 = prior_mu_t + prior_t[home_idx] + prior_t[away_idx]
    res = _soft_cap(y_pace - pred0, scale=18.0)

    r_g = np.arange(n_games, dtype=np.int32)
    rows = np.concatenate([r_g, r_g, r_g])
    cols = np.concatenate([home_idx, away_idx, np.full(n_games, n_teams, dtype=np.int32)])
    vals = np.concatenate([sqrt_w, sqrt_w, sqrt_w])
    y_vec = res * sqrt_w

    reg_rows = np.arange(n_games, n_games + n_cols, dtype=np.int32)
    reg_cols = np.arange(n_cols, dtype=np.int32)
    reg_vals = np.full(n_cols, np.sqrt(alpha), dtype=np.float64)
    reg_vals[n_teams] = np.sqrt(1.0)

    X = sparse.csr_matrix(
        (np.concatenate([vals, reg_vals]), (np.concatenate([rows, reg_rows]), np.concatenate([cols, reg_cols]))),
        shape=(n_games + n_cols, n_cols),
    )
    sol = lsqr(X, np.concatenate([y_vec, np.zeros(n_cols)]), atol=1e-5, btol=1e-5, iter_lim=150)[0]

    adj_t = prior_t + sol[:n_teams]
    mu_t = float(prior_mu_t + sol[n_teams])
    center_mask = d1_team_mask if (d1_team_mask is not None and np.any(d1_team_mask)) else np.ones(n_teams, dtype=bool)
    mean_t = float(np.mean(adj_t[center_mask]))
    adj_t = adj_t - mean_t
    mu_t = mu_t + 2.0 * mean_t
    return adj_t, mu_t


def compute_walkforward_opponent_adjusted_ratings(
    games_df: pd.DataFrame,
    returning_share_map: dict[tuple[int, int], float] | None = None,
    *,
    half_life_days: float = 42.0,
    eff_alpha: float = 13.0,
    tempo_alpha: float = 9.0,
    factor_alpha: float = 16.0,
    prior_carryover_base: float = 0.42,
    prior_carryover_ret_slope: float = 0.36,
    recompute_every_n_days: int = 1,
) -> tuple[pd.DataFrame, SeasonRatingState | None]:
    """Compute strictly point-in-time opponent-adjusted Ridge ratings for every game across seasons.

    Args:
        games_df: Game-level completed D1 DataFrame sorted by `(season, game_date, game_id)` containing:
            `game_id, season, game_date, home_team_id, away_team_id, neutral_site,
             home_conf_id, away_conf_id, home_off_rtg, away_off_rtg, pace_40,
             home_efg, away_efg, home_tov_pct, away_tov_pct, home_orb_pct, away_orb_pct,
             is_d1_game` (bool).
        returning_share_map: Optional `{(season, team_id): returning_minutes_share_in_[0,1]}`.

    Returns:
        `(ratings_df, latest_state)` where `ratings_df` is keyed by `game_id` with strictly pre-game
        home & away opponent-adjusted efficiency, tempo, four-factors, SOS, and KenPom-style projections.
    """
    ret_map = returning_share_map or {}
    df = games_df.sort_values(["season", "game_date", "game_id"]).reset_index(drop=True)
    seasons = sorted(df["season"].dropna().astype(int).unique().tolist())

    prev_team_end: dict[int, dict[str, float]] = {}
    prev_conf_end: dict[int, dict[str, float]] = {}
    prev_mu_eff = NCAA_LEAGUE_AVG_EFF
    prev_mu_tempo = NCAA_LEAGUE_AVG_TEMPO
    prev_hca = NCAA_LEAGUE_AVG_HCA

    out_rows: list[dict[str, Any]] = []
    latest_state: SeasonRatingState | None = None

    for yr in seasons:
        sdf = df[df["season"] == yr].copy()
        if sdf.empty:
            continue

        # Collect all team IDs appearing in this season
        all_tids = sorted(
            set(sdf["home_team_id"].astype(int).tolist()) | set(sdf["away_team_id"].astype(int).tolist())
        )
        tid_to_idx = {tid: i for i, tid in enumerate(all_tids)}
        n_teams = len(all_tids)

        # Team conference lookup for conference-level Bayesian shrinkage
        team_conf: dict[int, int] = {}
        for _, r in sdf[["home_team_id", "home_conf_id"]].dropna().drop_duplicates("home_team_id").iterrows():
            team_conf[int(r["home_team_id"])] = int(r["home_conf_id"])
        for _, r in sdf[["away_team_id", "away_conf_id"]].dropna().drop_duplicates("away_team_id").iterrows():
            team_conf.setdefault(int(r["away_team_id"]), int(r["away_conf_id"]))

        # Build roster-continuity-weighted prior vectors for season start (strictly from prior seasons!)
        prior_o = np.zeros(n_teams, dtype=np.float64)
        prior_d = np.zeros(n_teams, dtype=np.float64)
        prior_t = np.zeros(n_teams, dtype=np.float64)
        prior_efg_o = np.zeros(n_teams, dtype=np.float64)
        prior_efg_d = np.zeros(n_teams, dtype=np.float64)
        prior_tov_o = np.zeros(n_teams, dtype=np.float64)
        prior_tov_d = np.zeros(n_teams, dtype=np.float64)
        prior_orb_o = np.zeros(n_teams, dtype=np.float64)
        prior_orb_d = np.zeros(n_teams, dtype=np.float64)

        for tid, idx in tid_to_idx.items():
            cid = team_conf.get(tid, -1)
            c_pr = prev_conf_end.get(cid, {})
            t_pr = prev_team_end.get(tid)
            # Continuity weight: high returning minutes keeps more prior-season team identity
            ret_sh = float(ret_map.get((yr, tid), 0.45))
            carry = np.clip(prior_carryover_base + prior_carryover_ret_slope * ret_sh, 0.35, 0.80)
            conf_w = 0.25 if c_pr else 0.0
            if t_pr is not None:
                prior_o[idx] = carry * t_pr["o"] + conf_w * (1.0 - carry) * c_pr.get("o", 0.0)
                prior_d[idx] = carry * t_pr["d"] + conf_w * (1.0 - carry) * c_pr.get("d", 0.0)
                prior_t[idx] = 0.62 * t_pr["t"] + 0.15 * c_pr.get("t", 0.0)
                prior_efg_o[idx] = 0.50 * t_pr["efg_o"]
                prior_efg_d[idx] = 0.50 * t_pr["efg_d"]
                prior_tov_o[idx] = 0.50 * t_pr["tov_o"]
                prior_tov_d[idx] = 0.50 * t_pr["tov_d"]
                prior_orb_o[idx] = 0.50 * t_pr["orb_o"]
                prior_orb_d[idx] = 0.50 * t_pr["orb_d"]
            elif c_pr:
                # Newly promoted / unseen team starts near bottom of its conference prior
                prior_o[idx] = 0.65 * c_pr.get("o", -4.0) - 2.0
                prior_d[idx] = 0.65 * c_pr.get("d", -4.0) - 2.0
                prior_t[idx] = 0.50 * c_pr.get("t", 0.0)
            else:
                # Non-D1 or unranked opponent prior (heavily below D1 average)
                prior_o[idx] = -14.0
                prior_d[idx] = -14.0

        # Precompute arrays for D1-only completed games in this season
        d1_mask = sdf["is_d1_game"].fillna(True).astype(bool).values if "is_d1_game" in sdf.columns else np.ones(len(sdf), dtype=bool)
        g_dates = pd.to_datetime(sdf["game_date"]).values
        g_days = (g_dates - g_dates[0]).astype("timedelta64[D]").astype(np.float64)
        h_idx_all = np.array([tid_to_idx[int(t)] for t in sdf["home_team_id"].values], dtype=np.int32)
        a_idx_all = np.array([tid_to_idx[int(t)] for t in sdf["away_team_id"].values], dtype=np.int32)
        is_hc_all = (~sdf["neutral_site"].fillna(False).astype(bool).values).astype(np.float64)

        y_ho_all = sdf["home_off_rtg"].astype(float).values
        y_ao_all = sdf["away_off_rtg"].astype(float).values
        y_pace_all = sdf["pace_40"].astype(float).values
        y_hefg_all = (sdf["home_efg"].astype(float).values * 100.0)
        y_aefg_all = (sdf["away_efg"].astype(float).values * 100.0)
        y_htov_all = (sdf["home_tov_pct"].astype(float).values * 100.0)
        y_atov_all = (sdf["away_tov_pct"].astype(float).values * 100.0)
        y_horb_all = (sdf["home_orb_pct"].astype(float).values * 100.0)
        y_aorb_all = (sdf["away_orb_pct"].astype(float).values * 100.0)

        valid_fit = (
            d1_mask
            & np.isfinite(y_ho_all)
            & np.isfinite(y_ao_all)
            & np.isfinite(y_pace_all)
            & (y_pace_all >= 45.0)
            & (y_pace_all <= 98.0)
        )
        d1_team_mask = np.zeros(n_teams, dtype=bool)
        if np.any(valid_fit):
            d1_team_mask[h_idx_all[valid_fit]] = True
            d1_team_mask[a_idx_all[valid_fit]] = True

        # Current rating state (starts at pure prior before Day 1)
        cur_o = prior_o.copy()
        cur_d = prior_d.copy()
        cur_t = prior_t.copy()
        cur_mu_eff = prev_mu_eff
        cur_mu_t = prev_mu_tempo
        cur_hca = prev_hca
        cur_efg_o, cur_efg_d, cur_mu_efg = prior_efg_o.copy(), prior_efg_d.copy(), 50.5
        cur_tov_o, cur_tov_d, cur_mu_tov = prior_tov_o.copy(), prior_tov_d.copy(), 18.0
        cur_orb_o, cur_orb_d, cur_mu_orb = prior_orb_o.copy(), prior_orb_d.copy(), 29.0

        # Track per-team opponents faced strictly prior to current date for point-in-time SOS
        team_opps: list[list[int]] = [[] for _ in range(n_teams)]
        team_gp = np.zeros(n_teams, dtype=np.int32)

        unique_days = np.unique(g_days)
        last_solve_day = -999.0
        decay_lambda = np.log(2.0) / max(half_life_days, 7.0)

        for day_val in unique_days:
            # 1. Solve strictly using games with g_days < day_val (ZERO same-day or future leakage!)
            hist_mask = (g_days < day_val) & valid_fit
            n_hist = int(np.sum(hist_mask))
            if n_hist >= 10 and (day_val - last_solve_day) >= recompute_every_n_days:
                age = day_val - g_days[hist_mask]
                w = np.exp(-decay_lambda * age)
                hi = h_idx_all[hist_mask]
                ai = a_idx_all[hist_mask]
                hc = is_hc_all[hist_mask]

                cur_o, cur_d, cur_mu_eff, cur_hca = _solve_off_def_ridge(
                    hi, ai, hc, y_ho_all[hist_mask], y_ao_all[hist_mask], w,
                    n_teams, prior_o, prior_d, prev_mu_eff, prev_hca, alpha=eff_alpha,
                    d1_team_mask=d1_team_mask,
                )
                cur_t, cur_mu_t = _solve_tempo_ridge(
                    hi, ai, y_pace_all[hist_mask], w,
                    n_teams, prior_t, prev_mu_tempo, alpha=tempo_alpha,
                    d1_team_mask=d1_team_mask,
                )
                efg_ok = hist_mask & np.isfinite(y_hefg_all) & np.isfinite(y_aefg_all)
                if np.sum(efg_ok) >= 10:
                    w_f = np.exp(-decay_lambda * (day_val - g_days[efg_ok]))
                    cur_efg_o, cur_efg_d, cur_mu_efg, _ = _solve_off_def_ridge(
                        h_idx_all[efg_ok], a_idx_all[efg_ok], is_hc_all[efg_ok],
                        y_hefg_all[efg_ok], y_aefg_all[efg_ok], w_f,
                        n_teams, prior_efg_o, prior_efg_d, 50.5, 1.4, alpha=factor_alpha,
                        d1_team_mask=d1_team_mask,
                    )
                tov_ok = hist_mask & np.isfinite(y_htov_all) & np.isfinite(y_atov_all)
                if np.sum(tov_ok) >= 10:
                    w_f = np.exp(-decay_lambda * (day_val - g_days[tov_ok]))
                    cur_tov_o, cur_tov_d, cur_mu_tov, _ = _solve_off_def_ridge(
                        h_idx_all[tov_ok], a_idx_all[tov_ok], is_hc_all[tov_ok],
                        y_htov_all[tov_ok], y_atov_all[tov_ok], w_f,
                        n_teams, prior_tov_o, prior_tov_d, 18.0, -0.5, alpha=factor_alpha,
                        d1_team_mask=d1_team_mask,
                    )
                orb_ok = hist_mask & np.isfinite(y_horb_all) & np.isfinite(y_aorb_all)
                if np.sum(orb_ok) >= 10:
                    w_f = np.exp(-decay_lambda * (day_val - g_days[orb_ok]))
                    cur_orb_o, cur_orb_d, cur_mu_orb, _ = _solve_off_def_ridge(
                        h_idx_all[orb_ok], a_idx_all[orb_ok], is_hc_all[orb_ok],
                        y_horb_all[orb_ok], y_aorb_all[orb_ok], w_f,
                        n_teams, prior_orb_o, prior_orb_d, 29.0, 0.8, alpha=factor_alpha,
                        d1_team_mask=d1_team_mask,
                    )
                last_solve_day = day_val

            # 2. Emit strictly pre-game ratings for all games on `day_val`
            cur_em = cur_o + cur_d  # Note: higher cur_d = BETTER defense (reduces opponent pts allowed!)
            day_positions = np.where(g_days == day_val)[0]
            for pos in day_positions:
                hi_p = int(h_idx_all[pos])
                ai_p = int(a_idx_all[pos])
                hc_p = float(is_hc_all[pos])
                gid_p = int(sdf["game_id"].iloc[pos])

                h_adjo = cur_mu_eff + cur_o[hi_p]
                h_adjd = cur_mu_eff - cur_d[hi_p]  # Lower AdjD = better defense (KenPom convention!)
                a_adjo = cur_mu_eff + cur_o[ai_p]
                a_adjd = cur_mu_eff - cur_d[ai_p]
                h_em = h_adjo - h_adjd  # == cur_o[hi_p] + cur_d[hi_p]
                a_em = a_adjo - a_adjd

                h_adjt = cur_mu_t + cur_t[hi_p]
                a_adjt = cur_mu_t + cur_t[ai_p]

                # Additive & multiplicative KenPom expected pace & scores
                proj_pace_add = h_adjt + a_adjt - cur_mu_t
                proj_pace_mul = (h_adjt * a_adjt) / max(cur_mu_t, 50.0)
                proj_pace = 0.5 * (proj_pace_add + proj_pace_mul)
                # Expected efficiency per 100 possessions
                exp_h_eff = cur_mu_eff + cur_o[hi_p] - cur_d[ai_p] + 0.5 * cur_hca * hc_p
                exp_a_eff = cur_mu_eff + cur_o[ai_p] - cur_d[hi_p] - 0.5 * cur_hca * hc_p
                kp_home_pts = proj_pace * exp_h_eff / 100.0
                kp_away_pts = proj_pace * exp_a_eff / 100.0
                kp_margin = kp_home_pts - kp_away_pts
                kp_total = kp_home_pts + kp_away_pts

                h_sos = float(np.mean([cur_em[o] for o in team_opps[hi_p]])) if team_opps[hi_p] else 0.0
                a_sos = float(np.mean([cur_em[o] for o in team_opps[ai_p]])) if team_opps[ai_p] else 0.0

                out_rows.append(
                    {
                        "game_id": gid_p,
                        "home_adj_o": round(float(h_adjo), 3),
                        "home_adj_d": round(float(h_adjd), 3),
                        "home_adj_em": round(float(h_em), 3),
                        "home_adj_t": round(float(h_adjt), 3),
                        "away_adj_o": round(float(a_adjo), 3),
                        "away_adj_d": round(float(a_adjd), 3),
                        "away_adj_em": round(float(a_em), 3),
                        "away_adj_t": round(float(a_adjt), 3),
                        "diff_adj_em": round(float(h_em - a_em), 3),
                        "diff_adj_o": round(float(h_adjo - a_adjo), 3),
                        "diff_adj_d": round(float(a_adjd - h_adjd), 3),  # positive = home has better defense
                        "sum_adj_o": round(float(h_adjo + a_adjo), 3),
                        "sum_adj_d": round(float(h_adjd + a_adjd), 3),
                        "sum_adj_t": round(float(h_adjt + a_adjt), 3),
                        "tempo_clash": round(float(abs(h_adjt - a_adjt)), 3),
                        "min_adj_t": round(float(min(h_adjt, a_adjt)), 3),
                        "league_avg_eff": round(float(cur_mu_eff), 3),
                        "league_avg_tempo": round(float(cur_mu_t), 3),
                        "solved_hca_eff": round(float(cur_hca), 3),
                        "kp_proj_pace": round(float(proj_pace), 3),
                        "kp_proj_margin": round(float(kp_margin), 3),
                        "kp_proj_total": round(float(kp_total), 3),
                        "home_sos": round(h_sos, 3),
                        "away_sos": round(a_sos, 3),
                        "diff_sos": round(h_sos - a_sos, 3),
                        "diff_adj_efg_o": round(float(cur_efg_o[hi_p] - cur_efg_o[ai_p]), 3),
                        "diff_adj_efg_d": round(float(cur_efg_d[hi_p] - cur_efg_d[ai_p]), 3),
                        "sum_adj_efg": round(float((cur_efg_o[hi_p] - cur_efg_d[ai_p]) + (cur_efg_o[ai_p] - cur_efg_d[hi_p])), 3),
                        "diff_adj_tov_o": round(float(cur_tov_o[hi_p] - cur_tov_o[ai_p]), 3),
                        "diff_adj_tov_d": round(float(cur_tov_d[hi_p] - cur_tov_d[ai_p]), 3),
                        "sum_adj_tov": round(float((cur_tov_o[hi_p] - cur_tov_d[ai_p]) + (cur_tov_o[ai_p] - cur_tov_d[hi_p])), 3),
                        "diff_adj_orb_o": round(float(cur_orb_o[hi_p] - cur_orb_o[ai_p]), 3),
                        "diff_adj_orb_d": round(float(cur_orb_d[hi_p] - cur_orb_d[ai_p]), 3),
                        "sum_adj_orb": round(float((cur_orb_o[hi_p] - cur_orb_d[ai_p]) + (cur_orb_o[ai_p] - cur_orb_d[hi_p])), 3),
                        "home_d1_gp": int(team_gp[hi_p]),
                        "away_d1_gp": int(team_gp[ai_p]),
                        "min_d1_gp": int(min(team_gp[hi_p], team_gp[ai_p])),
                    }
                )

            # 3. After emitting predictions for day_val, record day_val opponents into history
            for pos in day_positions:
                if valid_fit[pos]:
                    hi_p = int(h_idx_all[pos])
                    ai_p = int(a_idx_all[pos])
                    team_opps[hi_p].append(ai_p)
                    team_opps[ai_p].append(hi_p)
                    team_gp[hi_p] += 1
                    team_gp[ai_p] += 1

        # End-of-season final solve using ALL completed games in season `yr` (feeds NEXT season's prior & live prediction!)
        final_mask = valid_fit
        if int(np.sum(final_mask)) >= 10:
            max_day = float(np.max(g_days[final_mask]))
            w_end = np.exp(-decay_lambda * (max_day - g_days[final_mask]))
            end_o, end_d, end_mu_eff, end_hca = _solve_off_def_ridge(
                h_idx_all[final_mask], a_idx_all[final_mask], is_hc_all[final_mask],
                y_ho_all[final_mask], y_ao_all[final_mask], w_end,
                n_teams, prior_o, prior_d, prev_mu_eff, prev_hca, alpha=eff_alpha,
                d1_team_mask=d1_team_mask,
            )
            end_t, end_mu_t = _solve_tempo_ridge(
                h_idx_all[final_mask], a_idx_all[final_mask], y_pace_all[final_mask], w_end,
                n_teams, prior_t, prev_mu_tempo, alpha=tempo_alpha,
                d1_team_mask=d1_team_mask,
            )
            efg_ok = final_mask & np.isfinite(y_hefg_all) & np.isfinite(y_aefg_all)
            end_efg_o, end_efg_d = prior_efg_o.copy(), prior_efg_d.copy()
            if np.sum(efg_ok) >= 10:
                end_efg_o, end_efg_d, _, _ = _solve_off_def_ridge(
                    h_idx_all[efg_ok], a_idx_all[efg_ok], is_hc_all[efg_ok],
                    y_hefg_all[efg_ok], y_aefg_all[efg_ok],
                    np.exp(-decay_lambda * (max_day - g_days[efg_ok])),
                    n_teams, prior_efg_o, prior_efg_d, 50.5, 1.4, alpha=factor_alpha,
                    d1_team_mask=d1_team_mask,
                )
            tov_ok = final_mask & np.isfinite(y_htov_all) & np.isfinite(y_atov_all)
            end_tov_o, end_tov_d = prior_tov_o.copy(), prior_tov_d.copy()
            if np.sum(tov_ok) >= 10:
                end_tov_o, end_tov_d, _, _ = _solve_off_def_ridge(
                    h_idx_all[tov_ok], a_idx_all[tov_ok], is_hc_all[tov_ok],
                    y_htov_all[tov_ok], y_atov_all[tov_ok],
                    np.exp(-decay_lambda * (max_day - g_days[tov_ok])),
                    n_teams, prior_tov_o, prior_tov_d, 18.0, -0.5, alpha=factor_alpha,
                    d1_team_mask=d1_team_mask,
                )
            orb_ok = final_mask & np.isfinite(y_horb_all) & np.isfinite(y_aorb_all)
            end_orb_o, end_orb_d = prior_orb_o.copy(), prior_orb_d.copy()
            if np.sum(orb_ok) >= 10:
                end_orb_o, end_orb_d, _, _ = _solve_off_def_ridge(
                    h_idx_all[orb_ok], a_idx_all[orb_ok], is_hc_all[orb_ok],
                    y_horb_all[orb_ok], y_aorb_all[orb_ok],
                    np.exp(-decay_lambda * (max_day - g_days[orb_ok])),
                    n_teams, prior_orb_o, prior_orb_d, 29.0, 0.8, alpha=factor_alpha,
                    d1_team_mask=d1_team_mask,
                )

            end_em = end_o + end_d
            ratings_by_team: dict[int, dict[str, float]] = {}
            conf_buckets: dict[int, list[tuple[float, float, float]]] = {}
            for tid, idx in tid_to_idx.items():
                sos_val = float(np.mean([end_em[o] for o in team_opps[idx]])) if team_opps[idx] else 0.0
                rec = {
                    "o": float(end_o[idx]),
                    "d": float(end_d[idx]),
                    "t": float(end_t[idx]),
                    "adj_o": float(end_mu_eff + end_o[idx]),
                    "adj_d": float(end_mu_eff - end_d[idx]),
                    "adj_em": float(end_o[idx] + end_d[idx]),
                    "adj_t": float(end_mu_t + end_t[idx]),
                    "efg_o": float(end_efg_o[idx]),
                    "efg_d": float(end_efg_d[idx]),
                    "tov_o": float(end_tov_o[idx]),
                    "tov_d": float(end_tov_d[idx]),
                    "orb_o": float(end_orb_o[idx]),
                    "orb_d": float(end_orb_d[idx]),
                    "sos": sos_val,
                    "d1_gp": float(team_gp[idx]),
                }
                ratings_by_team[tid] = rec
                if team_gp[idx] >= 4:
                    prev_team_end[tid] = rec
                cid = team_conf.get(tid, -1)
                if cid > 0 and team_gp[idx] >= 4:
                    conf_buckets.setdefault(cid, []).append((rec["o"], rec["d"], rec["t"]))

            prev_conf_end = {
                cid: {
                    "o": float(np.mean([x[0] for x in vals])),
                    "d": float(np.mean([x[1] for x in vals])),
                    "t": float(np.mean([x[2] for x in vals])),
                }
                for cid, vals in conf_buckets.items()
                if vals
            }
            prev_mu_eff = end_mu_eff
            prev_mu_tempo = end_mu_t
            prev_hca = end_hca

            latest_state = SeasonRatingState(
                season=yr,
                as_of_date=str(pd.to_datetime(sdf["game_date"]).max().date()),
                league_avg_eff=end_mu_eff,
                league_avg_tempo=end_mu_t,
                hca_eff=end_hca,
                ratings_by_team=ratings_by_team,
                conf_priors=dict(prev_conf_end),
            )

    return pd.DataFrame(out_rows), latest_state
