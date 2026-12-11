"""CLI entrypoint for NCAA Men's College Basketball Betting Model."""

from __future__ import annotations

import argparse
import json

from cbb_model.backtest.walk_forward import run_walk_forward_backtest
from cbb_model.config import ARTIFACTS_DIR, DASHBOARDS_DIR, DEFAULT_SEASONS, ODDS_SEASONS
from cbb_model.data.loader import load_player_boxscores, load_schedules, load_team_boxscores
from cbb_model.data.odds_loader import fetch_season_odds, load_historical_odds
from cbb_model.features.dataset import build_modeling_dataset
from cbb_model.predict import build_live_cbb_slate


def main() -> None:
    parser = argparse.ArgumentParser(description="NCAA Men's D1 CBB Spreads & Over/Unders Quantitative Model")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ing = sub.add_parser("ingest", help="Download/refresh SportsDataverse MBB boxscores & ESPN historical odds")
    p_ing.add_argument("--refresh-current", action="store_true", help="Force refresh current season Parquet files")
    p_ing.add_argument("--workers", type=int, default=40)

    p_bt = sub.add_parser("backtest", help="Run strict multi-season expanding-window walk-forward backtest")
    p_bt.add_argument("--seasons", nargs="+", type=int, default=[2024, 2025, 2026, 2027])

    p_pr = sub.add_parser("predict", help="Score today's NCAA D1 Men's slate + live Kalshi/Novig/ESPN odds")
    p_pr.add_argument("--date", type=str, default=None, help="Target date YYYY-MM-DD (default today ET)")
    p_pr.add_argument("--refresh-current", action="store_true")

    p_db = sub.add_parser("dashboard", help="Build live self-contained CBB Edge Desk HTML dashboard")
    p_db.add_argument("--date", type=str, default=None)
    p_db.add_argument("--refresh-current", action="store_true")
    p_db.add_argument("--out", type=str, default=str(DASHBOARDS_DIR / "cbb_dashboard.html"))

    args = parser.parse_args()

    if args.cmd == "ingest":
        sched = load_schedules(DEFAULT_SEASONS, refresh_current=args.refresh_current)
        tbox = load_team_boxscores(DEFAULT_SEASONS, refresh_current=args.refresh_current)
        load_player_boxscores(DEFAULT_SEASONS, refresh_current=args.refresh_current)
        for yr in sorted(ODDS_SEASONS, reverse=True):
            sub_s = sched[sched["season"] == yr]
            if "status_type_completed" in sub_s.columns:
                sub_s = sub_s[sub_s["status_type_completed"] == True]
            valid_gids = set(tbox[tbox["season"] == yr]["game_id"].unique())
            gids = [int(g) for g in sub_s["game_id"].unique() if int(g) in valid_gids]
            fetch_season_odds(yr, gids, max_workers=args.workers)
        print("Ingest complete.")
    elif args.cmd == "backtest":
        sched = load_schedules(DEFAULT_SEASONS)
        tbox = load_team_boxscores(DEFAULT_SEASONS)
        odds = load_historical_odds(ODDS_SEASONS)
        bundle = build_modeling_dataset(sched, tbox, odds_df=odds, player_box=None)
        _, summary = run_walk_forward_backtest(bundle.games_df, eval_seasons=tuple(args.seasons))
        (ARTIFACTS_DIR / "backtest_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(json.dumps(summary, indent=2))
    elif args.cmd == "predict":
        payload = build_live_cbb_slate(date_str=args.date, refresh_current=args.refresh_current)
        print(f"Scored {payload['n_games']} games ({payload['n_pregame']} pregame) | Kalshi={payload['n_kalshi_matched']} | Novig={payload['n_novig_matched']}")
    elif args.cmd == "dashboard":
        from cbb_model.dashboard import build_cbb_dashboard_html

        payload = build_live_cbb_slate(date_str=args.date, refresh_current=args.refresh_current)
        out_p = build_cbb_dashboard_html(payload, out_path=args.out)
        print(f"Wrote CBB dashboard -> {out_p}")


if __name__ == "__main__":
    main()
