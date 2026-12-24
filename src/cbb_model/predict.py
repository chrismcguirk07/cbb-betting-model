"""Daily Live Men's College Basketball Slate Predictor (Spreads & Over/Unders + Kalshi/Novig/ESPN Odds)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from cbb_model.config import ARTIFACTS_DIR, CURRENT_SEASON, DEFAULT_SEASONS, ODDS_SEASONS
from cbb_model.data.bpi_loader import fetch_live_bpi_for_games
from cbb_model.data.loader import load_player_boxscores, load_schedules, load_team_boxscores
from cbb_model.data.odds_loader import fetch_live_espn_slate, load_historical_odds
from cbb_model.data.venues import conference_tier, venue_elevation_ft
from cbb_model.execution.kalshi import fetch_kalshi_cbb_markets, match_kalshi_markets_to_games
from cbb_model.execution.novig_sharp import fetch_novig_cbb_markets, match_novig_markets_to_games
from cbb_model.features.dataset import CBBFeatureBundle, build_live_game_feature_row, build_modeling_dataset
from cbb_model.models.pricing import (
    american_to_implied,
    ev_at_american_odds,
    fractional_kelly,
    prob_to_american,
)
from cbb_model.models.spreads_totals import CBBGameModel

ET_TZ = ZoneInfo("America/New_York")


def _bpi_consensus_status(
    *,
    bpi_home_mov: float | None,
    home_spread: float | None,
    pick_home: bool,
) -> tuple[str, float | None]:
    """Compare strictly pre-game ESPN BPI predicted margin against current market spread in our pick's direction.

    Validated across 4 walk-forward seasons (2024-2027, 18,876 D1 games):
      - STRONG AGREE (>= +1.5 pts): 56.13% ATS (+7.15% at -110 / +12.25% at 0% exch, +0.80 pts CLV)
      - AGREES (0 < edge < 1.5):    54.57% ATS (+4.18% at -110 / +9.14% at 0% exch, +0.68 pts CLV)
      - TRAP (<= -2.5 pts):         51.05% ATS (-2.54% at -110, +0.09 pts CLV — roster/portal mismatch!)
    """
    if bpi_home_mov is None or home_spread is None:
        return "NO BPI", None
    mkt_margin = -float(home_spread)
    edge = (float(bpi_home_mov) - mkt_margin) if pick_home else (mkt_margin - float(bpi_home_mov))
    edge_r = round(edge, 2)
    if edge_r >= 1.5:
        return "STRONG AGREE", edge_r
    if edge_r > 0.0:
        return "AGREES", edge_r
    if edge_r <= -2.5:
        return "TRAP", edge_r
    return "NEUTRAL", edge_r


def _classify_play_tier(
    *,
    best_ev_pct: float,
    edge_pts: float,
    min_d1_gp: float,
    raw_agrees_with_anchored: bool,
    market_kind: str,
    validated_gate_min_ev: float = 2.5,
) -> tuple[str, str]:
    """Assign disciplined confidence tier (`STRONG`, `PLAY`, `LEAN`, `PASS`) based on backtested gates."""
    if min_d1_gp < 3.0 and abs(edge_pts) < 4.0:
        return "PASS", "Early-season sample (<3 D1 games)"
    if best_ev_pct >= 5.0 and raw_agrees_with_anchored:
        return "STRONG", f"+{best_ev_pct:.1f}% EV · Originating & Residual aligned"
    if best_ev_pct >= validated_gate_min_ev and raw_agrees_with_anchored:
        return "PLAY", f"+{best_ev_pct:.1f}% EV · Validated edge threshold"
    if best_ev_pct >= 1.5:
        return "LEAN", f"+{best_ev_pct:.1f}% EV · Exchange / zero-vig edge only"
    return "PASS", f"{best_ev_pct:+.1f}% EV · Below edge threshold"


def _steam_status(
    *,
    open_line: float | None,
    cur_line: float | None,
    favorable_sign: float,  # +1 if higher line favors our bet (e.g. home spread -3.5 -> -2.5? Wait: see below!)
) -> dict[str, Any]:
    """Compute Open -> Current line movement in our pick's direction and steam classification.

    `move_toward_us > 0` means the market already moved IN THE DIRECTION of our model's side
    (so early-line edge has partially or fully steamed away at the sportsbook).
    `move_toward_us < 0` means the market moved AGAINST our model (check injury/lineup news!).
    """
    if open_line is None or cur_line is None:
        return {"open_line": open_line, "move_toward_us": None, "status": "NO OPEN"}
    move_toward_us = round((float(cur_line) - float(open_line)) * favorable_sign, 2)
    if abs(move_toward_us) < 1.0:
        st = "FRESH LINE"
    elif 1.0 <= move_toward_us < 2.0:
        st = "STEAMING"
    elif move_toward_us >= 2.0:
        st = "STEAMED"
    elif move_toward_us <= -1.5:
        st = "REVERSE MOVE"
    else:
        st = "DRIFTING"
    return {"open_line": round(float(open_line), 1), "move_toward_us": move_toward_us, "status": st}


def train_production_model(
    *,
    refresh_current: bool = True,
    save_model: bool = True,
) -> tuple[CBBGameModel, CBBFeatureBundle]:
    """Train latest production Men's CBB Spread & Total model on all completed games through yesterday."""
    sched = load_schedules(DEFAULT_SEASONS, refresh_current=refresh_current)
    tbox = load_team_boxscores(DEFAULT_SEASONS, refresh_current=refresh_current)
    odds = load_historical_odds(ODDS_SEASONS)

    bundle = build_modeling_dataset(sched, tbox, odds_df=odds, player_box=None)
    # Train production model with Opening-Line anchored residuals (validated for live pre-game market edges!)
    model = CBBGameModel.fit(
        bundle.games_df,
        mkt_margin_col="open_mkt_margin",
        mkt_total_col="open_mkt_total",
        res_alpha=300.0,
    )
    if save_model:
        model.save(ARTIFACTS_DIR / "cbb_game_model.joblib")
    return model, bundle


