"""Live Kalshi Men's College Basketball Order-Book Client (`KXNCAAMBSPREAD` & `KXNCAAMBTOTAL`).

Fetches open Kalshi binary markets for NCAA Men's Basketball spreads & over/unders,
matches them cleanly to ESPN games (handling all 365 D1 team names & ticker codes),
and prices exact maker/taker Net EV against our calibrated model probabilities.
"""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any

import requests

from cbb_model.data.venues import normalize_cbb_team_key
from cbb_model.models.pricing import (
    fractional_kelly_binary,
    kalshi_fee_per_contract,
    kalshi_net_ev,
    margin_cover_probabilities,
    prob_to_american,
    total_over_probabilities,
)

KALSHI_PUBLIC_BASE = "https://api.elections.kalshi.com/trade-api/v2"
KALSHI_CBB_SPREAD_SERIES = "KXNCAAMBSPREAD"
KALSHI_CBB_TOTAL_SERIES = "KXNCAAMBTOTAL"


def _parse_dollar_prob(m: dict[str, Any], dollar_key: str, cent_key: str) -> float | None:
    raw = m.get(dollar_key)
    if raw is not None and raw != "":
        try:
            v = float(raw)
            if 0.0 <= v <= 1.0:
                return round(v, 4)
        except Exception:
            pass
    raw_c = m.get(cent_key)
    if raw_c is not None and raw_c != "":
        try:
            v = float(raw_c) / 100.0
            if 0.0 <= v <= 1.0:
                return round(v, 4)
        except Exception:
            pass
    return None


def _parse_event_date_from_ticker(event_ticker: str) -> str | None:
    """Parse `26DEC11` from `KXNCAAMBSPREAD-26DEC11TENNPUR` -> `2026-12-11`."""
    m = re.search(r"-(\d{2})([A-Z]{3})(\d{2})", str(event_ticker or "").upper())
    if not m:
        return None
    yy, mon_s, dd = m.group(1), m.group(2), m.group(3)
    try:
        dt = datetime.strptime(f"20{yy}-{mon_s}-{dd}", "%Y-%b-%d")
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        return None


def fetch_kalshi_cbb_markets(
    *,
    date_filter: str | None = None,
    max_pages: int = 8,
    timeout: int = 12,
) -> dict[str, list[dict[str, Any]]]:
    """Fetch open Kalshi `KXNCAAMBSPREAD` & `KXNCAAMBTOTAL` order books."""
    out: dict[str, list[dict[str, Any]]] = {"spread": [], "total": []}

    for kind, series in (("spread", KALSHI_CBB_SPREAD_SERIES), ("total", KALSHI_CBB_TOTAL_SERIES)):
        cursor: str | None = None
        for _ in range(max_pages):
            params: dict[str, Any] = {"series_ticker": series, "status": "open", "limit": 200}
            if cursor:
                params["cursor"] = cursor
            try:
                r = requests.get(f"{KALSHI_PUBLIC_BASE}/markets", params=params, timeout=timeout)
                if r.status_code != 200:
                    break
                body = r.json()
            except Exception:
                break
            markets = body.get("markets") or []
            for m in markets:
                et = str(m.get("event_ticker") or "")
                ev_date = _parse_event_date_from_ticker(et)
                if date_filter and ev_date and ev_date != date_filter:
                    continue
                y_bid = _parse_dollar_prob(m, "yes_bid_dollars", "yes_bid")
                y_ask = _parse_dollar_prob(m, "yes_ask_dollars", "yes_ask")
                n_bid = _parse_dollar_prob(m, "no_bid_dollars", "no_bid")
                n_ask = _parse_dollar_prob(m, "no_ask_dollars", "no_ask")
                if y_ask is None and y_bid is None:
                    continue
                if n_ask is None and y_bid is not None:
                    n_ask = round(1.0 - y_bid, 4)
                if n_bid is None and y_ask is not None:
                    n_bid = round(1.0 - y_ask, 4)
                if y_bid is None or y_ask is None or y_bid <= 0.0 or y_ask >= 1.0:
                    continue
                mid_yes = round(0.5 * (y_bid + y_ask), 4)
                spread = round(max(0.0, y_ask - y_bid), 4)
                strike = m.get("floor_strike")
                try:
                    strike_f = float(strike) if strike is not None else None
                except Exception:
                    strike_f = None
                if strike_f is None:
                    continue
                vol = 0.0
                for vk in ("volume_fp", "volume", "open_interest_fp", "open_interest"):
                    if m.get(vk) is not None:
                        try:
                            vol = max(vol, float(m[vk]))
                        except Exception:
                            pass
                title = str(m.get("title") or m.get("yes_sub_title") or "")
                team_in_title = ""
                if kind == "spread":
                    mt = re.match(r"^(.+?)\s+wins\s+by\s+over\s+", title, re.I)
                    if mt:
                        team_in_title = mt.group(1).strip()
                slug = "mens-college-basketball-total-points" if kind == "total" else "mens-college-basketball-spread"
                out[kind].append(
                    {
                        "ticker": str(m.get("ticker") or ""),
                        "event_ticker": et,
                        "event_date": ev_date,
                        "title": title,
                        "team_raw": team_in_title,
                        "team_norm": normalize_cbb_team_key(team_in_title) if team_in_title else "",
                        "strike": strike_f,
                        "yes_bid": y_bid,
                        "yes_ask": y_ask,
                        "no_bid": n_bid,
                        "no_ask": n_ask,
                        "mid_yes": mid_yes,
                        "spread": spread,
                        "volume": round(vol, 1),
                        "url": f"https://kalshi.com/markets/{series.lower()}/{slug}/{et.lower()}",
                    }
                )
            cursor = body.get("cursor")
            if not cursor or not markets:
                break
    return out


