"""Tests for Men's CBB Spread/Total models, Kalshi matching, ESPN open-line parsing, and HTML dashboard."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import numpy as np
import pandas as pd

from cbb_model.dashboard import build_cbb_dashboard_html
from cbb_model.data.odds_loader import parse_espn_core_odds_items
from cbb_model.execution.kalshi import _match_event_ticker_to_game, match_kalshi_markets_to_games
from cbb_model.models.pricing import (
    ev_at_american_odds,
    fractional_kelly,
    kalshi_net_ev,
    margin_cover_probabilities,
    total_over_probabilities,
    wilson_ci,
)
from cbb_model.models.spreads_totals import CBBGameModel, SPREAD_FEATURES, TOTAL_FEATURES


def test_pricing_math_and_kelly_cap():
    p_h, p_a, p_push = margin_cover_probabilities(6.0, -3.5, 10.5)
    assert 0.55 < p_h < 0.65
    assert abs(p_h + p_a + p_push - 1.0) < 1e-9
    assert p_push == 0.0  # half-point spread has zero push mass

    p_h2, p_a2, p_push2 = margin_cover_probabilities(3.0, -3.0, 10.5)
    assert p_push2 > 0.02
    # margin_cover_probabilities returns conditional no-push probabilities (p_home + p_away = 1.0)
    assert abs(p_h2 + p_a2 - 1.0) < 1e-9

    p_ov, p_un, p_p3 = total_over_probabilities(150.0, 145.5, 14.0)
    assert p_ov > 0.60 and p_p3 == 0.0

    # Break-even at -110 is ~52.38%
    assert abs(ev_at_american_odds(0.52381, -110)) < 0.001
    # Conservative 0.25x Kelly capped at 2.5%
    assert 0.0 < fractional_kelly(0.58, -110) <= 0.025
    assert fractional_kelly(0.95, -110) == 0.025
    assert fractional_kelly(0.45, -110) == 0.0

    # Kalshi fee net EV
    assert kalshi_net_ev(0.60, 0.50, is_maker=False) > 0.14
    assert kalshi_net_ev(0.60, 0.50, is_maker=True) > kalshi_net_ev(0.60, 0.50, is_maker=False)

    lo, hi = wilson_ci(540, 1000)
    assert 0.50 < lo < 0.54 < hi < 0.58


def test_espn_odds_parser_rejects_live_odds_and_decimal_value_bug():
    items = [
        {
            "provider": {"name": "ESPN Bet - Live Odds"},
            "spread": -99.5,
            "overUnder": 210.5,
        },
        {
            "provider": {"name": "ESPN BET"},
            "spread": -4.5,
            "overUnder": 146.5,
            "homeTeamOdds": {
                "open": {"pointSpread": {"value": 2.0, "alternateDisplayValue": "-3.5"}},
                "close": {"pointSpread": {"value": 1.91, "alternateDisplayValue": "-4.5"}},
            },
            "open": {
                "total": {"value": 1.91, "alternateDisplayValue": "144.5"},
            },
            "close": {
                "total": {"value": 1.91, "alternateDisplayValue": "146.5"},
            },
        },
    ]
    rec = parse_espn_core_odds_items(401999999, 2027, items)
    assert rec is not None
    assert rec["provider"] == "ESPN BET"
    assert rec["open_home_spread"] == -3.5
    assert rec["close_home_spread"] == -4.5
    assert rec["open_total"] == 144.5
    assert rec["close_total"] == 146.5


def test_kalshi_ticker_and_market_matching():
    assert _match_event_ticker_to_game("KXNCAAMBSPREAD-26DEC11TENNPUR", "TENN", "PUR", "Tennessee", "Purdue")
    assert _match_event_ticker_to_game("KXNCAAMBTOTAL-26DEC11LAMORST", "LAM", "ORST", "Lamar", "Oregon St")

    games = [
        {
            "game_id": 401999111,
            "away_abbr": "TENN",
            "home_abbr": "PUR",
            "away_short": "Tennessee",
            "home_short": "Purdue",
            "away_name": "Tennessee Volunteers",
            "home_name": "Purdue Boilermakers",
            "model_margin": 4.5,
            "model_total": 142.0,
            "sigma_margin": 10.5,
            "sigma_total": 14.0,
        }
    ]
    books = {
        "spread": [
            {
                "ticker": "KXNCAAMBSPREAD-26DEC11TENNPUR-PUR2",
                "event_ticker": "KXNCAAMBSPREAD-26DEC11TENNPUR",
                "event_date": "2026-12-11",
                "title": "Purdue wins by over 1.5 Points?",
                "team_raw": "Purdue",
                "team_norm": "purdue",
                "strike": 1.5,
                "yes_bid": 0.51,
                "yes_ask": 0.53,
                "no_bid": 0.47,
                "no_ask": 0.49,
                "mid_yes": 0.52,
                "spread": 0.02,
                "volume": 200.0,
                "url": "https://kalshi.com/markets/kxncaambspread/mens-college-basketball-spread/kxncaambspread-26dec11tennpur",
            }
        ],
        "total": [
            {
                "ticker": "KXNCAAMBTOTAL-26DEC11TENNPUR-137",
                "event_ticker": "KXNCAAMBTOTAL-26DEC11TENNPUR",
                "event_date": "2026-12-11",
                "title": "Tennessee at Purdue: Total Points",
                "team_raw": "",
                "team_norm": "",
                "strike": 136.5,
                "yes_bid": 0.51,
                "yes_ask": 0.53,
                "no_bid": 0.47,
                "no_ask": 0.49,
                "mid_yes": 0.52,
                "spread": 0.02,
                "volume": 150.0,
                "url": "https://kalshi.com/markets/kxncaambtotal/mens-college-basketball-total/kxncaambtotal-26dec11tennpur",
            }
        ],
    }
    matched = match_kalshi_markets_to_games(games, books, is_maker=False)
    assert 401999111 in matched
    assert matched[401999111]["spread_best"]["label"] == "PUR -1.5"
    assert matched[401999111]["spread_best"]["net_ev_pct"] > 5.0
    assert matched[401999111]["total_best"]["label"] == "OVER 136.5"
    assert matched[401999111]["total_best"]["net_ev_pct"] > 5.0


def test_cbb_game_model_fit_predict_synthetic():
    rng = np.random.default_rng(42)
    n = 450
    all_cols = sorted(set(SPREAD_FEATURES) | set(TOTAL_FEATURES) | {"min_d1_gp"})
    data = {c: rng.normal(0.0, 1.0, size=n) for c in all_cols}
    data["kp_proj_margin"] = rng.normal(2.5, 9.0, size=n)
    data["kp_proj_total"] = rng.normal(145.0, 8.0, size=n)
    data["kp_proj_pace"] = rng.normal(68.0, 3.0, size=n)
    data["abs_kp_margin"] = np.abs(data["kp_proj_margin"])
    data["open_mkt_margin"] = data["kp_proj_margin"] + rng.normal(0.0, 1.8, size=n)
    data["open_mkt_total"] = data["kp_proj_total"] + rng.normal(0.0, 2.2, size=n)
    data["actual_margin"] = 0.7 * data["open_mkt_margin"] + 0.3 * data["kp_proj_margin"] + rng.normal(0.0, 10.0, size=n)
    data["actual_total"] = 0.7 * data["open_mkt_total"] + 0.3 * data["kp_proj_total"] + rng.normal(0.0, 13.5, size=n)
    data["season"] = np.where(np.arange(n) < 300, 2025, 2026)
    data["game_date"] = pd.date_range("2025-11-05", periods=n, freq="6h")
    data["game_id"] = np.arange(401000000, 401000000 + n)
    data["is_d1_game"] = True
    df = pd.DataFrame(data)

    m = CBBGameModel.fit(df.iloc[:350], mkt_margin_col="open_mkt_margin", mkt_total_col="open_mkt_total")
    out = m.predict_with_market(
        df.iloc[350:],
        home_spread=-df.iloc[350:]["open_mkt_margin"],
        market_total=df.iloc[350:]["open_mkt_total"],
    )
    assert len(out) == 100
    assert out["anchored_proj_margin"].notna().all()
    assert out["anchored_proj_total"].notna().all()
    assert (out["p_home_cover"].between(0.01, 0.99)).all()
    assert (out["p_over"].between(0.01, 0.99)).all()


def test_dashboard_html_renders_valid_js_and_unified_nav(tmp_path: Path):
    payload = {
        "generated_at": "2026-12-11T05:00:00Z",
        "slate_date": "2026-12-11",
        "dates_covered": ["2026-12-11"],
        "n_games": 1,
        "n_pregame": 1,
        "n_kalshi_matched": 0,
        "n_novig_matched": 0,
        "games": [],
        "backtest_summary": {},
    }
    out_file = tmp_path / "cbb.html"
    build_cbb_dashboard_html(payload, out_path=out_file)
    html = out_file.read_text(encoding="utf-8")
    assert 'href="/"' in html
    assert 'href="/nfl"' in html
    assert 'href="/cbb"' in html
    assert "/api/cbb/live" in html
    assert "/api/cbb/state" in html
    assert 'data-filter="bpi"' in html
    assert "bpiBadgeHtml" in html
    assert "top-split" in html
    assert "highConfSpreadsBody" in html
    assert "highConfTotalsBody" in html
    assert "teaserLegsList" in html
    assert "gamesGrid" in html
    assert "btn-push-alerts" in html
    assert "btn-novig-bulk-slip" in html
    assert "/styles.css?v=349" in html

    # Verify embedded JS parses cleanly with Node VM
    res = subprocess.run(
        [
            "node",
            "-e",
            (
                'const fs=require("fs"),vm=require("vm");'
                'const h=fs.readFileSync(process.argv[1],"utf8");'
                'const m=h.match(/<script>([\\s\\S]*?)<\\/script>/);'
                'if(!m) throw new Error("No script");'
                "new vm.Script(m[1]);"
            ),
            str(out_file),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr


def test_bpi_parser_and_consensus_gate():
    from cbb_model.data.bpi_loader import parse_espn_predictor_json
    from cbb_model.predict import _bpi_consensus_status

    sample = {
        "homeTeam": {
            "statistics": [
                {"name": "teamPredMov", "value": 6.2},
                {"name": "teamPredWinPct", "value": 71.4},
                {"name": "matchupQuality", "value": 78.5},
            ]
        }
    }
    parsed = parse_espn_predictor_json(401999111, 2027, sample)
    assert parsed is not None
    assert parsed["bpi_home_mov"] == 6.2
    assert abs(parsed["bpi_home_win_prob"] - 0.714) < 1e-5
    assert parsed["bpi_matchup_quality"] == 78.5

    # Market has home -3.5 (mkt_margin = +3.5), BPI says home +6.2 -> +2.7 pts toward HOME -> STRONG AGREE
    st, ed = _bpi_consensus_status(bpi_home_mov=6.2, home_spread=-3.5, pick_home=True)
    assert st == "STRONG AGREE" and ed == 2.7

    # Picking AWAY +3.5 when BPI loves home by +6.2 -> -2.7 pts -> TRAP
    st2, ed2 = _bpi_consensus_status(bpi_home_mov=6.2, home_spread=-3.5, pick_home=False)
    assert st2 == "TRAP" and ed2 == -2.7

    # Missing BPI
    st3, ed3 = _bpi_consensus_status(bpi_home_mov=None, home_spread=-3.5, pick_home=True)
    assert st3 == "NO BPI" and ed3 is None

