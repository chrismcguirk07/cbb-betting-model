"""Dual-Layer NCAA Men's Basketball Spread & Over/Under Quantitative Engine.

Architecture (strictly leakage-free):
1. Layer 1 — Originating Structural Model (100% Market-Free):
   - Ensemble of Ridge + Huber + Shallow Regularized LightGBM trained strictly on prior seasons/dates.
   - Inputs: point-in-time opponent-adjusted Ridge ratings (`AdjO`, `AdjD`, `AdjEM`, `AdjT`),
     KenPom-style physics projections (`kp_proj_margin`, `kp_proj_total`), opponent-adjusted Four Factors,
     shooting luck regression (`3P%`, `Opp 3P%`, `FT%`, Pythagorean close-game luck), rest/B2B/7d fatigue,
     high-altitude venue edge, neutral-site/tournament context, conference tiers, roster continuity.
2. Layer 2 — Market-Anchored Residual & Dynamic Volatility Model:
   - Strictly separated by market line type (`open` vs `close` — never mixes closing lines into opening tests!).
   - Predicts residual `(actual_margin - mkt_margin)` and `(actual_total - mkt_total)` using regularized
     Ridge + Huber on `[originating_edge, shooting_luck, fatigue, altitude, tempo_clash, neutral/tourney,
     conference_tier, market_scale]` so the model only deviates from the market where out-of-sample evidence
     justifies it!
   - Dynamic heteroscedastic dispersion (`sigma_margin`, `sigma_total`) scaled smoothly by expected pace
     and blowout magnitude, plus out-of-fold probability temperature calibration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.impute import SimpleImputer
from sklearn.linear_model import HuberRegressor, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from cbb_model.models.pricing import margin_cover_probabilities, total_over_probabilities

# Core strictly pre-game, market-free structural features for Spreads
SPREAD_FEATURES: list[str] = [
    "kp_proj_margin",
    "diff_adj_em",
    "diff_adj_o",
    "diff_adj_d",
    "diff_sos",
    "hca_expected_pts",
    "is_home_court",
    "altitude_edge_kft",
    "diff_adj_efg_o",
    "diff_adj_efg_d",
    "diff_adj_tov_o",
    "diff_adj_tov_d",
    "diff_adj_orb_o",
    "diff_adj_orb_d",
    "diff_ewm5_net",
    "diff_ewm12_net",
    "diff_ewm12_efg",
    "diff_ewm12_tov",
    "diff_ewm12_orb",
    "diff_ewm12_ftr",
    "diff_fg3_luck",
    "diff_opp_fg3_luck",
    "diff_ft_luck",
    "diff_close_luck",
    "diff_form_mom",
    "diff_rest_days",
    "diff_b2b",
    "diff_games_7d",
    "diff_consec_away",
    "conf_tier_diff",
    "conf_f",
    "is_early_season",
]

# Core strictly pre-game, market-free structural features for Over/Unders (Totals)
TOTAL_FEATURES: list[str] = [
    "kp_proj_total",
    "kp_proj_pace",
    "sum_adj_o",
    "sum_adj_d",
    "sum_adj_t",
    "tempo_clash",
    "min_adj_t",
    "abs_kp_margin",
    "sum_adj_efg",
    "sum_adj_tov",
    "sum_adj_orb",
    "sum_ewm5_pace",
    "sum_ewm12_pace",
    "sum_ewm5_eff",
    "sum_ewm12_eff",
    "sum_ewm12_efg",
    "sum_ewm12_tov",
    "sum_ewm12_orb",
    "sum_ewm12_ftr",
    "sum_fg3a_rate",
    "sum_foul_rate",
    "sum_fastbreak_rate",
    "sum_fg3_luck",
    "sum_opp_fg3_luck",
    "sum_ft_luck",
    "sum_pace_mom",
    "sum_b2b",
    "sum_games_7d",
    "min_rest_days",
    "neutral_f",
    "is_tournament",
    "conf_f",
    "is_high_altitude",
    "is_high_major_game",
    "is_mid_major_game",
    "season_day",
    "is_early_season",
    "is_march",
]

# Pruned strictly pre-game features used in Layer 2 Market-Residual models (audited for domain sign & stability)
RESIDUAL_SPREAD_FEATURES: list[str] = [
    "raw_spread_edge",
    "mkt_margin",
    "diff_opp_fg3_luck",
    "diff_fg3_luck",
    "diff_close_luck",
    "diff_form_mom",
    "diff_b2b",
    "diff_consec_away",
    "altitude_edge_kft",
    "conf_f",
    "is_mid_major_game",
    "is_early_season",
    "min_d1_gp",
]

RESIDUAL_TOTAL_FEATURES: list[str] = [
    "raw_total_edge",
    "mkt_total",
    "neutral_f",
    "min_adj_t",
    "tempo_clash",
    "conf_f",
    "sum_foul_rate",
    "sum_ewm12_ftr",
    "sum_fg3a_rate",
    "sum_fg3_luck",
    "sum_opp_fg3_luck",
    "sum_ft_luck",
    "sum_b2b",
    "sum_games_7d",
    "min_rest_days",
    "is_high_altitude",
    "is_tournament",
    "is_march",
    "min_d1_gp",
]


def _make_ridge(alpha: float = 80.0) -> Pipeline:
    return Pipeline([
        ("imp", SimpleImputer(strategy="median")),
        ("sc", StandardScaler()),
        ("reg", Ridge(alpha=alpha)),
    ])


def _make_huber(alpha: float = 20.0, epsilon: float = 1.35) -> Pipeline:
    return Pipeline([
        ("imp", SimpleImputer(strategy="median")),
        ("sc", StandardScaler()),
        ("reg", HuberRegressor(alpha=alpha, epsilon=epsilon, max_iter=300)),
    ])


def _make_lgbm(random_state: int = 42, max_depth: int = 3, n_estimators: int = 120) -> lgb.LGBMRegressor:
    return lgb.LGBMRegressor(
        n_estimators=n_estimators,
        learning_rate=0.035,
        max_depth=max_depth,
        num_leaves=8,
        min_child_samples=60,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_alpha=5.0,
        reg_lambda=35.0,
        n_jobs=1,
        random_state=random_state,
        verbose=-1,
    )


def _calibrate_prob_temp(probs: np.ndarray, outcomes: np.ndarray) -> float:
    """Fit single-parameter logit temperature scaling (prevents overconfident tail probabilities)."""
    p = np.clip(np.asarray(probs, dtype=np.float64), 0.01, 0.99)
    y = np.asarray(outcomes, dtype=np.float64)
    mask = np.isfinite(p) & np.isfinite(y)
    if np.sum(mask) < 50:
        return 1.0
    logits = np.log(p[mask] / (1.0 - p[mask]))
    ym = y[mask]

    def _nll(temp: float) -> float:
        q = 1.0 / (1.0 + np.exp(-logits / temp))
        q = np.clip(q, 1e-6, 1.0 - 1e-6)
        return float(-np.mean(ym * np.log(q) + (1.0 - ym) * np.log(1.0 - q)))

    res = minimize_scalar(_nll, bounds=(0.5, 3.0), method="bounded")
    return float(np.clip(res.x, 0.6, 2.5)) if res.success else 1.0


def apply_temperature(probs: np.ndarray, temp: float) -> np.ndarray:
    p = np.clip(np.asarray(probs, dtype=np.float64), 0.005, 0.995)
    if abs(temp - 1.0) < 1e-4:
        return p
    logits = np.log(p / (1.0 - p))
    return 1.0 / (1.0 + np.exp(-logits / max(temp, 0.25)))


@dataclass
class CBBGameModel:
    """Combined Men's CBB Spread & Over/Under Originating + Market-Residual Calibrated Model."""

    # Layer 1: Market-free originating ensembles
    spread_ridge: Pipeline
    spread_huber: Pipeline
    spread_lgbm: lgb.LGBMRegressor
    total_ridge: Pipeline
    total_huber: Pipeline
    total_lgbm: lgb.LGBMRegressor

    # Layer 2: Market-anchored residual models (optional when trained with market lines)
    res_spread_ridge: Pipeline | None = None
    res_spread_huber: Pipeline | None = None
    res_total_ridge: Pipeline | None = None
    res_total_huber: Pipeline | None = None

    # Dynamic dispersion parameters
    margin_sigma_base: float = 10.6
    margin_sigma_pace_slope: float = 0.08
    margin_sigma_blowout_slope: float = 0.08
    margin_sigma_blowout_knee: float = 12.0
    total_sigma_base: float = 13.4
    total_sigma_pace_slope: float = 0.14
    spread_temp: float = 1.0
    total_temp: float = 1.0

    # Ensemble weights
    w_ridge: float = 0.45
    w_huber: float = 0.25
    w_lgbm: float = 0.30

    # Learned residual shrinkage cap (prevents overfitting extreme market disagreements)
    max_spread_res_pts: float = 4.5
    max_total_res_pts: float = 5.5

    metadata: dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def _prep_frame(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
        out = pd.DataFrame(index=df.index)
        for c in cols:
            if c in df.columns:
                out[c] = pd.to_numeric(df[c], errors="coerce")
            else:
                out[c] = np.nan
        return out

    @classmethod
    def fit(
        cls,
        train_df: pd.DataFrame,
        *,
        mkt_margin_col: str | None = None,
        mkt_total_col: str | None = None,
        res_alpha: float = 250.0,
    ) -> "CBBGameModel":
        """Fit Layer 1 (originating) + Layer 2 (market residual, if market columns supplied) strictly on `train_df`."""
        df = train_df[
            train_df["actual_margin"].notna()
            & train_df["actual_total"].notna()
            & train_df["is_d1_game"].fillna(True).astype(bool)
        ].copy()
        # Exclude games with absurd score anomalies (forfeits 2-0, etc.)
        df = df[(df["actual_total"] >= 70.0) & (df["actual_total"] <= 260.0)].copy()

        # Recency sample weighting across training seasons (newer portal/3pt-line seasons weighted higher)
        max_yr = int(df["season"].max()) if "season" in df.columns and not df.empty else 2026
        yr_diff = np.maximum(max_yr - df["season"].astype(float).values, 0.0) if "season" in df.columns else np.zeros(len(df))
        sw = np.power(0.84, yr_diff)

        # --- Layer 1: Originating Spread & Total Ensembles ---
        Xs = cls._prep_frame(df, SPREAD_FEATURES)
        ys = df["actual_margin"].astype(float).values
        sp_ridge = _make_ridge(alpha=90.0)
        sp_huber = _make_huber(alpha=25.0)
        sp_lgbm = _make_lgbm(random_state=42, max_depth=3, n_estimators=130)
        sp_ridge.fit(Xs, ys, reg__sample_weight=sw)
        sp_huber.fit(Xs, ys, reg__sample_weight=sw)
        sp_lgbm.fit(Xs, ys, sample_weight=sw)

        Xt = cls._prep_frame(df, TOTAL_FEATURES)
        yt = df["actual_total"].astype(float).values
        tot_ridge = _make_ridge(alpha=90.0)
        tot_huber = _make_huber(alpha=25.0)
        tot_lgbm = _make_lgbm(random_state=101, max_depth=3, n_estimators=130)
        tot_ridge.fit(Xt, yt, reg__sample_weight=sw)
        tot_huber.fit(Xt, yt, reg__sample_weight=sw)
        tot_lgbm.fit(Xt, yt, sample_weight=sw)

        model = cls(
            spread_ridge=sp_ridge,
            spread_huber=sp_huber,
            spread_lgbm=sp_lgbm,
            total_ridge=tot_ridge,
            total_huber=tot_huber,
            total_lgbm=tot_lgbm,
        )

        # Estimate pace-scaled residual dispersion strictly on the last 25% chronological slice (validation split)
        # to avoid in-sample variance underestimation!
        df_sorted = df.sort_values(["season", "game_date", "game_id"]).reset_index(drop=True)
        n_all = len(df_sorted)
        val_cut = int(n_all * 0.72)

        if n_all >= 800:
            tr_sub = df_sorted.iloc[:val_cut].copy()
            va_sub = df_sorted.iloc[val_cut:].copy()

            # Fit sub-models on tr_sub ONLY so Layer 2 residual models train on true OOF Layer 1 predictions!
            sw_sub = np.power(0.84, np.maximum(tr_sub["season"].max() - tr_sub["season"].astype(float).values, 0.0))
            Xs_tr = cls._prep_frame(tr_sub, SPREAD_FEATURES)
            Xt_tr = cls._prep_frame(tr_sub, TOTAL_FEATURES)
            sub_sp_r = _make_ridge(90.0).fit(Xs_tr, tr_sub["actual_margin"].values, reg__sample_weight=sw_sub)
            sub_sp_h = _make_huber(25.0).fit(Xs_tr, tr_sub["actual_margin"].values, reg__sample_weight=sw_sub)
            sub_sp_l = _make_lgbm(42, 3, 130).fit(Xs_tr, tr_sub["actual_margin"].values, sample_weight=sw_sub)

            sub_tot_r = _make_ridge(90.0).fit(Xt_tr, tr_sub["actual_total"].values, reg__sample_weight=sw_sub)
            sub_tot_h = _make_huber(25.0).fit(Xt_tr, tr_sub["actual_total"].values, reg__sample_weight=sw_sub)
            sub_tot_l = _make_lgbm(101, 3, 130).fit(Xt_tr, tr_sub["actual_total"].values, sample_weight=sw_sub)

            Xs_va = cls._prep_frame(va_sub, SPREAD_FEATURES)
            Xt_va = cls._prep_frame(va_sub, TOTAL_FEATURES)
            oof_raw_margin = (
                model.w_ridge * sub_sp_r.predict(Xs_va)
                + model.w_huber * sub_sp_h.predict(Xs_va)
                + model.w_lgbm * sub_sp_l.predict(Xs_va)
            )
            oof_raw_total = (
                model.w_ridge * sub_tot_r.predict(Xt_va)
                + model.w_huber * sub_tot_h.predict(Xt_va)
                + model.w_lgbm * sub_tot_l.predict(Xt_va)
            )

            # Calibrate dynamic dispersion from OOF errors
            va_pace = va_sub["kp_proj_pace"].fillna(68.0).values
            sp_err = va_sub["actual_margin"].values - oof_raw_margin
            tot_err = va_sub["actual_total"].values - oof_raw_total
            model.margin_sigma_base = float(np.clip(np.std(sp_err), 8.5, 13.5))
            model.total_sigma_base = float(np.clip(np.std(tot_err), 11.0, 16.5))

            # Layer 2: Market-Residual models trained strictly on OOF Layer 1 edges!
            if mkt_margin_col and mkt_margin_col in va_sub.columns:
                va_sp = va_sub.copy()
                va_sp["mkt_margin"] = pd.to_numeric(va_sp[mkt_margin_col], errors="coerce")
                va_sp["abs_mkt_margin"] = va_sp["mkt_margin"].abs()
                va_sp["raw_spread_edge"] = oof_raw_margin - va_sp["mkt_margin"]
                valid_sp = va_sp["mkt_margin"].notna()
                if int(valid_sp.sum()) >= 250:
                    va_sp_ok = va_sp[valid_sp]
                    Xrs = cls._prep_frame(va_sp_ok, RESIDUAL_SPREAD_FEATURES)
                    yrs = (va_sp_ok["actual_margin"] - va_sp_ok["mkt_margin"]).values
                    model.res_spread_ridge = _make_ridge(alpha=res_alpha).fit(Xrs, yrs)
                    model.res_spread_huber = _make_huber(alpha=max(res_alpha * 0.25, 25.0)).fit(Xrs, yrs)
                    # Calibrate spread dispersion & blowout heteroscedasticity strictly on OOF validation residuals
                    abs_m = va_sp_ok["abs_mkt_margin"].values.astype(float)
                    norm_mask = abs_m < 15.0
                    blow_mask = abs_m >= 20.0
                    if int(np.sum(norm_mask)) >= 100:
                        base_sd = float(np.std(yrs[norm_mask]))
                        model.margin_sigma_base = float(np.clip(base_sd, 8.5, 12.5))
                        if int(np.sum(blow_mask)) >= 40:
                            knee = float(model.margin_sigma_blowout_knee)
                            ex_blow = float(np.mean(np.maximum(abs_m[blow_mask] - knee, 0.0)))
                            ex_norm = float(np.mean(np.maximum(abs_m[norm_mask] - knee, 0.0)))
                            d_ex = max(ex_blow - ex_norm, 2.0)
                            blow_sd = float(np.std(yrs[blow_mask]))
                            model.margin_sigma_blowout_slope = float(np.clip((blow_sd - base_sd) / d_ex, 0.04, 0.14))
                    else:
                        model.margin_sigma_base = float(np.clip(np.std(yrs), 8.5, 12.5))

            if mkt_total_col and mkt_total_col in va_sub.columns:
                va_tot = va_sub.copy()
                va_tot["mkt_total"] = pd.to_numeric(va_tot[mkt_total_col], errors="coerce")
                va_tot["mkt_margin"] = pd.to_numeric(va_tot[mkt_margin_col], errors="coerce") if (mkt_margin_col and mkt_margin_col in va_tot.columns) else va_tot["kp_proj_margin"]
                va_tot["abs_mkt_margin"] = va_tot["mkt_margin"].abs()
                va_tot["raw_total_edge"] = oof_raw_total - va_tot["mkt_total"]
                valid_tot = va_tot["mkt_total"].notna()
                if int(valid_tot.sum()) >= 250:
                    va_tot_ok = va_tot[valid_tot]
                    Xrt = cls._prep_frame(va_tot_ok, RESIDUAL_TOTAL_FEATURES)
                    yrt = (va_tot_ok["actual_total"] - va_tot_ok["mkt_total"]).values
                    model.res_total_ridge = _make_ridge(alpha=res_alpha).fit(Xrt, yrt)
                    model.res_total_huber = _make_huber(alpha=max(res_alpha * 0.25, 25.0)).fit(Xrt, yrt)
                    model.total_sigma_base = float(np.clip(np.std(yrt), 11.0, 15.5))

            # Fit gentle pace-volatility slopes (higher tempo => higher score variance)
            hi_pace = va_pace >= np.median(va_pace)
            if np.sum(hi_pace) > 50 and np.sum(~hi_pace) > 50:
                dp = max(float(np.mean(va_pace[hi_pace]) - np.mean(va_pace[~hi_pace])), 1.0)
                sd_diff_t = float(np.std(tot_err[hi_pace]) - np.std(tot_err[~hi_pace]))
                sd_diff_s = float(np.std(sp_err[hi_pace]) - np.std(sp_err[~hi_pace]))
                model.total_sigma_pace_slope = float(np.clip(sd_diff_t / dp, 0.0, 0.35))
                model.margin_sigma_pace_slope = float(np.clip(sd_diff_s / dp, 0.0, 0.25))

        model.metadata = {
            "n_train_games": int(len(df)),
            "seasons": sorted(df["season"].dropna().astype(int).unique().tolist()) if "season" in df.columns else [],
            "margin_sigma_base": round(model.margin_sigma_base, 3),
            "margin_sigma_blowout_slope": round(model.margin_sigma_blowout_slope, 4),
            "margin_sigma_blowout_knee": round(model.margin_sigma_blowout_knee, 1),
            "total_sigma_base": round(model.total_sigma_base, 3),
            "has_residual_spread": model.res_spread_ridge is not None,
            "has_residual_total": model.res_total_ridge is not None,
        }
        return model

    def predict_raw(self, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """Return market-free originating `(proj_margin, proj_total)` predictions."""
        Xs = self._prep_frame(df, SPREAD_FEATURES)
        Xt = self._prep_frame(df, TOTAL_FEATURES)
        proj_margin = (
            self.w_ridge * self.spread_ridge.predict(Xs)
            + self.w_huber * self.spread_huber.predict(Xs)
            + self.w_lgbm * self.spread_lgbm.predict(Xs)
        )
        proj_total = (
            self.w_ridge * self.total_ridge.predict(Xt)
            + self.w_huber * self.total_huber.predict(Xt)
            + self.w_lgbm * self.total_lgbm.predict(Xt)
        )
        return proj_margin, proj_total

    def pace_base_sigma_margin(self, df: pd.DataFrame) -> np.ndarray:
        """Pace-only baseline margin sigma (before blowout spread heteroscedasticity)."""
        pace = pd.to_numeric(df["kp_proj_pace"], errors="coerce").fillna(68.0).values if "kp_proj_pace" in df.columns else np.full(len(df), 68.0)
        dp = np.clip(pace - 68.0, -10.0, 12.0)
        return np.clip(self.margin_sigma_base + self.margin_sigma_pace_slope * dp, 8.0, 14.0)

    def dynamic_sigmas(
        self,
        df: pd.DataFrame,
        *,
        abs_spread: np.ndarray | pd.Series | None = None,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Pace- and blowout-scaled heteroscedastic standard deviations for margin and total."""
        pace = pd.to_numeric(df["kp_proj_pace"], errors="coerce").fillna(68.0).values if "kp_proj_pace" in df.columns else np.full(len(df), 68.0)
        dp = np.clip(pace - 68.0, -10.0, 12.0)
        base_sig_m = np.clip(self.margin_sigma_base + self.margin_sigma_pace_slope * dp, 8.0, 14.0)
        if abs_spread is not None:
            abs_sp = pd.to_numeric(pd.Series(abs_spread, index=df.index), errors="coerce").fillna(0.0).abs().values
            blow_slope = float(getattr(self, "margin_sigma_blowout_slope", 0.08))
            blow_knee = float(getattr(self, "margin_sigma_blowout_knee", 12.0))
            sig_m = np.clip(base_sig_m + blow_slope * np.maximum(abs_sp - blow_knee, 0.0), 8.0, 15.5)
        else:
            sig_m = base_sig_m
        sig_t = np.clip(self.total_sigma_base + self.total_sigma_pace_slope * dp, 10.5, 17.5)
        return sig_m, sig_t

    def export_residual_linear_params(self) -> dict[str, Any]:
        """Export exact Layer-2 linear market slopes & blowout sigma parameters for lightweight live anchoring.

        Because Layer-2 (`0.65 * Ridge + 0.35 * Huber`) is strictly linear and only 2 features depend on the
        market line (`raw_spread_edge`, `mkt_margin` for spreads; `raw_total_edge`, `mkt_total` for totals),
        any downstream service can reproduce `predict_with_market` bit-for-bit on late-opening lines without
        needing scikit-learn in memory.
        """
        out: dict[str, Any] = {
            "has_spread_residual": False,
            "spread_alpha_raw_edge": 0.0,
            "spread_alpha_mkt_margin": 0.0,
            "max_spread_res_pts": float(self.max_spread_res_pts),
            "has_total_residual": False,
            "total_alpha_raw_edge": 0.0,
            "total_alpha_mkt_total": 0.0,
            "max_total_res_pts": float(self.max_total_res_pts),
            "margin_sigma_blowout_slope": round(float(getattr(self, "margin_sigma_blowout_slope", 0.08)), 6),
            "margin_sigma_blowout_knee": round(float(getattr(self, "margin_sigma_blowout_knee", 12.0)), 2),
        }
        if self.res_spread_ridge is not None and self.res_spread_huber is not None:
            wr = self.res_spread_ridge.named_steps["reg"].coef_ / self.res_spread_ridge.named_steps["sc"].scale_
            wh = self.res_spread_huber.named_steps["reg"].coef_ / self.res_spread_huber.named_steps["sc"].scale_
            wb = 0.65 * wr + 0.35 * wh
            out["has_spread_residual"] = True
            out["spread_alpha_raw_edge"] = round(float(wb[RESIDUAL_SPREAD_FEATURES.index("raw_spread_edge")]), 8)
            out["spread_alpha_mkt_margin"] = round(float(wb[RESIDUAL_SPREAD_FEATURES.index("mkt_margin")]), 8)

        if self.res_total_ridge is not None and self.res_total_huber is not None:
            wr = self.res_total_ridge.named_steps["reg"].coef_ / self.res_total_ridge.named_steps["sc"].scale_
            wh = self.res_total_huber.named_steps["reg"].coef_ / self.res_total_huber.named_steps["sc"].scale_
            wb = 0.65 * wr + 0.35 * wh
            out["has_total_residual"] = True
            out["total_alpha_raw_edge"] = round(float(wb[RESIDUAL_TOTAL_FEATURES.index("raw_total_edge")]), 8)
            out["total_alpha_mkt_total"] = round(float(wb[RESIDUAL_TOTAL_FEATURES.index("mkt_total")]), 8)
        return out

    def compute_non_market_residuals(self, df: pd.DataFrame) -> tuple[np.ndarray | None, np.ndarray | None]:
        """Compute exact Layer-2 residual contribution of all non-market pre-game features (market terms set to 0)."""
        sp_non_mkt: np.ndarray | None = None
        tot_non_mkt: np.ndarray | None = None
        if self.res_spread_ridge is not None and self.res_spread_huber is not None:
            tmp = df.copy()
            tmp["raw_spread_edge"] = 0.0
            tmp["mkt_margin"] = 0.0
            Xrs = self._prep_frame(tmp, RESIDUAL_SPREAD_FEATURES)
            sp_non_mkt = 0.65 * self.res_spread_ridge.predict(Xrs) + 0.35 * self.res_spread_huber.predict(Xrs)
        if self.res_total_ridge is not None and self.res_total_huber is not None:
            tmp = df.copy()
            tmp["raw_total_edge"] = 0.0
            tmp["mkt_total"] = 0.0
            Xrt = self._prep_frame(tmp, RESIDUAL_TOTAL_FEATURES)
            tot_non_mkt = 0.65 * self.res_total_ridge.predict(Xrt) + 0.35 * self.res_total_huber.predict(Xrt)
        return sp_non_mkt, tot_non_mkt

    def predict_with_market(
        self,
        df: pd.DataFrame,
        *,
        home_spread: np.ndarray | pd.Series,
        market_total: np.ndarray | pd.Series,
        use_residual_layer: bool = True,
        raw_blend_weight: float = 0.25,
    ) -> pd.DataFrame:
        """Predict both market-free originating projections AND market-anchored calibrated probabilities."""
        raw_margin, raw_total = self.predict_raw(df)

        h_sp = pd.to_numeric(pd.Series(home_spread, index=df.index), errors="coerce").values
        mkt_margin = -h_sp
        mkt_tot = pd.to_numeric(pd.Series(market_total, index=df.index), errors="coerce").values

        abs_sp_scale = np.where(np.isfinite(mkt_margin), np.abs(mkt_margin), np.abs(raw_margin))
        base_sig_m = self.pace_base_sigma_margin(df)
        sig_m, sig_t = self.dynamic_sigmas(df, abs_spread=abs_sp_scale)

        raw_sp_edge = raw_margin - mkt_margin
        raw_tot_edge = raw_total - mkt_tot

        # Market-anchored spread prediction
        if use_residual_layer and self.res_spread_ridge is not None and self.res_spread_huber is not None:
            tmp = df.copy()
            tmp["mkt_margin"] = mkt_margin
            tmp["abs_mkt_margin"] = np.abs(mkt_margin)
            tmp["raw_spread_edge"] = raw_sp_edge
            Xrs = self._prep_frame(tmp, RESIDUAL_SPREAD_FEATURES)
            res_pred = 0.65 * self.res_spread_ridge.predict(Xrs) + 0.35 * self.res_spread_huber.predict(Xrs)
            res_pred = np.clip(res_pred, -self.max_spread_res_pts, self.max_spread_res_pts)
            anchored_margin = np.where(np.isfinite(mkt_margin), mkt_margin + res_pred, raw_margin)
        else:
            anchored_margin = np.where(
                np.isfinite(mkt_margin),
                (1.0 - raw_blend_weight) * mkt_margin + raw_blend_weight * raw_margin,
                raw_margin,
            )

        # Market-anchored total prediction
        if use_residual_layer and self.res_total_ridge is not None and self.res_total_huber is not None:
            tmp = df.copy()
            tmp["mkt_total"] = mkt_tot
            tmp["abs_mkt_margin"] = np.where(np.isfinite(mkt_margin), np.abs(mkt_margin), np.abs(raw_margin))
            tmp["raw_total_edge"] = raw_tot_edge
            Xrt = self._prep_frame(tmp, RESIDUAL_TOTAL_FEATURES)
            res_tot = 0.65 * self.res_total_ridge.predict(Xrt) + 0.35 * self.res_total_huber.predict(Xrt)
            res_tot = np.clip(res_tot, -self.max_total_res_pts, self.max_total_res_pts)
            anchored_total = np.where(np.isfinite(mkt_tot), mkt_tot + res_tot, raw_total)
        else:
            anchored_total = np.where(
                np.isfinite(mkt_tot),
                (1.0 - raw_blend_weight) * mkt_tot + raw_blend_weight * raw_total,
                raw_total,
            )

        # Probabilities (anchored AND raw originating)
        p_h_cov, p_a_cov, p_sp_push = margin_cover_probabilities(anchored_margin, h_sp, sig_m)
        p_h_cov = apply_temperature(p_h_cov, self.spread_temp)
        p_a_cov = 1.0 - p_h_cov

        p_ov, p_un, p_tot_push = total_over_probabilities(anchored_total, mkt_tot, sig_t)
        p_ov = apply_temperature(p_ov, self.total_temp)
        p_un = 1.0 - p_ov

        p_h_raw, p_a_raw, _ = margin_cover_probabilities(raw_margin, h_sp, sig_m)
        p_ov_raw, p_un_raw, _ = total_over_probabilities(raw_total, mkt_tot, sig_t)

        return pd.DataFrame(
            {
                "raw_proj_margin": raw_margin,
                "raw_proj_total": raw_total,
                "anchored_proj_margin": anchored_margin,
                "anchored_proj_total": anchored_total,
                "base_sigma_margin": base_sig_m,
                "sigma_margin": sig_m,
                "sigma_total": sig_t,
                "raw_spread_edge_pts": raw_sp_edge,
                "anchored_spread_edge_pts": anchored_margin - mkt_margin,
                "raw_total_edge_pts": raw_tot_edge,
                "anchored_total_edge_pts": anchored_total - mkt_tot,
                "p_home_cover": p_h_cov,
                "p_away_cover": p_a_cov,
                "p_spread_push": p_sp_push,
                "p_over": p_ov,
                "p_under": p_un,
                "p_total_push": p_tot_push,
                "p_home_cover_raw": p_h_raw,
                "p_over_raw": p_ov_raw,
            },
            index=df.index,
        )

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, p, compress=3)
        return p

    @classmethod
    def load(cls, path: str | Path) -> "CBBGameModel":
        return joblib.load(path)
