# NCAA Men's College Basketball Quantitative Betting Model (Spreads & Over/Unders)

Strictly leakage-free, point-in-time quantitative pricing engine for **all NCAA Division I Men's Basketball** spreads and over/unders — engineered for **Kalshi (`KXNCAAMBSPREAD`, `KXNCAAMBTOTAL`)** and **Novig (`NCAAB`)** execution with Opening→Closing CLV tracking and conservative `0.25x` fractional Kelly sizing (capped at `2.5%` bankroll).

Live dashboard tab: `https://nba-prop-model-production.up.railway.app/cbb` (unified `NBA | NFL | CBB` Edge Desk switcher).

## Architecture (Zero Leakage Guaranteed)

1. **Point-in-Time Opponent-Adjusted Ridge Engine (`src/cbb_model/features/ratings.py`):**
   - Solves sparse time-decayed Ridge regression (`game_date < target_date`) across all ~365 D1 teams with prior-season & conference Bayesian shrinkage.
   - Outputs KenPom/Torvik-style `AdjO`, `AdjD`, `AdjEM`, `AdjT` (40-min OT-normalized tempo), opponent-adjusted Four Factors (`eFG%`, `TOV%`, `ORB%`), point-in-time `SOS`, and endogenously solved season Home Court Advantage.
   - Masks non-D1 buy games from opponent-adjusted ratings and lagged rolling windows.
2. **Basketball Physics & Market-Inefficiency Features (`src/cbb_model/features/efficiency.py`, `dataset.py`):**
   - Strictly `.shift(1)` lagged EWM5 / EWM12 Four Factors, foul rate, 3PA rate, fastbreak/paint share.
   - **Shooting-luck regression:** 3P%, Opponent 3P%, FT%, and Pythagorean close-game win luck.
   - **Schedule & venue physics:** Rest days, B2B/MTE multi-game tournament fatigue, 7-day game density, road-trip streaks, neutral-site adjustments, and **high-altitude venues (≥ 4,000 ft)** — empirically verified at `+2.25 pts` vs opening totals (`+1.87 pts` vs closing totals across `823` high-altitude games).
3. **Dual-Layer Modeling Engine (`src/cbb_model/models/spreads_totals.py`):**
   - **Layer 1 (Market-Free Originating Ensemble):** Ridge + Huber + Shallow Regularized LightGBM.
   - **Layer 2 (Pruned Market-Residual + Dynamic Volatility):** Regularized Ridge + Huber predicting `(actual - market_line)` with pace-scaled heteroscedastic Student-t (`df=10`) push-aware probabilities.
4. **Pre-Game ESPN BPI Consensus Confirmation & Trap-Rejection Gate (`src/cbb_model/data/bpi_loader.py`):**
   - Pulls strictly pre-game ESPN Core `predictor` (`teamPredMov`, `matchupQuality` — `99.91%` historical coverage across `27,167` D1 games `2023–2027`, incorporating preseason transfer-portal & recruiting priors).
   - **Ablation finding:** Stuffing BPI directly into the spread regression improved raw MAE (`9.215 -> 9.077`) but fired on `+1,003` marginal bets, diluting `-110` ROI (`+2.44% -> +1.75%`). Using BPI instead as a **Consensus Confirmation & Trap Filter** on top of clean V1 signals boosts Spread `EV ≥ 2.5%` from `53.66%` ATS (`+2.44%`) to **`56.13%` ATS (`+7.15%` `-110` / `+12.25%` `0%`, `+0.80–1.08 pts` CLV, 4/4 seasons)** while downgrading `⚠ BPI TRAP` plays (`51.05%` ATS, `-2.54%`) to `LEAN`.
5. **Live Exchange Pricing (`src/cbb_model/execution/`):**
   - **Kalshi (`KXNCAAMBSPREAD` & `KXNCAAMBTOTAL`)** fee-adjusted net EV across liquid binary rungs.
   - **Novig V3 (`NCAAB`)** 0%-vig order-book pricing & direct event deep links.
   - **ESPN Live Scoreboard Open→Current Steam Tracking:** `FRESH LINE`, `STEAMING`, `STEAMED`, and `REVERSE MOVE` badges.

## 4-Season Strict Walk-Forward Backtest (`2024–2027`, `18,935` OOF Games)

Monthly expanding-window walk-forward validation across 4 seasons (`2024`, `2025`, `2026`, `2027 YTD`). Opening and closing markets are evaluated strictly separately; corrupted ESPN inverted-sign opening lines (`~0.7%`) are scrubbed before evaluation.

### 1. Opening-Line Performance & True Open → Close CLV (Primary Edge)