def build_live_cbb_slate(
    *,
    date_str: str | None = None,
    include_tomorrow: bool = False,
    refresh_current: bool = False,
    model: CBBGameModel | None = None,
    bundle: CBBFeatureBundle | None = None,
    backtest_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score today's (day-of by default) NCAA Men's D1 slate with Kalshi + Novig + DraftKings + ESPN BPI."""
    now_et = datetime.now(ET_TZ)
    target_date = date_str or now_et.strftime("%Y-%m-%d")

    if model is None or bundle is None:
        model, bundle = train_production_model(refresh_current=refresh_current, save_model=True)

    # Fetch live ESPN D1 games for today (+ tomorrow if requested so early lines are visible!)
    raw_games = fetch_live_espn_slate(target_date)
    dates_covered = [target_date]
    if include_tomorrow:
        tmr = (datetime.strptime(target_date, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
        tmr_games = fetch_live_espn_slate(tmr)
        if tmr_games:
            seen = {g["game_id"] for g in raw_games}
            raw_games.extend([g for g in tmr_games if g["game_id"] not in seen])
            dates_covered.append(tmr)

    if not raw_games:
        return {
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "slate_date": target_date,
            "dates_covered": dates_covered,
            "games": [],
            "top_spread_game_ids": [],
            "top_total_game_ids": [],
            "backtest_summary": backtest_summary or {},
        }

    # Fetch live pre-game ESPN BPI consensus projections for all scheduled games (<0.5s concurrent)
    try:
        bpi_map = fetch_live_bpi_for_games([g["game_id"] for g in raw_games])
    except Exception:
        bpi_map = {}

    # Build strictly pre-game features for every scheduled game
    feat_rows = [build_live_game_feature_row(g, bundle) for g in raw_games]
    feat_df = pd.DataFrame(feat_rows)

    h_sp_ser = pd.Series([g.get("home_spread") for g in raw_games], dtype="float64")
    tot_ser = pd.Series([g.get("total") for g in raw_games], dtype="float64")

    preds = model.predict_with_market(
        feat_df,
        home_spread=h_sp_ser,
        market_total=tot_ser,
        use_residual_layer=True,
    )
    l2_params = model.export_residual_linear_params()
    l2_sp_non_mkt, l2_tot_non_mkt = model.compute_non_market_residuals(feat_df)

    # Center displayed AdjO / AdjD / AdjEM cleanly on D1 teams only (KenPom/Torvik scale: D1 avg AdjEM = 0.0)
    d1_o_shift = 0.0
    d1_d_shift = 0.0
    if bundle.rating_state and bundle.rating_state.ratings_by_team:
        d1_vals = [v for v in bundle.rating_state.ratings_by_team.values() if float(v.get("d1_gp", 0.0)) >= 2.0]
        if d1_vals:
            d1_o_shift = float(np.mean([v["o"] for v in d1_vals]))
            d1_d_shift = float(np.mean([v["d"] for v in d1_vals]))

    # Attach model predictions onto game dicts
    scored_games: list[dict[str, Any]] = []
    for i, g in enumerate(raw_games):
        fr = feat_rows[i]
        pr = preds.iloc[i]
        bpi_rec = bpi_map.get(int(g["game_id"])) or {}
        bpi_mov = bpi_rec.get("bpi_home_mov")

        raw_m = float(pr["raw_proj_margin"])
        anc_m = float(pr["anchored_proj_margin"])
        raw_t = float(pr["raw_proj_total"])
        anc_t = float(pr["anchored_proj_total"])
        sig_m = float(pr["sigma_margin"])
        sig_t = float(pr["sigma_total"])

        h_sp = g.get("home_spread")
        mkt_tot = g.get("total")
        p_h = float(pr["p_home_cover"])
        p_a = float(pr["p_away_cover"])
        p_ov = float(pr["p_over"])
        p_un = float(pr["p_under"])

        # Standard sportsbook spread recommendation
        sp_rec = None
        if h_sp is not None:
            h_odds = int(g.get("home_spread_odds") or -110)
            a_odds = int(g.get("away_spread_odds") or -110)
            ev_h = ev_at_american_odds(p_h, h_odds)
            ev_a = ev_at_american_odds(p_a, a_odds)
            ev_h_ex = (p_h - 0.50) / 0.50
            ev_a_ex = (p_a - 0.50) / 0.50
            pick_home = ev_h >= ev_a
            best_p = p_h if pick_home else p_a
            best_odds = h_odds if pick_home else a_odds
            best_ev_110 = (ev_h if pick_home else ev_a) * 100.0
            best_ev_ex = (ev_h_ex if pick_home else ev_a_ex) * 100.0
            edge_pts = (anc_m - (-float(h_sp))) if pick_home else ((-float(h_sp)) - anc_m)
            raw_edge_pts = (raw_m - (-float(h_sp))) if pick_home else ((-float(h_sp)) - raw_m)
            pick_team = g["home_abbr"] if pick_home else g["away_abbr"]
            pick_line = float(h_sp) if pick_home else -float(h_sp)
            # Steam check: if we like HOME, market steaming toward HOME makes home_spread MORE negative (cur < open -> fav_sign = -1)
            open_h_sp = g.get("open_home_spread")
            if (
                open_h_sp is not None
                and float(open_h_sp) * float(h_sp) < 0
                and abs(float(open_h_sp) - float(h_sp)) >= 6.0
            ):
                open_h_sp = None
                g["open_home_spread"] = None
            steam = _steam_status(
                open_line=(float(open_h_sp) if open_h_sp is not None else None),
                cur_line=float(h_sp),
                favorable_sign=(-1.0 if pick_home else 1.0),
            )
            bpi_status, bpi_edge = _bpi_consensus_status(
                bpi_home_mov=bpi_mov,
                home_spread=float(h_sp),
                pick_home=pick_home,
            )
            tier, tier_reason = _classify_play_tier(
                best_ev_pct=best_ev_110,
                edge_pts=edge_pts,
                min_d1_gp=float(fr.get("min_d1_gp", 0.0)),
                raw_agrees_with_anchored=(raw_edge_pts > 0.25),
                market_kind="spread",
            )
            if (
                bpi_status == "STRONG AGREE"
                and best_ev_110 >= 2.5
                and raw_edge_pts > 0.0
                and steam["status"] not in {"STEAMED", "REVERSE MOVE"}
            ):
                tier = "STRONG"
                tier_reason = f"+{best_ev_110:.1f}% EV · BPI Strong Agree (+{bpi_edge:.1f} pts; 56.1% 4-yr ATS)"
            elif bpi_status == "TRAP" and tier in {"STRONG", "PLAY", "LEAN"}:
                tier = "LEAN"
                tier_reason = f"⚠ BPI disagrees ({bpi_edge:+.1f} pts) — roster/portal trap filter (51.0% ATS)"
            if steam["status"] == "STEAMED" and tier in {"STRONG", "PLAY"}:
                tier = "LEAN"
                tier_reason = f"Already steamed {steam['move_toward_us']:+.1f} pts vs open — check Kalshi/Novig lag"
            elif steam["status"] == "REVERSE MOVE" and tier in {"STRONG", "PLAY"}:
                tier = "LEAN"
                tier_reason = f"⚠ Reverse line move ({steam['move_toward_us']:+.1f} pts against us) — sharp money on other side"
            if best_odds < -140 and tier in {"STRONG", "PLAY"}:
                tier = "LEAN"
                tier_reason = f"Heavy favorite juice ({best_odds}) exceeds -140 cap"
            sp_rec = {
                "side": "HOME" if pick_home else "AWAY",
                "team": pick_team,
                "line": round(pick_line, 1),
                "open_team_line": round((float(open_h_sp) if pick_home else -float(open_h_sp)), 1) if open_h_sp is not None else None,
                "label": f"{pick_team} {pick_line:+.1f}",
                "odds": best_odds,
                "model_prob": round(best_p, 4),
                "fair_odds": prob_to_american(best_p),
                "edge_pts": round(edge_pts, 2),
                "raw_edge_pts": round(raw_edge_pts, 2),
                "ev_110_pct": round(best_ev_110, 2),
                "ev_exchange_pct": round(best_ev_ex, 2),
                "kelly_pct": round(fractional_kelly(best_p, best_odds) * 100.0, 2),
                "steam_status": steam["status"],
                "steam_move_pts": steam["move_toward_us"],
                "bpi_status": bpi_status,
                "bpi_edge_pts": bpi_edge,
                "tier": tier,
                "tier_reason": tier_reason,
            }

        # Standard sportsbook Over/Under recommendation
        tot_rec = None
        if mkt_tot is not None:
            o_odds = int(g.get("over_odds") or -110)
            u_odds = int(g.get("under_odds") or -110)
            ev_o = ev_at_american_odds(p_ov, o_odds)
            ev_u = ev_at_american_odds(p_un, u_odds)
            ev_o_ex = (p_ov - 0.50) / 0.50
            ev_u_ex = (p_un - 0.50) / 0.50
            pick_over = ev_o >= ev_u
            best_p = p_ov if pick_over else p_un
            best_odds = o_odds if pick_over else u_odds
            best_ev_110 = (ev_o if pick_over else ev_u) * 100.0
            best_ev_ex = (ev_o_ex if pick_over else ev_u_ex) * 100.0
            edge_pts = (anc_t - float(mkt_tot)) if pick_over else (float(mkt_tot) - anc_t)
            raw_edge_pts = (raw_t - float(mkt_tot)) if pick_over else (float(mkt_tot) - raw_t)
            side_lbl = "OVER" if pick_over else "UNDER"
            open_tot = g.get("open_total")
            if open_tot is not None and abs(float(open_tot) - float(mkt_tot)) >= 10.0:
                open_tot = None
                g["open_total"] = None
            steam = _steam_status(
                open_line=(float(open_tot) if open_tot is not None else None),
                cur_line=float(mkt_tot),
                favorable_sign=(1.0 if pick_over else -1.0),
            )
            min_gp_t = float(fr.get("min_d1_gp", 0.0))
            if (float(mkt_tot) >= 165.0 or float(mkt_tot) <= 122.0) and min_gp_t < 8.0:
                tier, tier_reason = "LEAN", f"Extreme total ({float(mkt_tot):.1f}) on <8 D1 games — high-variance guard"
            else:
                tier, tier_reason = _classify_play_tier(
                    best_ev_pct=best_ev_110,
                    edge_pts=edge_pts,
                    min_d1_gp=min_gp_t,
                    raw_agrees_with_anchored=(raw_edge_pts > 0.25),
                    market_kind="total",
                )
            if steam["status"] == "STEAMED" and tier in {"STRONG", "PLAY"}:
                tier = "LEAN"
                tier_reason = f"Already steamed {steam['move_toward_us']:+.1f} pts vs open — check Kalshi/Novig lag"
            elif steam["status"] == "REVERSE MOVE" and tier in {"STRONG", "PLAY"}:
                tier = "LEAN"
                tier_reason = f"⚠ Reverse line move ({steam['move_toward_us']:+.1f} pts against us) — sharp money on other side"
            if best_odds < -140 and tier in {"STRONG", "PLAY"}:
                tier = "LEAN"
                tier_reason = f"Heavy favorite juice ({best_odds}) exceeds -140 cap"
            tot_rec = {
                "side": side_lbl,
                "line": round(float(mkt_tot), 1),
                "open_line": round(float(open_tot), 1) if open_tot is not None else None,
                "label": f"{side_lbl} {float(mkt_tot):.1f}",
                "odds": best_odds,
                "model_prob": round(best_p, 4),
                "fair_odds": prob_to_american(best_p),
                "edge_pts": round(edge_pts, 2),
                "raw_edge_pts": round(raw_edge_pts, 2),
                "ev_110_pct": round(best_ev_110, 2),
                "ev_exchange_pct": round(best_ev_ex, 2),
                "kelly_pct": round(fractional_kelly(best_p, best_odds) * 100.0, 2),
                "steam_status": steam["status"],
                "steam_move_pts": steam["move_toward_us"],
                "tier": tier,
                "tier_reason": tier_reason,
            }

        scored_games.append(
            {
                **g,
                "matchup": f"{g['away_abbr']} @ {g['home_abbr']}",
                "conf_tier_label": (
                    "High-Major" if fr["is_high_major_game"] == 1.0
                    else ("Mid/Low-Major" if fr["is_mid_major_game"] == 1.0 else "Crossover")
                ),
                "venue_altitude_ft": round(venue_elevation_ft(g.get("venue_city"), g.get("venue_state")), 0),
                "home_adj_em": round(float(fr["home_adj_em"]) - (d1_o_shift + d1_d_shift), 2),
                "home_adj_o": round(float(fr["home_adj_o"]) - d1_o_shift, 1),
                "home_adj_d": round(float(fr["home_adj_d"]) + d1_d_shift, 1),
                "home_adj_t": round(float(fr["home_adj_t"]), 1),
                "away_adj_em": round(float(fr["away_adj_em"]) - (d1_o_shift + d1_d_shift), 2),
                "away_adj_o": round(float(fr["away_adj_o"]) - d1_o_shift, 1),
                "away_adj_d": round(float(fr["away_adj_d"]) + d1_d_shift, 1),
                "away_adj_t": round(float(fr["away_adj_t"]), 1),
                "proj_pace": round(float(fr["kp_proj_pace"]), 1),
                "raw_model_margin": round(raw_m, 2),
                "model_margin": round(anc_m, 2),
                "fair_home_spread": round(-anc_m, 1),
                "raw_model_total": round(raw_t, 2),
                "model_total": round(anc_t, 2),
                "base_sigma_margin": round(float(pr["base_sigma_margin"]), 3),
                "sigma_margin": round(sig_m, 2),
                "sigma_total": round(sig_t, 2),
                "l2_spread_non_mkt_res": round(float(l2_sp_non_mkt[i]), 6) if l2_sp_non_mkt is not None else None,
                "l2_total_non_mkt_res": round(float(l2_tot_non_mkt[i]), 6) if l2_tot_non_mkt is not None else None,
                "home_d1_gp": int(fr["home_d1_gp"]),
                "away_d1_gp": int(fr["away_d1_gp"]),
                "h_rest_days": int(fr["h_rest_days"]),
                "a_rest_days": int(fr["a_rest_days"]),
                "h_fg3_luck": round(float(fr["diff_fg3_luck"]), 4),
                "bpi_home_mov": round(float(bpi_mov), 2) if bpi_mov is not None else None,
                "bpi_fair_home_spread": round(-float(bpi_mov), 1) if bpi_mov is not None else None,
                "bpi_matchup_quality": bpi_rec.get("bpi_matchup_quality"),
                "spread_rec": sp_rec,
                "total_rec": tot_rec,
            }
        )

    # Fetch live Kalshi & Novig order books and match to games
    try:
        kalshi_books = fetch_kalshi_cbb_markets()
        k_matched = match_kalshi_markets_to_games(scored_games, kalshi_books, is_maker=False)
    except Exception:
        k_matched = {}

    try:
        novig_books = fetch_novig_cbb_markets()
        nv_matched = match_novig_markets_to_games(scored_games, novig_books)
    except Exception:
        nv_matched = {}

    for g in scored_games:
        gid = int(g["game_id"])
        km = k_matched.get(gid) or {}
        nvm = nv_matched.get(gid) or {}
        g["kalshi_spread"] = km.get("spread_best")
        g["kalshi_total"] = km.get("total_best")
        g["novig_spread"] = nvm.get("spread_best")
        g["novig_total"] = nvm.get("total_best")

    # Sort top spread & total plays by best EV (preferring Kalshi/Novig exchange EV when present!)
    def _best_sp_ev(g: dict[str, Any]) -> float:
        vals = []
        if g.get("spread_rec"):
            vals.append(float(g["spread_rec"]["ev_110_pct"]))
        if g.get("kalshi_spread"):
            vals.append(float(g["kalshi_spread"]["net_ev_pct"]))
        if g.get("novig_spread"):
            vals.append(float(g["novig_spread"]["net_ev_pct"]))
        return max(vals) if vals else -99.0

    def _best_tot_ev(g: dict[str, Any]) -> float:
        vals = []
        if g.get("total_rec"):
            vals.append(float(g["total_rec"]["ev_110_pct"]))
        if g.get("kalshi_total"):
            vals.append(float(g["kalshi_total"]["net_ev_pct"]))
        if g.get("novig_total"):
            vals.append(float(g["novig_total"]["net_ev_pct"]))
        return max(vals) if vals else -99.0

    pregame = [g for g in scored_games if g.get("state") == "pre"]
    top_spreads = sorted([g for g in pregame if g.get("spread_rec") or g.get("kalshi_spread") or g.get("novig_spread")], key=_best_sp_ev, reverse=True)
    top_totals = sorted([g for g in pregame if g.get("total_rec") or g.get("kalshi_total") or g.get("novig_total")], key=_best_tot_ev, reverse=True)

    # Load latest backtest summary artifact if not explicitly passed
    bt_sum = backtest_summary
    if bt_sum is None:
        bt_p = ARTIFACTS_DIR / "backtest_summary.json"
        if bt_p.exists():
            try:
                bt_sum = json.loads(bt_p.read_text(encoding="utf-8"))
            except Exception:
                bt_sum = {}

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "slate_date": target_date,
        "dates_covered": dates_covered,
        "season": CURRENT_SEASON,
        "model_version": "CBB V1.2 — Point-in-Time Ridge AdjEM/Tempo + Four Factors + Shooting Luck + Blowout Sigma + Exact Layer-2 Live Anchoring + ESPN BPI",
        "rating_as_of": bundle.rating_state.as_of_date if bundle.rating_state else target_date,
        "n_games": len(scored_games),
        "n_pregame": len(pregame),
        "n_bpi_matched": len(bpi_map),
        "n_kalshi_matched": len(k_matched),
        "n_novig_matched": len(nv_matched),
        "l2_residual_params": l2_params,
        "games": scored_games,
        "top_spread_game_ids": [g["game_id"] for g in top_spreads[:20]],
        "top_total_game_ids": [g["game_id"] for g in top_totals[:20]],
        "backtest_summary": bt_sum or {},
    }
    (ARTIFACTS_DIR / "live_slate_latest.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload
