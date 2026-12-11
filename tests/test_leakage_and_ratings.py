"""Anti-leakage, point-in-time ratings, ESPN odds parser, and Kalshi matching unit tests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from cbb_model.data.odds_loader import parse_espn_core_odds_items
from cbb_model.data.venues import normalize_cbb_team_key, venue_elevation_ft
from cbb_model.features.ratings import compute_walkforward_opponent_adjusted_ratings
from cbb_model.models.pricing import (
    ev_at_american_odds,
    fractional_kelly,
    kalshi_net_ev,
    margin_cover_probabilities,
    total_over_probabilities,
)


def test_espn_odds_parser_rejects_live_odds_and_handles_espn_bet_decimal_value() -> None:
    items = [
        {
            "provider": {"name": "ESPN Bet - Live Odds"},
            "spread": 6.5,
            "overUnder": 172.5,
            "homeTeamOdds": {"open": {"pointSpread": {"alternateDisplayValue": "-1.5"}}},
        },
        {
            "provider": {"name": "ESPN BET"},
            "spread": -1.5,
            "overUnder": 174.5,
            "overOdds": -110,
            "underOdds": -110,
            "homeTeamOdds": {
                "spreadOdds": -120,
                "open": {"pointSpread": {"value": 2.0, "alternateDisplayValue": "-2.5", "american": "-2.5"}},
                "close": {"pointSpread": {"alternateDisplayValue": "-1.5", "american": "-1.5"}},
            },
            "open": {"total": {"value": 1.952, "alternateDisplayValue": "172.5"}},
            "close": {"total": {"alternateDisplayValue": "174.5"}},
        },
    ]
    rec = parse_espn_core_odds_items(401708390, 2025, items)
    assert rec is not None
    assert rec["provider"] == "ESPN BET"
    assert rec["open_home_spread"] == pytest.approx(-2.5)
    assert rec["close_home_spread"] == pytest.approx(-1.5)
    assert rec["open_total"] == pytest.approx(172.5)
    assert rec["close_total"] == pytest.approx(174.5)
    assert rec["n_providers"] == 1  # Live Odds provider MUST be excluded!


def test_point_in_time_ratings_strictly_exclude_same_day_and_future_games() -> None:
    """Modifying a game's score on Day 2 MUST NOT change Day 1 or Day 2 pre-game ratings!"""
    rows = []
    # Build 20 synthetic games across 4 days among 6 teams
    dates = ["2025-11-10", "2025-11-12", "2025-11-14", "2025-11-16"]
    gid = 1
    for d_idx, dt in enumerate(dates):
        for pair in ((1, 2), (3, 4), (5, 6), (1, 3), (2, 5)):
            h, a = pair if d_idx % 2 == 0 else (pair[1], pair[0])
            rows.append(
                {
                    "game_id": gid,
                    "season": 2025,
                    "game_date": pd.Timestamp(dt),
                    "home_team_id": h,
                    "away_team_id": a,
                    "neutral_site": False,
                    "home_conf_id": 2,
                    "away_conf_id": 2,
                    "home_off_rtg": 112.0 if h in (1, 3) else 96.0,
                    "away_off_rtg": 110.0 if a in (1, 3) else 95.0,
                    "pace_40": 70.0 if h == 1 else 65.0,
                    "home_efg": 0.54,
                    "away_efg": 0.49,
                    "home_tov_pct": 0.16,
                    "away_tov_pct": 0.18,
                    "home_orb_pct": 0.31,
                    "away_orb_pct": 0.27,
                    "is_d1_game": True,
                }
            )
            gid += 1

    df1 = pd.DataFrame(rows)
    df2 = df1.copy()
    # Massively perturb Day 3 & Day 4 scores
    df2.loc[df2["game_date"] >= pd.Timestamp("2025-11-14"), "home_off_rtg"] = 160.0
    df2.loc[df2["game_date"] >= pd.Timestamp("2025-11-14"), "pace_40"] = 90.0

    r1, _ = compute_walkforward_opponent_adjusted_ratings(df1)
    r2, _ = compute_walkforward_opponent_adjusted_ratings(df2)

    m1 = r1.merge(df1[["game_id", "game_date"]], on="game_id")
    m2 = r2.merge(df2[["game_id", "game_date"]], on="game_id")

    # Pre-game ratings on Day 1, Day 2, AND Day 3 MUST be 100.0% identical (Day 3 cannot see Day 3 scores!)
    early1 = m1[m1["game_date"] <= pd.Timestamp("2025-11-14")].sort_values("game_id")
    early2 = m2[m2["game_date"] <= pd.Timestamp("2025-11-14")].sort_values("game_id")
    assert np.allclose(early1["home_adj_em"].values, early2["home_adj_em"].values, atol=1e-9)
    assert np.allclose(early1["kp_proj_total"].values, early2["kp_proj_total"].values, atol=1e-9)

    # Day 4 ratings SHOULD differ because Day 3 is strictly prior to Day 4!
    late1 = m1[m1["game_date"] == pd.Timestamp("2025-11-16")].sort_values("game_id")
    late2 = m2[m2["game_date"] == pd.Timestamp("2025-11-16")].sort_values("game_id")
    assert not np.allclose(late1["home_adj_em"].values, late2["home_adj_em"].values, atol=1e-3)


def test_pricing_push_correction_kelly_and_venues() -> None:
    # Half-point spread => zero push probability; exact match gives 50/50
    ph, pa, pp = margin_cover_probabilities(5.5, -5.5, 10.5)
    assert float(pp) == pytest.approx(0.0, abs=1e-6)
    assert float(ph) == pytest.approx(0.5, abs=1e-4)

    # Integer spread => positive push mass, conditional no-push still sums to 1.0
    ph_i, pa_i, pp_i = margin_cover_probabilities(5.0, -5.0, 10.5)
    assert float(pp_i) > 0.02
    assert float(ph_i + pa_i) == pytest.approx(1.0, abs=1e-6)

    # Over/Under pricing
    po, pu, _ = total_over_probabilities(152.0, 145.5, 13.0)
    assert float(po) > 0.65 and float(pu) < 0.35

    # Kelly capped at 2.5%
    assert 0.0 < fractional_kelly(0.58, -110) <= 0.025
    assert fractional_kelly(0.50, -110) == 0.0
    assert ev_at_american_odds(0.5238, -110) == pytest.approx(0.0, abs=1e-3)
    assert kalshi_net_ev(0.60, 0.50, is_maker=False) > 0.14

    # Altitude & team normalization
    assert venue_elevation_ft("Laramie", "WY") >= 7000.0
    assert venue_elevation_ft("Durham", "NC") == 0.0
    assert normalize_cbb_team_key("UConn Huskies") == "connecticut"
    assert normalize_cbb_team_key("St. John's") == "saint johns"
