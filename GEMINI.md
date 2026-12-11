# Men's College Basketball Betting Model — Workspace Rules

## 1. Anti-Leakage & Temporal Integrity (Non-Negotiable)
- **Never use random splits** (`train_test_split`, `KFold`) on college basketball games.
- **Strict walk-forward temporal validation:** for any target `(season, game_date)`, opponent-adjusted Ridge ratings, rolling Four Factors, shooting regression stats, and model fits MUST use ONLY games with strictly earlier dates (`train_date < game_date`).
- **Keep opening vs. closing lines distinct:** never feed a closing line into a model evaluated against an opening line.
- **Exclude non-D1 buy/exhibition games** from team efficiency ratings so beating a D3 school by 55 never distorts D1 power ratings.
- **Adjust overtime games to 40-minute regulation pace** in rolling team efficiency/tempo features, while always grading bets against actual final scores (including OT).

## 2. Evaluation Standards
Every backtest MUST report:
1. Sample size (games, bets, seasons covered)
2. Prediction accuracy (MAE & RMSE vs actual margin/total and vs Vegas lines)
3. **Opening -> Closing Line Value (CLV)** on all games with both open and close lines
4. **Vig-adjusted ROI** at standard `-110` (52.38% breakeven) AND exchange pricing (`0%` maker / `-102` taker)
5. Calibration / Brier score and 95% Wilson confidence intervals across edge buckets

## 3. Sizing & Deployment
- Default to conservative **0.25x fractional Kelly sizing capped at 2.5% bankroll per bet**.
- Sync rebuilt `cbb.html` to `/home/antigravity/chrismcguirk07/nba-prop-model/src/nba_props/web/static/cbb.html` and deploy to Railway production (`https://nba-prop-model-production.up.railway.app/cbb`) whenever dashboard changes are made.
