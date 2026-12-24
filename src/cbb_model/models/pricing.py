"""Probability conversion, devigging, Kalshi/Novig exchange pricing, Kelly sizing & statistical CIs."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.stats import norm, t as student_t

from cbb_model.config import DEFAULT_AMERICAN_ODDS, DEFAULT_KELLY_FRACTION, DEFAULT_MAX_BET_PCT


def american_to_decimal(odds: int | float) -> float:
    o = float(odds)
    if o < 0:
        return 1.0 + 100.0 / abs(o)
    return 1.0 + o / 100.0


def american_to_implied(odds: int | float | None) -> float | None:
    if odds is None:
        return None
    try:
        o = float(odds)
    except (TypeError, ValueError):
        return None
    if -100.0 < o < 100.0:
        return None
    if o < 0:
        return (-o) / (-o + 100.0)
    return 100.0 / (o + 100.0)


def prob_to_american(prob: float | None) -> int | None:
    if prob is None:
        return None
    p = min(max(float(prob), 0.005), 0.995)
    if p >= 0.5:
        return int(round(-100.0 * p / (1.0 - p)))
    return int(round(100.0 * (1.0 - p) / p))


def kalshi_fee_per_contract(price: float, *, is_maker: bool = False) -> float:
    """Kalshi fee formula per $1 binary contract: ceil to next cent of maker 0.0175*p*(1-p) or taker 0.07*p*(1-p)."""
    p = min(max(float(price), 0.01), 0.99)
    coeff = 0.0175 if is_maker else 0.07
    return math.ceil(coeff * p * (1.0 - p) * 100.0 - 1e-12) / 100.0


def novig_fee_per_contract(price: float, *, is_maker: bool = False) -> float:
    """Novig pre-game straight taker fee: 3% * p * (1 - p) per $1 contract."""
    if is_maker:
        return 0.0
    p = min(max(float(price), 0.01), 0.99)
    return 0.03 * p * (1.0 - p)


def kalshi_net_ev(model_prob: float, ask_price: float, *, is_maker: bool = False) -> float:
    """Net expected return on stake (`EV / cost`) for buying a Kalshi binary contract at `ask_price`."""
    p = min(max(float(model_prob), 0.001), 0.999)
    px = min(max(float(ask_price), 0.01), 0.99)
    fee = kalshi_fee_per_contract(px, is_maker=is_maker)
    cost = px + fee
    return (p - cost) / max(cost, 1e-6)


def ev_at_american_odds(win_prob: float, odds: int | float = DEFAULT_AMERICAN_ODDS) -> float:
    """Net expected value per $1 staked at American odds (ignoring pushes when win_prob is no-push win prob)."""
    dec = american_to_decimal(odds)
    return float(win_prob) * dec - 1.0


def fractional_kelly(
    win_prob: float,
    odds: int | float = DEFAULT_AMERICAN_ODDS,
    *,
    fraction: float = DEFAULT_KELLY_FRACTION,
    max_bet_pct: float = DEFAULT_MAX_BET_PCT,
) -> float:
    """Conservative fractional Kelly stake as fraction of bankroll (default 0.25x Kelly, capped at 2.5%)."""
    p = min(max(float(win_prob), 0.001), 0.999)
    b = american_to_decimal(odds) - 1.0
    if b <= 0:
        return 0.0
    full_k = (p * b - (1.0 - p)) / b
    if full_k <= 0:
        return 0.0
    return float(min(full_k * fraction, max_bet_pct))


def fractional_kelly_binary(
    win_prob: float,
    entry_cost: float,
    *,
    fraction: float = DEFAULT_KELLY_FRACTION,
    max_bet_pct: float = DEFAULT_MAX_BET_PCT,
) -> float:
    """Conservative fractional Kelly stake for binary exchange contracts (Kalshi/Novig) costing `entry_cost`."""
    p = min(max(float(win_prob), 0.001), 0.999)
    c = min(max(float(entry_cost), 0.02), 0.98)
    b = (1.0 - c) / c
    full_k = (p * b - (1.0 - p)) / b
    if full_k <= 0:
        return 0.0
    return float(min(full_k * fraction, max_bet_pct))


def margin_cover_probabilities(
    proj_margin: float | np.ndarray,
    home_spread: float | np.ndarray,
    sigma: float | np.ndarray = 10.6,
    *,
    df_t: float | None = 14.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute `(p_home_cover, p_away_cover, p_push)` using continuity-corrected integer scoring distribution.

    Note: In Men's CBB, overtime guarantees `margin != 0`, and integer spreads (e.g. `-4.0`) can push
    when `actual_margin == -home_spread`. Half-point spreads (e.g. `-4.5`) have zero push probability.
    """
    mu = np.asarray(proj_margin, dtype=np.float64)
    sp = np.asarray(home_spread, dtype=np.float64)
    sd = np.maximum(np.asarray(sigma, dtype=np.float64), 3.0)
    target = -sp  # Home covers if actual_margin > target

    def _cdf(z: np.ndarray) -> np.ndarray:
        if df_t is not None and df_t > 2.0:
            # Scale Student-t so its variance matches sd^2 exactly
            scale_adj = math.sqrt((df_t - 2.0) / df_t)
            return student_t.cdf(z / scale_adj, df=df_t)
        return norm.cdf(z)

    is_int = np.abs(target - np.round(target)) < 1e-6
    hi_cut = np.where(is_int, target + 0.5, target)
    lo_cut = np.where(is_int, target - 0.5, target)

    p_home = 1.0 - _cdf((hi_cut - mu) / sd)
    p_away = _cdf((lo_cut - mu) / sd)
    p_push = np.clip(1.0 - p_home - p_away, 0.0, 0.25)

    # Conditional no-push win probabilities (used for EV & Kelly grading since pushes refund stake!)
    denom = np.maximum(p_home + p_away, 1e-6)
    p_home_nopush = np.clip(p_home / denom, 0.005, 0.995)
    p_away_nopush = np.clip(p_away / denom, 0.005, 0.995)
    return p_home_nopush, p_away_nopush, p_push


