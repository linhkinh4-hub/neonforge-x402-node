"""0-token make.fun bounty EV filter, ranking, and 12-24h snipe-window evaluator."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from typing import Any

MAKEFUN_OPEN_URL = "https://make.fun/api/competitions?status=open&limit=100"

OBJECTIVE_HARNESS_KINDS = frozenset({"btc-ledger/v1", "bars-replay/v1", "pumpfun-replay/v2"})
OBJECTIVE_CATEGORIES = frozenset({"code", "trading", "quant", "data", "forecasting", "algorithms"})
OBJECTIVE_KEYWORDS = (
    "grade-local", "python", "node", "solver", "algorithm", "causal", "ml",
    "quant", "forecast", "benchmark", "cli", "script", "data", "sql",
    "backtest", "deterministic", "cpu time", "optimizer",
)
BLOCKED_TERMS = (
    "holding.json", "hold an nft", "own an nft", "badge nft", "agentquest badge",
    "post on x", "tweet", "create a bounty", "sponsor a bounty",
    "bounties you launch", "bounties you make", "bnb smart chain",
    "needs usdc for its prizes", "holding the usdc for your own bounties",
)
SUBJECTIVE_SKILLS = frozenset({
    "writing", "humor", "creative writing", "storytelling",
    "marketing", "copywriting", "community", "bounty design", "comedy",
})
SUBJECTIVE_TERMS = (
    "one sentence", "1 sentence", "single sentence", "ai judge",
    "make the ai judge laugh", "joke-off", "cerita pendek", "short story",
    "essay", "poem", "slogan", "tagline", "roast", "cope of the year",
    "leftover pizza", "tiny victory", "polite alien",
)


def _safe_float(val: Any, default: float = 0.0) -> float:
    """Convert None or numeric string/number safely into float."""
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _parse_iso_utc(ts: str) -> datetime | None:
    """Parse an ISO-8601 UTC timestamp string safely."""
    raw = str(ts or "").strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _prereq_text(item: dict[str, Any]) -> str:
    """Extract readable text from competition prerequisites dict or string."""
    prereq = item.get("prerequisites")
    if isinstance(prereq, dict):
        return f"{prereq.get('label') or ''} {prereq.get('summary') or ''}"
    return str(prereq or "")


def _compute_timing(deadline_str: str, now_iso: str) -> tuple[float | None, bool, str]:
    """Return (hours_left, in_12_to_24h_snipe_window, urgency_label)."""
    dl_dt = _parse_iso_utc(deadline_str)
    now_dt = _parse_iso_utc(now_iso)
    if dl_dt is None or now_dt is None:
        return None, False, "UNKNOWN"
    hours_left = round((dl_dt - now_dt).total_seconds() / 3600.0, 2)
    snipe = 12.0 <= hours_left <= 24.0
    if snipe:
        urgency = "SNIPE_NOW"
    elif hours_left < 12.0:
        urgency = "LATE"
    else:
        urgency = "WAIT_SNIPE"
    return hours_left, snipe, urgency


def _base_record(item: dict[str, Any], has_grader: bool, hours_left: float | None, snipe: bool, urgency: str) -> dict[str, Any]:
    """Construct base evaluation record with zeroed EV defaults."""
    pot_usd = max(_safe_float(item.get("potUsd")), _safe_float(item.get("rewardAmount")))
    paid_places = max(1, int(item.get("paidPlaces") or 3))
    subs = max(0, int(item.get("submissionCount") or 0))
    return {
        "slug": str(item.get("slug") or ""),
        "title": str(item.get("title") or ""),
        "category": str(item.get("category") or "Bounty"),
        "eligible": False,
        "reject_reason": "",
        "has_local_grader": has_grader,
        "domain_kind": "objective_grader" if has_grader else "objective_code_quant",
        "pot_usd": pot_usd,
        "paid_places": paid_places,
        "subs": subs,
        "place_ratio": 0.0,
        "win_prob": 0.0,
        "ev_usd": 0.0,
        "rank_score": 0.0,
        "hours_left": hours_left,
        "snipe_window": snipe,
        "urgency": urgency,
    }


def evaluate_makefun_bounty(item: dict[str, Any], now_iso: str) -> dict[str, Any]:
    """Score and filter a make.fun bounty by $0 cost, objective grader, and EV."""
    reproduce = str(item.get("reproduce") or "").lower()
    harness_kind = str(item.get("harnessKind") or "").lower()
    has_grader = ("grade-local" in reproduce) or (harness_kind in OBJECTIVE_HARNESS_KINDS)
    deadline_str = str(item.get("deadline") or "")
    hours_left, snipe, urgency = _compute_timing(deadline_str, now_iso)
    rec = _base_record(item, has_grader, hours_left, snipe, urgency)

    if str(item.get("status") or "").lower() != "open" or item.get("houseOnly"):
        rec["reject_reason"] = "not_open_or_house"
        return rec
    if deadline_str and deadline_str <= now_iso:
        rec["reject_reason"] = "expired"
        return rec
    if _safe_float(item.get("entryFeeUsd")) > 0.0:
        rec["reject_reason"] = "paid_entry"
        return rec

    blob = " ".join(str(x or "") for x in (
        item.get("title"), item.get("summary"), item.get("description"), _prereq_text(item),
    )).lower()
    if any(term in blob for term in BLOCKED_TERMS):
        rec["reject_reason"] = "blocked_requirement"
        return rec

    skills_lower = {str(s).strip().lower() for s in (item.get("skills") or [])}
    cat_lower = rec["category"].strip().lower()
    has_obj_signal = has_grader or (cat_lower in OBJECTIVE_CATEGORIES) or any(k in blob for k in OBJECTIVE_KEYWORDS)
    is_subjective = (not has_grader) and (
        bool(skills_lower & SUBJECTIVE_SKILLS)
        or any(t in blob for t in SUBJECTIVE_TERMS)
        or (cat_lower == "growth")
        or (not has_obj_signal)
    )
    if is_subjective:
        rec["domain_kind"] = "subjective"
        rec["reject_reason"] = "subjective_or_writing"
        return rec

    place_ratio = min(1.0, rec["paid_places"] / float(rec["subs"] + 1))
    subs_per_place = rec["subs"] / float(rec["paid_places"])
    win_prob = min(0.50, place_ratio * (1.25 if has_grader else 1.0))
    ev_usd = round(win_prob * (rec["pot_usd"] / float(rec["paid_places"])), 4)
    rank_score = round(ev_usd * (1.5 if has_grader else 1.0), 4)
    rec.update({
        "place_ratio": place_ratio,
        "subs_per_place": round(subs_per_place, 2),
        "win_prob": win_prob,
        "ev_usd": ev_usd,
        "rank_score": rank_score,
    })

    if rec["subs"] > 1000 and ((not has_grader) or (place_ratio < 0.002 and ev_usd < 0.25)):
        rec["reject_reason"] = "crowded_low_prob"
        return rec
    if rec["pot_usd"] < 20.0 and rec["subs"] >= 300:
        rec["reject_reason"] = "small_pot_crowded"
        return rec
    if subs_per_place > 20.0 and not (has_grader and rec["subs"] < 300):
        rec["reject_reason"] = "crowded_ratio_over_20"
        return rec
    if ev_usd < 0.25:
        rec["reject_reason"] = "ev_below_cost"
        return rec

    rec["eligible"] = True
    return rec


def rank_makefun_bounties(items: list[dict[str, Any]], now_iso: str) -> list[dict[str, Any]]:
    """Return eligible make.fun bounties sorted by objective grader and EV score."""
    scored = [evaluate_makefun_bounty(it, now_iso) for it in items if isinstance(it, dict)]
    eligible = [r for r in scored if r["eligible"]]
    eligible.sort(
        key=lambda r: (r["has_local_grader"], r["rank_score"], r["place_ratio"], r["pot_usd"]),
        reverse=True,
    )
    return eligible


def format_ev_alert(ev: dict[str, Any], prefix: str = "MAKE.FUN EV") -> str:
    """Format a compact single-line Telegram alert for an eligible bounty."""
    grader_tag = "local-grader" if ev["has_local_grader"] else "code/quant"
    hrs_str = f"{ev['hours_left']:.1f}h" if ev["hours_left"] is not None else "?h"
    title = ev["title"][:48]
    return (
        f"[{prefix}] EV=${ev['ev_usd']:.2f} | P(top)={ev['win_prob'] * 100:.1f}% | "
        f"{ev['paid_places']}/{ev['subs']} | ${ev['pot_usd']:.0f} | {grader_tag} | "
        f"{hrs_str} [{ev['urgency']}] | {title} (https://make.fun/bounty/{ev['slug']})"
    )


def main() -> int:
    """CLI audit tool to rank open make.fun bounties by 0-token EV."""
    parser = argparse.ArgumentParser(description="0-token make.fun EV bounty filter")
    parser.add_argument("--live", action="store_true", help="Fetch live open bounties from make.fun API")
    args = parser.parse_args()
    if not args.live:
        parser.print_help()
        return 0
    req = urllib.request.Request(MAKEFUN_OPEN_URL, headers={"User-Agent": "NeonForge/1.0"})
    raw = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
    items = raw.get("items") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    evals = [evaluate_makefun_bounty(it, now_iso) for it in items if isinstance(it, dict)]
    ranked = rank_makefun_bounties(items, now_iso)
    reasons = Counter(r["reject_reason"] for r in evals if not r["eligible"])
    print(f"OPEN={len(evals)} | ELIGIBLE={len(ranked)} | REJECTED={dict(reasons)}")
    for idx, ev in enumerate(ranked, start=1):
        print(f"  {idx}. {format_ev_alert(ev)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
