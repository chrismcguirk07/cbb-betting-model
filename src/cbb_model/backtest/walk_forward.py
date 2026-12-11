"""Strict Expanding-Window Walk-Forward Multi-Season Backtest & Audit Engine (Zero Leakage).

Evaluates Men's CBB Spreads & Over/Unders across multiple full out-of-sample seasons (2024, 2025, 2026, 2027 YTD):
- Monthly expanding refits: for every target `(season, month)`, fits strictly on games with `game_date < month_start`!
- Strictly separates Opening-Line evaluation (with TRUE Opening -> Closing CLV!) from Closing-Line evaluation!
- Reports ALL required quantitative diagnostics:
  1. Sample size (games, bets, seasons)
  2. Prediction accuracy (MAE & RMSE vs actual scores and vs Vegas lines)
  3. True CLV (mean points beating close & % beat-close when betting against Opening lines)
  4. Vig-adjusted ROI at BOTH `-110` standard sportsbook AND `0%` exchange (Novig/Kalshi maker)
  5. Calibration / Brier score & 95% Wilson CIs across edge buckets, seasons, conference tiers, and sides!
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from cbb_model.models.pricing import brier_score, ev_at_american_odds, roi_at_odds, wilson_ci
from cbb_model.models.spreads_totals import CBBGameModel


def _grade_spread_bets(
    df: pd.DataFrame,
    prob_home_col: str,
    line_home_col: str,
    close_home_col: str | None = None,
    *,
    min_ev_110: float = 0.0,
    min_edge_pts: float = 0.0,
    edge_col: str | None = None,
) -> dict[str, Any]:
    """Grade spread bets against `line_home_col` (either open or close) with optional CLV vs `close_home_col`."""
    sub = df[df[line_home_col].notna() & df[prob_home_col].notna() & df["actual_margin"].notna()].copy()
    if sub.empty:
        return {"bets": 0, "wins": 0, "losses": 0, "pushes": 0}

    p_h = sub[prob_home_col].astype(float).values
    p_a = 1.0 - p_h
    ev_h = np.array([ev_at_american_odds(p, -110) for p in p_h])
    ev_a = np.array([ev_at_american_odds(p, -110) for p in p_a])
    bet_home = ev_h >= ev_a
    best_ev = np.where(bet_home, ev_h, ev_a)
    best_p = np.where(bet_home, p_h, p_a)

    mask = best_ev >= min_ev_110
    if edge_col and min_edge_pts > 0 and edge_col in sub.columns:
        mask &= np.abs(sub[edge_col].astype(float).values) >= min_edge_pts

    if not np.any(mask):
        return {"bets": 0, "wins": 0, "losses": 0, "pushes": 0}

    sel = sub[mask].copy()
    bh = bet_home[mask]
    bp = best_p[mask]
    h_sp = sel[line_home_col].astype(float).values
    act_m = sel["actual_margin"].astype(float).values

    # Home covers iff act_m + h_sp > 0
    home_ats = act_m + h_sp
    won = np.where(bh, home_ats > 0.0, home_ats < 0.0)
    lost = np.where(bh, home_ats < 0.0, home_ats > 0.0)
    pushed = np.abs(home_ats) < 1e-6

    w = int(np.sum(won))
    l = int(np.sum(lost))
    pu = int(np.sum(pushed))
    graded = w + l
    wr = round(w / graded, 4) if graded > 0 else 0.0
    ci_lo, ci_hi = wilson_ci(w, graded)

    # Brier on non-push graded bets
    np_mask = ~pushed
    bs = brier_score(bp[np_mask], won[np_mask].astype(float)) if np.any(np_mask) else float("nan")

    # Opening -> Closing CLV (positive CLV = line moved in our bet's favor!)
    # If we bet HOME at open_home_spread=-3.5 and close moves to -4.5, CLV = (-3.5) - (-4.5) = +1.0 pt!
    # If we bet AWAY at open_home_spread=-3.5 (away +3.5) and close moves to -2.5 (away +2.5), CLV = (-2.5) - (-3.5) = +1.0 pt!
    mean_clv_pts = None
    beat_close_pct = None
    clv_n = 0
    if close_home_col and close_home_col in sel.columns and close_home_col != line_home_col:
        c_sp = pd.to_numeric(sel[close_home_col], errors="coerce").values
        c_ok = np.isfinite(c_sp)
        if np.any(c_ok):
            clv_pts = np.where(bh[c_ok], h_sp[c_ok] - c_sp[c_ok], c_sp[c_ok] - h_sp[c_ok])
            mean_clv_pts = round(float(np.mean(clv_pts)), 3)
            nz = np.abs(clv_pts) > 1e-6
            beat_close_pct = round(float(np.mean(clv_pts[nz] > 0)), 4) if np.any(nz) else 0.5
            clv_n = int(np.sum(c_ok))

    return {
        "bets": graded,
        "wins": w,
        "losses": l,
        "pushes": pu,
        "win_rate": wr,
        "wilson_95_ci": [ci_lo, ci_hi],
        "roi_110": roi_at_odds(w, l, -110),
        "roi_105": roi_at_odds(w, l, -105),
        "roi_exchange_0pct": roi_at_odds(w, l, 100),
        "brier": bs,
        "mean_clv_pts": mean_clv_pts,
        "beat_close_pct": beat_close_pct,
        "clv_sample": clv_n,
    }


def _grade_total_bets(
    df: pd.DataFrame,
    prob_over_col: str,
    line_total_col: str,
    close_total_col: str | None = None,
    *,
    min_ev_110: float = 0.0,
    min_edge_pts: float = 0.0,
    edge_col: str | None = None,
    side_filter: str | None = None,  # "OVER" | "UNDER" | None
) -> dict[str, Any]:
    """Grade over/under bets against `line_total_col` with optional Opening -> Closing CLV."""
    sub = df[df[line_total_col].notna() & df[prob_over_col].notna() & df["actual_total"].notna()].copy()
    if sub.empty:
        return {"bets": 0, "wins": 0, "losses": 0, "pushes": 0}

    p_o = sub[prob_over_col].astype(float).values
    p_u = 1.0 - p_o
    ev_o = np.array([ev_at_american_odds(p, -110) for p in p_o])
    ev_u = np.array([ev_at_american_odds(p, -110) for p in p_u])
    bet_over = ev_o >= ev_u
    best_ev = np.where(bet_over, ev_o, ev_u)
    best_p = np.where(bet_over, p_o, p_u)

    mask = best_ev >= min_ev_110
    if side_filter == "OVER":
        mask &= bet_over
    elif side_filter == "UNDER":
        mask &= ~bet_over
    if edge_col and min_edge_pts > 0 and edge_col in sub.columns:
        mask &= np.abs(sub[edge_col].astype(float).values) >= min_edge_pts

    if not np.any(mask):
        return {"bets": 0, "wins": 0, "losses": 0, "pushes": 0}

    sel = sub[mask].copy()
    bo = bet_over[mask]
    bp = best_p[mask]
    tot_line = sel[line_total_col].astype(float).values
    act_t = sel["actual_total"].astype(float).values

    diff = act_t - tot_line
    won = np.where(bo, diff > 0.0, diff < 0.0)
    lost = np.where(bo, diff < 0.0, diff > 0.0)
    pushed = np.abs(diff) < 1e-6

    w = int(np.sum(won))
    l = int(np.sum(lost))
    pu = int(np.sum(pushed))
    graded = w + l
    wr = round(w / graded, 4) if graded > 0 else 0.0
    ci_lo, ci_hi = wilson_ci(w, graded)

    np_mask = ~pushed
    bs = brier_score(bp[np_mask], won[np_mask].astype(float)) if np.any(np_mask) else float("nan")

    # Opening -> Closing CLV for Totals:
    # Bet OVER at open=145.5, close moves to 147.5 => CLV = +2.0 pts!
    # Bet UNDER at open=145.5, close moves to 143.5 => CLV = +2.0 pts!
    mean_clv_pts = None
    beat_close_pct = None
    clv_n = 0
    if close_total_col and close_total_col in sel.columns and close_total_col != line_total_col:
        c_tot = pd.to_numeric(sel[close_total_col], errors="coerce").values
        c_ok = np.isfinite(c_tot)
        if np.any(c_ok):
            clv_pts = np.where(bo[c_ok], c_tot[c_ok] - tot_line[c_ok], tot_line[c_ok] - c_tot[c_ok])
            mean_clv_pts = round(float(np.mean(clv_pts)), 3)
            nz = np.abs(clv_pts) > 1e-6
            beat_close_pct = round(float(np.mean(clv_pts[nz] > 0)), 4) if np.any(nz) else 0.5
            clv_n = int(np.sum(c_ok))

    return {
        "bets": graded,
        "wins": w,
        "losses": l,
        "pushes": pu,
        "win_rate": wr,
        "wilson_95_ci": [ci_lo, ci_hi],
        "roi_110": roi_at_odds(w, l, -110),
        "roi_105": roi_at_odds(w, l, -105),
        "roi_exchange_0pct": roi_at_odds(w, l, 100),
        "brier": bs,
        "mean_clv_pts": mean_clv_pts,
        "beat_close_pct": beat_close_pct,
        "clv_sample": clv_n,
    }


def run_walk_forward_backtest(
    games_df: pd.DataFrame,
    *,
    eval_seasons: tuple[int, ...] = (2024, 2025, 2026, 2027),
    min_d1_gp: int = 0,
    res_alpha: float = 250.0,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run strict monthly expanding-window walk-forward backtest across `eval_seasons`.

    - Strictly trains ONLY on games with `game_date < month_start` (ZERO future or same-month leakage!).
    - Evaluates BOTH:
      1. **Opening-Line Execution** (trained ONLY on prior opening lines, graded against open lines + true Open->Close CLV!)
      2. **Closing-Line Execution** (trained ONLY on prior closing lines, graded against closing lines!)
    - Never uses closing lines when scoring or training the opening-line model!
    """
    df = games_df[
        games_df["is_d1_game"].fillna(True).astype(bool)
        & games_df["actual_margin"].notna()
        & games_df["actual_total"].notna()
    ].sort_values(["season", "game_date", "game_id"]).reset_index(drop=True)

    df["ym"] = df["game_date"].dt.to_period("M")

    open_pred_frames: list[pd.DataFrame] = []
    close_pred_frames: list[pd.DataFrame] = []

    for yr in eval_seasons:
        yr_months = sorted(df[df["season"] == yr]["ym"].dropna().unique().tolist())
        for ym in yr_months:
            month_start = ym.start_time
            test_slice = df[(df["season"] == yr) & (df["ym"] == ym)].copy()
            if test_slice.empty:
                continue
            train_slice = df[df["game_date"] < month_start].copy()
            if len(train_slice) < 1000:
                continue

            # 1. Opening-line model (ZERO closing-line exposure!)
            m_open = CBBGameModel.fit(
                train_slice,
                mkt_margin_col="open_mkt_margin",
                mkt_total_col="open_mkt_total",
                res_alpha=res_alpha,
            )
            preds_open = m_open.predict_with_market(
                test_slice,
                home_spread=test_slice["open_home_spread"],
                market_total=test_slice["open_total"],
                use_residual_layer=True,
            )
            res_open = pd.concat(
                [
                    test_slice[[
                        "game_id", "season", "game_date", "home_abbr", "away_abbr",
                        "actual_margin", "actual_total", "neutral_site", "conference_game",
                        "is_high_major_game", "is_mid_major_game", "is_early_season", "is_march",
                        "min_d1_gp", "kp_proj_margin", "kp_proj_total",
                        "open_home_spread", "close_home_spread", "open_total", "close_total",
                        "open_mkt_margin", "close_mkt_margin", "open_mkt_total", "close_mkt_total",
                    ]].reset_index(drop=True),
                    preds_open.reset_index(drop=True),
                ],
                axis=1,
            )
            open_pred_frames.append(res_open)

            # 2. Closing-line model (strictly separate!)
            m_close = CBBGameModel.fit(
                train_slice,
                mkt_margin_col="close_mkt_margin",
                mkt_total_col="close_mkt_total",
                res_alpha=res_alpha,
            )
            preds_close = m_close.predict_with_market(
                test_slice,
                home_spread=test_slice["close_home_spread"],
                market_total=test_slice["close_total"],
                use_residual_layer=True,
            )
            res_close = pd.concat(
                [
                    test_slice[[
                        "game_id", "season", "game_date", "home_abbr", "away_abbr",
                        "actual_margin", "actual_total", "is_high_major_game", "is_mid_major_game",
                        "is_early_season", "is_march", "min_d1_gp",
                        "close_home_spread", "close_total", "close_mkt_margin", "close_mkt_total",
                    ]].reset_index(drop=True),
                    preds_close.reset_index(drop=True),
                ],
                axis=1,
            )
            close_pred_frames.append(res_close)

    oof_open = pd.concat(open_pred_frames, ignore_index=True) if open_pred_frames else pd.DataFrame()
    oof_close = pd.concat(close_pred_frames, ignore_index=True) if close_pred_frames else pd.DataFrame()

    if min_d1_gp > 0 and not oof_open.empty:
        oof_open = oof_open[oof_open["min_d1_gp"] >= min_d1_gp].copy()
        oof_close = oof_close[oof_close["min_d1_gp"] >= min_d1_gp].copy()

    def _acc_metrics(sub: pd.DataFrame, pred_col: str, target_col: str) -> dict[str, float]:
        ok = sub[pred_col].notna() & sub[target_col].notna()
        if not ok.any():
            return {"n": 0, "mae": float("nan"), "rmse": float("nan")}
        err = sub.loc[ok, target_col].astype(float) - sub.loc[ok, pred_col].astype(float)
        return {
            "n": int(ok.sum()),
            "mae": round(float(np.mean(np.abs(err))), 3),
            "rmse": round(float(np.sqrt(np.mean(err**2))), 3),
        }

    # Build comprehensive audit summary
    summary: dict[str, Any] = {
        "eval_seasons": list(eval_seasons),
        "total_oof_games": int(len(oof_open)),
        "games_with_open_and_close_spread": int(
            (oof_open["open_home_spread"].notna() & oof_open["close_home_spread"].notna()).sum()
        ) if not oof_open.empty else 0,
        "games_with_open_and_close_total": int(
            (oof_open["open_total"].notna() & oof_open["close_total"].notna()).sum()
        ) if not oof_open.empty else 0,
        "accuracy": {
            "spread_originating_raw": _acc_metrics(oof_open, "raw_proj_margin", "actual_margin"),
            "spread_anchored_vs_open": _acc_metrics(oof_open, "anchored_proj_margin", "actual_margin"),
            "spread_vegas_open": _acc_metrics(oof_open, "open_mkt_margin", "actual_margin"),
            "spread_vegas_close": _acc_metrics(oof_open, "close_mkt_margin", "actual_margin"),
            "total_originating_raw": _acc_metrics(oof_open, "raw_proj_total", "actual_total"),
            "total_anchored_vs_open": _acc_metrics(oof_open, "anchored_proj_total", "actual_total"),
            "total_vegas_open": _acc_metrics(oof_open, "open_mkt_total", "actual_total"),
            "total_vegas_close": _acc_metrics(oof_open, "close_mkt_total", "actual_total"),
        },
        "vs_opening_line": {
            "spread_anchored_by_ev": {},
            "spread_originating_by_ev": {},
            "total_anchored_by_ev": {},
            "total_originating_by_ev": {},
            "total_sides_ev3": {},
            "by_season_ev25": {},
            "by_tier_ev25": {},
        },
        "vs_closing_line": {
            "spread_anchored_by_ev": {},
            "spread_originating_by_ev": {},
            "total_anchored_by_ev": {},
            "total_originating_by_ev": {},
        },
    }

    if not oof_open.empty:
        for ev_thr, lbl in ((0.0, "ev>=0%"), (0.015, "ev>=1.5%"), (0.025, "ev>=2.5%"), (0.04, "ev>=4.0%"), (0.06, "ev>=6.0%")):
            summary["vs_opening_line"]["spread_anchored_by_ev"][lbl] = _grade_spread_bets(
                oof_open, "p_home_cover", "open_home_spread", "close_home_spread", min_ev_110=ev_thr
            )
            summary["vs_opening_line"]["spread_originating_by_ev"][lbl] = _grade_spread_bets(
                oof_open, "p_home_cover_raw", "open_home_spread", "close_home_spread", min_ev_110=ev_thr
            )
            summary["vs_opening_line"]["total_anchored_by_ev"][lbl] = _grade_total_bets(
                oof_open, "p_over", "open_total", "close_total", min_ev_110=ev_thr
            )
            summary["vs_opening_line"]["total_originating_by_ev"][lbl] = _grade_total_bets(
                oof_open, "p_over_raw", "open_total", "close_total", min_ev_110=ev_thr
            )

        summary["vs_opening_line"]["total_sides_ev3"] = {
            "OVER": _grade_total_bets(oof_open, "p_over", "open_total", "close_total", min_ev_110=0.025, side_filter="OVER"),
            "UNDER": _grade_total_bets(oof_open, "p_over", "open_total", "close_total", min_ev_110=0.025, side_filter="UNDER"),
        }

        for yr in eval_seasons:
            ysub = oof_open[oof_open["season"] == yr]
            summary["vs_opening_line"]["by_season_ev25"][str(yr)] = {
                "spread": _grade_spread_bets(ysub, "p_home_cover", "open_home_spread", "close_home_spread", min_ev_110=0.025),
                "total": _grade_total_bets(ysub, "p_over", "open_total", "close_total", min_ev_110=0.025),
            }

        summary["vs_opening_line"]["by_tier_ev25"] = {
            "high_major": {
                "spread": _grade_spread_bets(oof_open[oof_open["is_high_major_game"] == 1], "p_home_cover", "open_home_spread", "close_home_spread", min_ev_110=0.025),
                "total": _grade_total_bets(oof_open[oof_open["is_high_major_game"] == 1], "p_over", "open_total", "close_total", min_ev_110=0.025),
            },
            "mid_low_major": {
                "spread": _grade_spread_bets(oof_open[oof_open["is_mid_major_game"] == 1], "p_home_cover", "open_home_spread", "close_home_spread", min_ev_110=0.025),
                "total": _grade_total_bets(oof_open[oof_open["is_mid_major_game"] == 1], "p_over", "open_total", "close_total", min_ev_110=0.025),
            },
        }

        try:
            from cbb_model.data.bpi_loader import load_historical_bpi

            bpi_df = load_historical_bpi(eval_seasons)
            if not bpi_df.empty and "bpi_home_mov" in bpi_df.columns:
                bdf = oof_open.merge(bpi_df[["game_id", "bpi_home_mov"]], on="game_id", how="left")
                ev_h = bdf["p_home_cover"] * (100.0 / 110.0) - (1.0 - bdf["p_home_cover"])
                ev_a = bdf["p_away_cover"] * (100.0 / 110.0) - (1.0 - bdf["p_away_cover"])
                pick_h = ev_h >= ev_a
                mkt_m = bdf["open_mkt_margin"]
                bdf["bpi_edge"] = np.where(pick_h, bdf["bpi_home_mov"] - mkt_m, mkt_m - bdf["bpi_home_mov"])
                has_bpi = bdf["bpi_home_mov"].notna()
                if has_bpi.any():
                    summary["vs_opening_line"]["spread_bpi_consensus_gate"] = {
                        "V1 + BPI Strong Agree (>=+1.5)": _grade_spread_bets(bdf[has_bpi & (bdf["bpi_edge"] >= 1.5)], "p_home_cover", "open_home_spread", "close_home_spread", min_ev_110=0.025),
                        "V1 + BPI Agrees (>0)": _grade_spread_bets(bdf[has_bpi & (bdf["bpi_edge"] > 0.0)], "p_home_cover", "open_home_spread", "close_home_spread", min_ev_110=0.025),
                        "V1 + BPI Neutral (-2.5..0)": _grade_spread_bets(bdf[has_bpi & (bdf["bpi_edge"] <= 0.0) & (bdf["bpi_edge"] > -2.5)], "p_home_cover", "open_home_spread", "close_home_spread", min_ev_110=0.025),
                        "V1 + BPI Trap (<=-2.5)": _grade_spread_bets(bdf[has_bpi & (bdf["bpi_edge"] <= -2.5)], "p_home_cover", "open_home_spread", "close_home_spread", min_ev_110=0.025),
                        "Pure 2025-27 BPI Strong (>=+1.5)": _grade_spread_bets(bdf[has_bpi & (bdf["season"] >= 2025) & (bdf["bpi_edge"] >= 1.5)], "p_home_cover", "open_home_spread", "close_home_spread", min_ev_110=0.025),
                    }
        except Exception:
            pass

    if not oof_close.empty:
        for ev_thr, lbl in ((0.0, "ev>=0%"), (0.015, "ev>=1.5%"), (0.025, "ev>=2.5%"), (0.04, "ev>=4.0%"), (0.06, "ev>=6.0%")):
            summary["vs_closing_line"]["spread_anchored_by_ev"][lbl] = _grade_spread_bets(
                oof_close, "p_home_cover", "close_home_spread", None, min_ev_110=ev_thr
            )
            summary["vs_closing_line"]["spread_originating_by_ev"][lbl] = _grade_spread_bets(
                oof_close, "p_home_cover_raw", "close_home_spread", None, min_ev_110=ev_thr
            )
            summary["vs_closing_line"]["total_anchored_by_ev"][lbl] = _grade_total_bets(
                oof_close, "p_over", "close_total", None, min_ev_110=ev_thr
            )
            summary["vs_closing_line"]["total_originating_by_ev"][lbl] = _grade_total_bets(
                oof_close, "p_over_raw", "close_total", None, min_ev_110=ev_thr
            )

    return oof_open, summary