def _kalshi_order_url(base_url: str, ticker: str, contract_side: str) -> str:
    tk = str(ticker or "").strip()
    if not tk:
        return base_url
    sd = str(contract_side or "").strip().lower()
    side_q = f"&op_side=buy&op_order_side={sd}&op_order_type=dollars" if sd in {"yes", "no"} else ""
    sep = "&" if "?" in base_url else "?"
    return f"{base_url}{sep}op_market_ticker={tk}{side_q}"


_K_DISTINGUISHING_MODIFIERS = frozenset({
    "state", "tech", "poly", "southern", "northern", "eastern", "western",
    "central", "monroe", "upstate", "atlantic", "international", "city", "valley",
    "christian", "coastal", "pacific", "a", "m", "am", "baptist", "edwardsville",
})


def _team_match_score(espn_names: list[str], kalshi_team_norm: str, event_ticker_suffix: str) -> int:
    """Return match score (higher = stronger match) between an ESPN team and Kalshi spread market."""
    if not kalshi_team_norm:
        return 0
    best = 0
    kt = set(kalshi_team_norm.split())
    for nm in espn_names:
        norm = normalize_cbb_team_key(nm)
        if not norm:
            continue
        if norm == kalshi_team_norm:
            return 100
        tn = set(norm.split())
        if tn.symmetric_difference(kt) & _K_DISTINGUISHING_MODIFIERS:
            continue
        if tn == kt:
            best = max(best, 95)
        elif min(len(norm), len(kalshi_team_norm)) >= 5 and (tn.issubset(kt) or kt.issubset(tn)):
            best = max(best, 75)
    return best


def _match_event_ticker_to_game(
    event_ticker: str,
    away_abbr: str,
    home_abbr: str,
    away_short: str,
    home_short: str,
    *,
    allow_swap: bool = True,
) -> bool:
    """Check if Kalshi event_ticker tail (e.g. `26DEC11TENNPUR`) exactly matches an ESPN matchup."""
    m = re.search(r"-\d{2}[A-Z]{3}\d{2}([A-Z0-9]+)$", str(event_ticker or "").upper())
    if not m:
        return False
    tail = m.group(1)
    a_cands = {
        re.sub(r"[^A-Z0-9]", "", away_abbr.upper()),
        re.sub(r"[^A-Z0-9]", "", away_short.upper())[:4],
    }
    h_cands = {
        re.sub(r"[^A-Z0-9]", "", home_abbr.upper()),
        re.sub(r"[^A-Z0-9]", "", home_short.upper())[:4],
    }
    a_cands = {c for c in a_cands if len(c) >= 2}
    h_cands = {c for c in h_cands if len(c) >= 2}
    for ac in a_cands:
        for hc in h_cands:
            if tail == ac + hc:
                return True
            if allow_swap and tail == hc + ac:
                return True
    return False


def _kalshi_date_ok(ev_date: str | None, game_date: str | None) -> bool:
    if not ev_date or not game_date:
        return True
    try:
        d1 = datetime.strptime(str(ev_date)[:10], "%Y-%m-%d").date()
        d2 = datetime.strptime(str(game_date)[:10], "%Y-%m-%d").date()
        return abs((d1 - d2).days) <= 1
    except ValueError:
        return str(ev_date)[:10] == str(game_date)[:10]


