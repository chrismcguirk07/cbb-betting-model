"""Novig V3 Exchange (`NCAAB`) & Sharp Sportsbook Reference Feed (Pinnacle/Bookmaker/Circa/BetOnline).

Works seamlessly in two modes:
1. Standalone CLI / batch mode (uses `NOVIG_KEY_ID`/`NOVIG_PRIVATE_KEY` or `UNABATED_API_KEY` if set in env).
2. Live Railway backend mode (auto-matches Novig V3 `NCAAB` spreads & totals + sharp devigged consensus).
"""

from __future__ import annotations

import base64
import os
import re
import time
from typing import Any

import requests

from cbb_model.data.venues import normalize_cbb_team_key
from cbb_model.models.pricing import (
    american_to_implied,
    ev_at_american_odds,
    fractional_kelly_binary,
    margin_cover_probabilities,
    novig_fee_per_contract,
    prob_to_american,
    total_over_probabilities,
)

NOVIG_V3_BASE = os.getenv("NOVIG_HOST", "https://api.novig.com").rstrip("/")
NOVIG_V3_PARTNER_ID = os.getenv("NOVIG_PARTNER_ID", "novig").strip() or "novig"
NOVIG_WEB_BASE = "https://novig.com"


def _novig_v3_configured() -> bool:
    return bool(os.getenv("NOVIG_KEY_ID", "").strip() and os.getenv("NOVIG_PRIVATE_KEY", "").strip())


def _load_novig_v3_private_key() -> Any | None:
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives.serialization import load_der_private_key, load_pem_private_key

    raw = os.getenv("NOVIG_PRIVATE_KEY", "").strip()
    if not raw:
        return None
    s = raw.replace("\\n", "\n").strip()
    if "-----BEGIN" in s:
        if "\n" not in s:
            m = re.match(r"(-----BEGIN [A-Z0-9 ]+-----)\s*(.*?)\s*(-----END [A-Z0-9 ]+-----)", s)
            if m:
                body = re.sub(r"\s+", "", m.group(2))
                lines = [body[i : i + 64] for i in range(0, len(body), 64)]
                s = m.group(1) + "\n" + "\n".join(lines) + "\n" + m.group(3) + "\n"
        return load_pem_private_key(s.encode("utf-8"), password=None)
    der = base64.b64decode(re.sub(r"\s+", "", s))
    try:
        return load_der_private_key(der, password=None)
    except Exception:
        if len(der) == 32:
            return ed25519.Ed25519PrivateKey.from_private_bytes(der)
        raise


def _novig_v3_get(path: str, params: dict[str, Any] | None = None, timeout: int = 12) -> dict[str, Any]:
    import hashlib
    from urllib.parse import quote
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, ed25519

    if not _novig_v3_configured():
        return {}
    key_id = os.getenv("NOVIG_KEY_ID", "").strip()
    try:
        priv = _load_novig_v3_private_key()
        if priv is None:
            return {}
        pairs = sorted(
            (quote(str(k), safe="-._~"), quote(str(v), safe="-._~"))
            for k, v in (params or {}).items()
            if v is not None and v != ""
        )
        query = "&".join(f"{k}={v}" for k, v in pairs)
        ts = str(int(time.time() * 1000))
        digest = hashlib.sha256(b"").hexdigest()
        canonical = "\n".join(["NOVIG-V3", ts, "GET", path, query, digest]).encode("utf-8")
        if isinstance(priv, ed25519.Ed25519PrivateKey):
            sig = priv.sign(canonical)
        elif isinstance(priv, ec.EllipticCurvePrivateKey):
            sig = priv.sign(canonical, ec.ECDSA(hashes.SHA256()))
        else:
            return {}
        url = f"{NOVIG_V3_BASE}{path}" + (f"?{query}" if query else "")
        headers = {
            "Novig-Key-Id": key_id,
            "Novig-Timestamp": ts,
            "Novig-Signature": base64.b64encode(sig).decode("ascii"),
            "Accept": "application/json",
        }
        r = requests.get(url, headers=headers, timeout=timeout)
        if r.status_code != 200:
            return {}
        body = r.json()
        return body if isinstance(body, dict) else {}
    except Exception:
        return {}