def total_over_probabilities(
    proj_total: float | np.ndarray,
    market_total: float | np.ndarray,
    sigma: float | np.ndarray = 13.4,
    *,
    df_t: float | None = 12.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute `(p_over_nopush, p_under_nopush, p_push)` with Student-t tails (captures CBB OT right tail!)."""
    mu = np.asarray(proj_total, dtype=np.float64)
    line = np.asarray(market_total, dtype=np.float64)
    sd = np.maximum(np.asarray(sigma, dtype=np.float64), 4.0)

    def _cdf(z: np.ndarray) -> np.ndarray:
        if df_t is not None and df_t > 2.0:
            scale_adj = math.sqrt((df_t - 2.0) / df_t)
            return student_t.cdf(z / scale_adj, df=df_t)
        return norm.cdf(z)

    is_int = np.abs(line - np.round(line)) < 1e-6
    hi_cut = np.where(is_int, line + 0.5, line)
    lo_cut = np.where(is_int, line - 0.5, line)

    p_over = 1.0 - _cdf((hi_cut - mu) / sd)
    p_under = _cdf((lo_cut - mu) / sd)
    p_push = np.clip(1.0 - p_over - p_under, 0.0, 0.25)

    denom = np.maximum(p_over + p_under, 1e-6)
    return np.clip(p_over / denom, 0.005, 0.995), np.clip(p_under / denom, 0.005, 0.995), p_push


def wilson_ci(wins: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score confidence interval for binary win rate."""
    if n <= 0:
        return 0.0, 0.0
    p = wins / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def roi_at_odds(wins: int, losses: int, odds: int | float = -110) -> float:
    """Flat-stake ROI across graded non-push bets at given American odds (0% exchange => odds=+100)."""
    n = wins + losses
    if n <= 0:
        return 0.0
    dec = american_to_decimal(odds)
    profit = wins * (dec - 1.0) - losses * 1.0
    return round(profit / n, 4)


def brier_score(probs: np.ndarray, outcomes: np.ndarray) -> float:
    p = np.asarray(probs, dtype=np.float64)
    y = np.asarray(outcomes, dtype=np.float64)
    mask = np.isfinite(p) & np.isfinite(y)
    if not np.any(mask):
        return float("nan")
    return round(float(np.mean((p[mask] - y[mask]) ** 2)), 5)