| Market | EV Bucket | Bets (`W-L`) | Win Rate (`95% CI`) | ROI (`-110`) | ROI (`0% Exch`) | Open→Close CLV (`% Beat Close`) | Brier |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Spreads** | `EV ≥ 0%` | 9,204 (`4841-4363`) | `52.60%` (`51.6–53.6%`) | `+0.41%` | `+5.19%` | `+0.357 pts` (`63.0%`) | `0.2499` |
| **Spreads** | `EV ≥ 2.5%` | 5,673 (`3044-2629`) | **`53.66%`** (`52.4–55.0%`) | **`+2.44%`** | **`+7.32%`** | **`+0.448 pts` (`66.0%`)** | `0.2496` |
| **Spreads** | `EV ≥ 4.0%` | 4,084 (`2186-1898`) | `53.53%` (`52.0–55.1%`) | `+2.19%` | `+7.05%` | `+0.490 pts` (`67.3%`) | `0.2500` |
| **Spreads + BPI Gate** | **`BPI Strong Agree (≥+1.5)`** | **1,502 (`843-659`)** | **`56.13%`** (`53.6–58.6%`) | **`+7.15%`** | **`+12.25%`** | **`+0.795 pts` (`73.6%`)** | **`0.2469`** |
| **Spreads + BPI Gate** | **`Pure 2025–27 BPI Strong`** | **924 (`517-407`)** | **`55.95%`** (`52.7–59.1%`) | **`+6.82%`** | **`+11.90%`** | **`+1.077 pts` (`79.6%`)** | **`0.2476`** |
| **Spreads + BPI Gate** | `BPI Agrees (>0)` | 2,681 (`1463-1218`) | **`54.57%`** (`52.7–56.5%`) | **`+4.18%`** | **`+9.14%`** | **`+0.676 pts` (`71.8%`)** | `0.2481` |
| **Spreads + BPI Gate** | `⚠ BPI Trap (≤-2.5)` *(filtered)* | 999 (`510-489`) | `51.05%` (`48.0–54.1%`) | `-2.54%` | `+2.10%` | `+0.094 pts` (`54.4%`) | `0.2524` |
| **Over/Unders** | `EV ≥ 0%` | 11,037 (`5875-5162`) | `53.23%` (`52.3–54.2%`) | `+1.62%` | `+6.46%` | `+0.806 pts` (`66.5%`) | `0.2496` |
| **Over/Unders** | `EV ≥ 2.5%` | 7,697 (`4135-3562`) | **`53.72%`** (`52.6–54.8%`) | **`+2.56%`** | **`+7.44%`** | **`+0.928 pts` (`68.7%`)** | `0.2496` |
| **Over/Unders** | `EV ≥ 6.0%` | 4,231 (`2283-1948`) | **`53.96%`** (`52.5–55.5%`) | **`+3.01%`** | **`+7.92%`** | **`+1.116 pts` (`70.9%`)** | `0.2501` |

### 2. Accuracy & Honest Closing-Line Benchmark

| Benchmark | Sample | MAE | RMSE / Win% | Takeaway |
| :--- | ---: | ---: | ---: | :--- |
| **Spread — Model Anchored vs Open** | 18,935 | `8.968` | `11.338` | Beats Vegas Open RMSE (`11.345`) |
| **Spread — Vegas Closing** | 18,923 | `8.902` | `11.259` | Efficient tipoff line |
| **Total — Model Anchored vs Open** | 18,935 | `13.147` | `16.719` | Beats Vegas Open MAE (`13.154`) & RMSE (`16.740`) |
| **Total — Vegas Closing** | 18,927 | `12.994` | `16.568` | Efficient tipoff line |
| **Spreads vs Closing Line (`EV ≥ 2.5%`)** | 3,394 | — | `52.65%` (`+0.52%` `-110` / `+5.30%` `0%`) | Thin at `-110`; positive on `0%` exchanges |
| **Totals vs Closing Line (`EV ≥ 2.5%`)** | 6,659 | — | `51.45%` (`-1.78%` `-110` / `+2.90%` `0%`) | Tipoff totals absorb ~80% of steam — attack `FRESH LINE` & Kalshi/Novig lag! |

### 3. Conference Tier Split (`EV ≥ 2.5%` vs Open)
- **High-Major:** Spreads `54.14%` (`+3.36%` `-110` / `+8.28%` `0%`, CLV `+0.55 pts`, `N=857`) · Totals `53.15%` (`+1.47%` `-110` / `+6.30%` `0%`, CLV `+1.21 pts`, `N=1,381`)
- **Mid/Low-Major:** Spreads `54.01%` (`+3.12%` `-110` / `+8.03%` `0%`, CLV `+0.38 pts`, `N=3,649`) · Totals `54.34%` (`+3.74%` `-110` / `+8.68%` `0%`, CLV `+0.89 pts`, `N=5,173`)

## Quick Start

```bash
# 1. Ingest/refresh SportsDataverse MBB boxscores & ESPN historical odds
PYTHONPATH=src python3 -m cbb_model.cli ingest --refresh-current

# 2. Run strict 4-season walk-forward backtest
PYTHONPATH=src python3 -m cbb_model.cli backtest

# 3. Score today's & tomorrow's D1 slate + build interactive Edge Desk HTML
PYTHONPATH=src python3 -m cbb_model.cli dashboard

# 4. Sync to live Railway web app (/cbb)
bash scripts/sync_and_deploy_cbb_dash.sh

# 5. Run unit & anti-leakage test suite
PYTHONPATH=src pytest -q
```