_DISTINGUISHING_MODIFIERS = frozenset({
    "state", "tech", "poly", "southern", "northern", "eastern", "western",
    "central", "monroe", "upstate", "atlantic", "international", "city", "valley",
    "christian", "coastal", "pacific", "a", "m", "am", "baptist", "edwardsville",
})


def _team_match_rank(a: str, b: str) -> int:
    """Strict symmetric team-name match rank (0=no match, 100=exact). Never matches `X` to `X State`."""
    x = str(a or "").strip().lower()
    y = str(b or "").strip().lower()
    if not x or not y:
        return 0
    if x == y:
        return 100
    tx, ty = x.split(), y.split()
    sx, sy = set(tx), set(ty)
    # Reject matches where the extra tokens include distinguishing school modifiers (e.g. "michigan" vs "michigan state")
    diff = sx.symmetric_difference(sy)
    if diff and (diff & _DISTINGUISHING_MODIFIERS):
        return 0
    if sx == sy:
        return 95
    if min(len(x), len(y)) >= 5 and (sx.issubset(sy) or sy.issubset(sx)):
        return 75
    return 0


def _event_date_ok(event_start: str | None, game_date: str | None) -> bool:
    """Return True if event start date matches game_date (within +-1 day for UTC evening rollover)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    gd = str(game_date or "")[:10]
    es = str(event_start or "").strip()
    if not gd or not es:
        return True
    try:
        ev_dt = datetime.fromisoformat(es.replace("Z", "+00:00"))
        ev_et = ev_dt.astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")
        if ev_et == gd:
            return True
        g_dt = datetime.strptime(gd, "%Y-%m-%d").date()
        e_d = ev_dt.astimezone(ZoneInfo("America/New_York")).date()
        return abs((e_d - g_dt).days) == 0
    except Exception:
        return es[:10] == gd


def fetch_novig_cbb_markets(*, max_pages: int = 10) -> dict[str, list[dict[str, Any]]]:
    """Fetch live Novig V3 `NCAAB` Spread & Total order books (gracefully empty if keys not set)."""
    if not _novig_v3_configured():
        return {"spread": [], "total": []}

    # 1. Load participants -> eventId -> (away_norm, home_norm, start_time)
    event_teams: dict[str, tuple[str, str, str]] = {}
    comp_norm: dict[str, str] = {}
    cur: str | None = None
    for _ in range(max_pages):
        res = _novig_v3_get("/v3/catalog/participants", {"league": "NCAAB", "limit": 200, "after": cur})
        items = res.get("items") or []
        if not items:
            break
        for it in items:
            eid = str(it.get("eventId") or "")
            local: dict[str, str] = {}
            for c in it.get("competitors") or []:
                cid = str(c.get("competitorId") or "")
                nm = normalize_cbb_team_key(str(c.get("shortName") or c.get("name") or c.get("symbol") or ""))
                if cid and nm:
                    local[cid] = nm
                    comp_norm[cid] = nm
            away = local.get(str(it.get("awayCompetitorId") or ""), "")
            home = local.get(str(it.get("homeCompetitorId") or ""), "")
            ev_start = str(it.get("startTime") or it.get("scheduledAt") or it.get("startsAt") or "")
            if eid and away and home:
                event_teams[eid] = (away, home, ev_start)
        cur = res.get("next")
        if not cur:
            break

    consensus_ids: set[str] = set()
    cur = None
    for _ in range(max_pages):
        res = _novig_v3_get("/v3/catalog/consensus", {"league": "NCAAB", "limit": 200, "after": cur})
        items = res.get("items") or []
        if not items:
            break
        for it in items:
            mid = str(it.get("marketId") or "")
            if mid:
                consensus_ids.add(mid)
        cur = res.get("next")
        if not cur:
            break

    out: dict[str, list[dict[str, Any]]] = {"spread": [], "total": []}
    for mt, bucket in (("SPREAD", "spread"), ("TOTAL", "total")):
        cur = None
        for _ in range(max_pages):
            res = _novig_v3_get("/v3/catalog/markets", {"league": "NCAAB", "marketType": mt, "limit": 200, "after": cur})
            items = res.get("items") or []
            if not items:
                break
            for m in items:
                if str(m.get("status") or "").upper() != "OPEN":
                    continue
                eid = str(m.get("eventId") or "")
                teams = event_teams.get(eid)
                if not teams:
                    continue
                mid = str(m.get("marketId") or "")
                is_main = mid in consensus_ids
                outs = m.get("outcomes") or []
                if len(outs) < 2:
                    continue
                parsed_sides: list[dict[str, Any]] = []
                for idx, o in enumerate(outs[:2]):
                    opp = outs[1 - idx]
                    bid_o = o.get("bid") or {}
                    opp_bid = opp.get("bid") or {}
                    bid_p = float(bid_o["price"]) if bid_o.get("price") is not None else None
                    opp_qty = float(opp_bid.get("qty") or 0.0)
                    ask_p = (
                        round(1.0 - float(opp_bid["price"]), 4)
                        if (opp_bid.get("price") is not None and opp_qty > 0.0)
                        else None
                    )
                    if bid_p is None and ask_p is None:
                        continue
                    mid_p = round(0.5 * ((bid_p if bid_p is not None else ask_p) + (ask_p if ask_p is not None else bid_p)), 4)
                    oid = str(o.get("outcomeId") or "")
                    oname = str(o.get("name") or "").strip()
                    subj = comp_norm.get(str(o.get("subjectId") or ""), "")
                    parsed_sides.append(
                        {
                            "outcome_id": oid,
                            "name": oname,
                            "subject_norm": subj,
                            "bid_prob": bid_p,
                            "ask_prob": ask_p,
                            "mid_prob": mid_p,
                            "american_odds": prob_to_american(ask_p) if ask_p is not None else None,
                            "liquidity": round(opp_qty, 1),
                            "url": f"{NOVIG_WEB_BASE}/events/{oid}/{NOVIG_V3_PARTNER_ID}/25" if oid else NOVIG_WEB_BASE,
                        }
                    )
                if len(parsed_sides) == 2:
                    out[bucket].append(
                        {
                            "event_id": eid,
                            "market_id": mid,
                            "away_norm": teams[0],
                            "home_norm": teams[1],
                            "event_start": teams[2] or str(m.get("startTime") or m.get("eventStartTime") or ""),
                            "is_main": is_main,
                            "sides": parsed_sides,
                        }
                    )
            cur = res.get("next")
            if not cur:
                break
    return out


def match_novig_markets_to_games(
    games: list[dict[str, Any]],
    novig_books: dict[str, list[dict[str, Any]]],
) -> dict[int, dict[str, Any]]:
    """Match live Novig V3 `NCAAB` spreads & totals to scored ESPN games and price exact fee-adjusted EV."""
    if not (novig_books.get("spread") or novig_books.get("total")):
        return {}

    matched: dict[int, dict[str, Any]] = {}
    for g in games:
        gid = int(g["game_id"])
        g_date = str(g.get("game_date") or "")[:10]
        a_norm = normalize_cbb_team_key(g.get("away_short") or g.get("away_name") or "")
        h_norm = normalize_cbb_team_key(g.get("home_short") or g.get("home_name") or "")
        proj_margin = float(g.get("model_margin", 0.0))
        proj_total = float(g.get("model_total", 145.0))
        sig_m = float(g.get("sigma_margin", 10.6))
        sig_t = float(g.get("sigma_total", 13.4))

        def _same_game(mk: dict[str, Any]) -> bool:
            if not _event_date_ok(mk.get("event_start"), g_date):
                return False
            direct = _team_match_rank(mk["away_norm"], a_norm) > 0 and _team_match_rank(mk["home_norm"], h_norm) > 0
            swapped = _team_match_rank(mk["away_norm"], h_norm) > 0 and _team_match_rank(mk["home_norm"], a_norm) > 0
            return direct or swapped

        best_sp = None
        for mk in novig_books.get("spread") or []:
            if not _same_game(mk):
                continue
            for s in mk["sides"]:
                m_pts = re.search(r"([+-][0-9]+(?:\.[0-9]+)?)$", s["name"])
                if not m_pts:
                    continue
                pts = float(m_pts.group(1))
                # Symmetric comparison prevents `Michigan` matching `Michigan State` as home on both sides
                h_rank = _team_match_rank(s["subject_norm"], h_norm)
                a_rank = _team_match_rank(s["subject_norm"], a_norm)
                if h_rank == a_rank:
                    # Fallback to outcome text prefix if subjectId was blank/ambiguous
                    nm_prefix = normalize_cbb_team_key(re.sub(r"\s*[+-][0-9]+(?:\.[0-9]+)?$", "", s["name"]))
                    h_rank = _team_match_rank(nm_prefix, h_norm)
                    a_rank = _team_match_rank(nm_prefix, a_norm)
                if h_rank == a_rank or max(h_rank, a_rank) == 0:
                    continue
                is_home_side = h_rank > a_rank
                h_sp = pts if is_home_side else -pts
                p_h, p_a, _ = margin_cover_probabilities(proj_margin, h_sp, sig_m)
                mod_p = float(p_h) if is_home_side else float(p_a)
                # Require real executable taker ask (never fabricate ask from own bid/mid)
                ask_p = s["ask_prob"]
                if ask_p is None or not (0.20 <= ask_p <= 0.80):
                    continue
                eff_cost = min(max(ask_p + novig_fee_per_contract(ask_p, is_maker=False), 0.01), 0.999)
                net_ev = (mod_p - eff_cost) / eff_cost
                cand = {
                    "label": f"{g['home_abbr'] if is_home_side else g['away_abbr']} {pts:+.1f}",
                    "side": "HOME" if is_home_side else "AWAY",
                    "line": pts,
                    "home_spread": h_sp,
                    "ask_prob": ask_p,
                    "mid_prob": s["mid_prob"],
                    "american_odds": prob_to_american(eff_cost),
                    "model_prob": round(mod_p, 4),
                    "net_ev_pct": round(net_ev * 100.0, 2),
                    "kelly_pct": round(fractional_kelly_binary(mod_p, eff_cost) * 100.0, 2),
                    "liquidity": s["liquidity"],
                    "is_main": mk["is_main"],
                    "url": s["url"],
                    "outcome_id": s["outcome_id"],
                }
                if best_sp is None or (cand["is_main"], cand["net_ev_pct"]) > (best_sp["is_main"], best_sp["net_ev_pct"]):
                    best_sp = cand

        best_tot = None
        for mk in novig_books.get("total") or []:
            if not _same_game(mk):
                continue
            for s in mk["sides"]:
                m_ou = re.match(r"^(Over|Under)\s+([0-9]+(?:\.[0-9]+)?)$", s["name"], re.I)
                if not m_ou:
                    continue
                ou = m_ou.group(1).upper()
                line = float(m_ou.group(2))
                p_o, p_u, _ = total_over_probabilities(proj_total, line, sig_t)
                mod_p = float(p_o) if ou == "OVER" else float(p_u)
                ask_p = s["ask_prob"]
                if ask_p is None or not (0.20 <= ask_p <= 0.80):
                    continue
                eff_cost = min(max(ask_p + novig_fee_per_contract(ask_p, is_maker=False), 0.01), 0.999)
                net_ev = (mod_p - eff_cost) / eff_cost
                cand = {
                    "label": f"{ou} {line:.1f}",
                    "side": ou,
                    "line": line,
                    "ask_prob": ask_p,
                    "mid_prob": s["mid_prob"],
                    "american_odds": prob_to_american(eff_cost),
                    "model_prob": round(mod_p, 4),
                    "net_ev_pct": round(net_ev * 100.0, 2),
                    "kelly_pct": round(fractional_kelly_binary(mod_p, eff_cost) * 100.0, 2),
                    "liquidity": s["liquidity"],
                    "is_main": mk["is_main"],
                    "url": s["url"],
                    "outcome_id": s["outcome_id"],
                }
                if best_tot is None or (cand["is_main"], cand["net_ev_pct"]) > (best_tot["is_main"], best_tot["net_ev_pct"]):
                    best_tot = cand

        if best_sp or best_tot:
            matched[gid] = {"spread_best": best_sp, "total_best": best_tot}
    return matched
