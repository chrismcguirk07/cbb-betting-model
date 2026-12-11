"""Configuration, paths, and NCAA Men's Division I Basketball domain constants."""

from __future__ import annotations

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
ARTIFACTS_DIR = DATA_DIR / "artifacts"
DASHBOARDS_DIR = ROOT_DIR / "dashboards"

for _d in (RAW_DIR, PROCESSED_DIR, ARTIFACTS_DIR, DASHBOARDS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# SportsDataverse Men's College Basketball Parquet release URLs
SDV_BASE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
SDV_SCHEDULE_URL = f"{SDV_BASE}/espn_mens_college_basketball_schedules/mbb_schedule_{{season}}.parquet"
SDV_TEAM_BOX_URL = f"{SDV_BASE}/espn_mens_college_basketball_team_boxscores/team_box_{{season}}.parquet"
SDV_PLAYER_BOX_URL = f"{SDV_BASE}/espn_mens_college_basketball_player_boxscores/player_box_{{season}}.parquet"

# Default multi-season training & walk-forward window (2021-2027)
# Seasons 2021-2022 provide deep team/conference/player priors; 2023-2027 have full ESPN odds.
DEFAULT_SEASONS: tuple[int, ...] = (2021, 2022, 2023, 2024, 2025, 2026, 2027)
ODDS_SEASONS: tuple[int, ...] = (2023, 2024, 2025, 2026, 2027)
CURRENT_SEASON: int = 2027  # 2026-27 NCAA Men's Basketball season

# NCAA Men's Basketball possession & efficiency constants (KenPom / Dean Oliver)
NCAA_FT_POSS_COEFF: float = 0.475
NCAA_REG_MINUTES: float = 40.0
NCAA_OT_MINUTES: float = 5.0
NCAA_LEAGUE_AVG_EFF: float = 104.0
NCAA_LEAGUE_AVG_TEMPO: float = 68.0
NCAA_LEAGUE_AVG_HCA: float = 3.4

# Default betting / risk management standards
DEFAULT_AMERICAN_ODDS: int = -110
DEFAULT_KELLY_FRACTION: float = 0.25
DEFAULT_MAX_BET_PCT: float = 0.025  # 2.5% bankroll cap per play
DEFAULT_MIN_EV_SPREAD: float = 0.025  # 2.5% minimum net EV
DEFAULT_MIN_EV_TOTAL: float = 0.025