def match_kalshi_markets_to_games(
    games: list[dict[str, Any]],
    kalshi_books: dict[str, list[dict[str, Any]]],
    *,
    is_maker: bool = False,
) -> dict[int, dict[str, Any]]:
    """Match open Kalshi CBB spread & total rungs to scored ESPN games and find best-EV Kalshi rung per game."""
    sp_by_event: dict[str, list[dict[str, Any]]] = {}
    for m in kalshi_books.get("spread") or []:
        sp_by_event.setdefault(m["event_ticker"], []).append(m)

    tot_by_event: dict[str, list[dict[str, Any]]] = {}
    for m in kalshi_books.get("total") or []:
        tot_by_event.setdefault(m["event_ticker"], []).append(m)

    matched: dict[int, dict[str, Any]] = {}
    for g in games:
        gid = int(g["game_id"])
        g_date = str(g.get("game_date") or "")[:10]
        away_names = [g.get("away_short", ""), g.get("away_name", ""), g.get("away_abbr", "")]
        home_names = [g.get("home_short", ""), g.get("home_name", ""), g.get("home_abbr", "")]
        proj_margin = float(g.get("model_margin", g.get("anchored_proj_margin", 0.0)))
        proj_total = float(g.get("model_total", g.get("anchored_proj_total", 145.0)))
        sig_m = float(g.get("sigma_margin", 10.6))
        sig_t = float(g.get("sigma_total", 13.4))

        # 1. Match spread event (closest to 50/50 main rung + best EV liquid rung)
        best_sp_ev_tkr: str | None = None
        for et, rungs in sp_by_event.items():
            ev_d = rungs[0].get("event_date") if rungs else None
            if not _kalshi_date_ok(ev_d, g_date):
                continue
            if not _match_event_ticker_to_game(et, g.get("away_abbr", ""), g.get("home_abbr", ""), g.get("away_short", ""), g.get("home_short", ""), allow_swap=True):
                continue
            # Double-check via title team match
            hits = sum(
                1 for r in rungs
                if max(
                    _team_match_score(away_names, r["team_norm"], et),
                    _team_match_score(home_names, r["team_norm"], et),
                ) >= 65
            )
            if hits > 0:
                best_sp_ev_tkr = et
                break

        kalshi_spread_main = None
        kalshi_spread_best = None
        if best_sp_ev_tkr:
            rungs = sp_by_event[best_sp_ev_tkr]
            # Pick main rung closest to 0.50 mid_yes
            liquid_rungs = [r for r in rungs if 0.22 <= r["mid_yes"] <= 0.78 and r["spread"] <= 0.14]
            if liquid_rungs:
                kalshi_spread_main = min(liquid_rungs, key=lambda r: abs(r["mid_yes"] - 0.50))
            scored_rungs: list[dict[str, Any]] = []
            for r in liquid_rungs:
                hs = _team_match_score(home_names, r["team_norm"], best_sp_ev_tkr)
                as_ = _team_match_score(away_names, r["team_norm"], best_sp_ev_tkr)
                if max(hs, as_) < 65 or hs == as_:
                    continue
                yes_is_home = hs > as_
                # If YES = "Home wins by over K", that corresponds to home_spread = -K
                # If YES = "Away wins by over K", that corresponds to home_spread = +K (away covers -K)
                h_sp = -r["strike"] if yes_is_home else r["strike"]
                p_h, p_a, _ = margin_cover_probabilities(proj_margin, h_sp, sig_m)
                p_yes = float(p_h) if yes_is_home else float(p_a)
                p_no = 1.0 - p_yes

                y_px = r["yes_bid"] if is_maker else r["yes_ask"]
                n_px = r["no_bid"] if is_maker else r["no_ask"]
                ev_y = kalshi_net_ev(p_yes, y_px, is_maker=is_maker) if (y_px and 0.20 <= y_px <= 0.80) else -1.0
                ev_n = kalshi_net_ev(p_no, n_px, is_maker=is_maker) if (n_px and 0.20 <= n_px <= 0.80) else -1.0

                if ev_y >= ev_n:
                    side_pick = "YES"
                    is_home_pick = yes_is_home
                    team_pick = g["home_abbr"] if yes_is_home else g["away_abbr"]
                    pick_line = -r["strike"]
                    line_label = f"{team_pick} -{r['strike']:.1f}"
                    entry_px = float(y_px or 0.5)
                    mod_p = p_yes
                    net_ev = ev_y
                else:
                    side_pick = "NO"
                    is_home_pick = not yes_is_home
                    team_pick = g["away_abbr"] if yes_is_home else g["home_abbr"]
                    pick_line = r["strike"]
                    line_label = f"{team_pick} +{r['strike']:.1f}"
                    entry_px = float(n_px or 0.5)
                    mod_p = p_no
                    net_ev = ev_n

                cost = entry_px + kalshi_fee_per_contract(entry_px, is_maker=is_maker)
                scored_rungs.append(
                    {
                        "ticker": r["ticker"],
                        "event_ticker": r["event_ticker"],
                        "url": _kalshi_order_url(r["url"], r["ticker"], side_pick),
                        "contract_side": side_pick,
                        "side": "HOME" if is_home_pick else "AWAY",
                        "line": round(pick_line, 1),
                        "label": line_label,
                        "strike": r["strike"],
                        "entry_price": round(entry_px, 4),
                        "american_equiv": prob_to_american(cost),
                        "mid_prob": round(r["mid_yes"] if side_pick == "YES" else (1.0 - r["mid_yes"]), 4),
                        "bid_ask_spread": r["spread"],
                        "model_prob": round(mod_p, 4),
                        "net_ev_pct": round(net_ev * 100.0, 2),
                        "kelly_pct": round(fractional_kelly_binary(mod_p, cost) * 100.0, 2),
                        "volume": r["volume"],
                    }
                )
            if scored_rungs:
                kalshi_spread_best = max(scored_rungs, key=lambda x: x["net_ev_pct"])

        # 2. Match total event — prefer exact counterpart of matched spread ticker first
        best_tot_ev_tkr: str | None = None
        if best_sp_ev_tkr:
            cand_tot = best_sp_ev_tkr.replace(KALSHI_CBB_SPREAD_SERIES, KALSHI_CBB_TOTAL_SERIES)
            if cand_tot in tot_by_event:
                best_tot_ev_tkr = cand_tot
        if best_tot_ev_tkr is None:
            for et, rungs in tot_by_event.items():
                ev_d = rungs[0].get("event_date") if rungs else None
                if not _kalshi_date_ok(ev_d, g_date):
                    continue
                if _match_event_ticker_to_game(et, g.get("away_abbr", ""), g.get("home_abbr", ""), g.get("away_short", ""), g.get("home_short", ""), allow_swap=True):
                    best_tot_ev_tkr = et
                    break

        kalshi_total_main = None
        kalshi_total_best = None
        if best_tot_ev_tkr:
            rungs = tot_by_event[best_tot_ev_tkr]
            liquid_rungs = [r for r in rungs if 0.22 <= r["mid_yes"] <= 0.78 and r["spread"] <= 0.14]
            if liquid_rungs:
                kalshi_total_main = min(liquid_rungs, key=lambda r: abs(r["mid_yes"] - 0.50))
            scored_tot: list[dict[str, Any]] = []
            for r in liquid_rungs:
                p_ov, p_un, _ = total_over_probabilities(proj_total, r["strike"], sig_t)
                p_o = float(p_ov)
                p_u = float(p_un)
                y_px = r["yes_bid"] if is_maker else r["yes_ask"]
                n_px = r["no_bid"] if is_maker else r["no_ask"]
                ev_o = kalshi_net_ev(p_o, y_px, is_maker=is_maker) if (y_px and 0.20 <= y_px <= 0.80) else -1.0
                ev_u = kalshi_net_ev(p_u, n_px, is_maker=is_maker) if (n_px and 0.20 <= n_px <= 0.80) else -1.0
                if ev_o >= ev_u:
                    side_pick, ou_side, label = "YES", "OVER", f"OVER {r['strike']:.1f}"
                    entry_px, mod_p, net_ev = float(y_px or 0.5), p_o, ev_o
                else:
                    side_pick, ou_side, label = "NO", "UNDER", f"UNDER {r['strike']:.1f}"
                    entry_px, mod_p, net_ev = float(n_px or 0.5), p_u, ev_u
                cost = entry_px + kalshi_fee_per_contract(entry_px, is_maker=is_maker)
                scored_tot.append(
                    {
                        "ticker": r["ticker"],
                        "event_ticker": r["event_ticker"],
                        "url": _kalshi_order_url(r["url"], r["ticker"], side_pick),
                        "contract_side": side_pick,
                        "side": ou_side,
                        "line": round(r["strike"], 1),
                        "label": label,
                        "strike": r["strike"],
                        "entry_price": round(entry_px, 4),
                        "american_equiv": prob_to_american(cost),
                        "mid_prob": round(r["mid_yes"] if side_pick == "YES" else (1.0 - r["mid_yes"]), 4),
                        "bid_ask_spread": r["spread"],
                        "model_prob": round(mod_p, 4),
                        "net_ev_pct": round(net_ev * 100.0, 2),
                        "kelly_pct": round(fractional_kelly_binary(mod_p, cost) * 100.0, 2),
                        "volume": r["volume"],
                    }
                )
            if scored_tot:
                kalshi_total_best = max(scored_tot, key=lambda x: x["net_ev_pct"])

        if kalshi_spread_best or kalshi_total_best or kalshi_spread_main or kalshi_total_main:
            matched[gid] = {
                "spread_main": kalshi_spread_main,
                "spread_best": kalshi_spread_best,
                "total_main": kalshi_total_main,
                "total_best": kalshi_total_best,
            }
    return matched
