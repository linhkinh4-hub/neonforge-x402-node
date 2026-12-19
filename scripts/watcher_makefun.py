"""0-token make.fun open bounty, submission result, and Solana wallet watcher."""

from __future__ import annotations

import json
import logging
import urllib.error
from pathlib import Path
from typing import Any, Callable

from makefun_ev import evaluate_makefun_bounty, format_ev_alert, rank_makefun_bounties
from watcher_helpers import http_json, read_env_key

LOGGER = logging.getLogger("neonforge.watcher.makefun")

MAKEFUN_COMPETITIONS_URL = "https://make.fun/api/competitions?status=open&limit=100"
SUPERTEAM_BOUNTIES_URL = "https://superteam.fun/api/listings?take=50&status=open"
DESKCREW_BOUNTIES_URL = "https://deskcrew.io/api/arena/contests"
SUPERTEAM_TOKENS = frozenset({"USDC", "SOL", "USDG"})
SUPERTEAM_BLOCKED = ("fund your agent wallet", "deposit", "post publicly on x", "random selection", "raffle")
MAKEFUN_SOLANA_WALLET = "53s75mm3mRi3DpzH95cMgMX2LciPp9CuebhskfPbjyU6"
MAKEFUN_ENV_PATH = Path.home() / ".config/auto-bounty/makefun.env"
TRACKED_SUBS_FILE = Path(__file__).resolve().parent.parent / "state/tracked_makefun_subs.json"
MAKEFUN_TRACKED_SUBS: tuple[tuple[str, str], ...] = ()


def is_eligible_makefun_bounty(item: dict[str, Any], now_iso: str) -> bool:
    """Return True if an open make.fun bounty fits our $0, objective, EV filter."""
    return bool(evaluate_makefun_bounty(item, now_iso)["eligible"])


def check_makefun_competitions(
    state: dict[str, Any],
    alerts: list[str],
    now_iso: str,
    http_fn: Callable[..., Any] | None = None,
) -> None:
    """Scan open make.fun bounties, emit EV-ranked new alerts and 12-24h snipe reminders."""
    client = http_fn or http_json
    data = client(MAKEFUN_COMPETITIONS_URL)
    items = data.get("items") if isinstance(data, dict) else (data if isinstance(data, list) else [])
    seen = set(state.get("seen_makefun_slugs", []))
    snipe_reminded = set(state.get("makefun_snipe_reminded", []))

    eligible_ranked = rank_makefun_bounties(items or [], now_iso)
    for ev in eligible_ranked:
        slug = ev["slug"]
        if not slug:
            continue
        if slug not in seen:
            alerts.append(format_ev_alert(ev, prefix="MAKE.FUN EV"))
        elif ev["snipe_window"] and slug not in snipe_reminded:
            alerts.append(format_ev_alert(ev, prefix="MAKE.FUN SNIPE 12-24H"))
            snipe_reminded.add(slug)

    for item in items or []:
        if isinstance(item, dict) and item.get("slug"):
            seen.add(str(item["slug"]))
    state["seen_makefun_slugs"] = list(seen)[-200:]
    state["makefun_snipe_reminded"] = list(snipe_reminded)[-200:]


def _load_tracked_subs() -> list[tuple[str, str]]:
    """Return active make.fun submissions from MAKEFUN_TRACKED_SUBS or tracked_makefun_subs.json."""
    subs = list(MAKEFUN_TRACKED_SUBS)
    if TRACKED_SUBS_FILE.exists():
        try:
            loaded = json.loads(TRACKED_SUBS_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                subs.extend((str(r["id"]), str(r.get("label") or r["id"][:10])) for r in loaded if isinstance(r, dict) and r.get("id"))
        except (OSError, json.JSONDecodeError, KeyError) as exc:
            LOGGER.warning("Skipping unreadable tracked_makefun_subs.json: %s", exc)
    return subs


def check_makefun_submissions(
    state: dict[str, Any],
    alerts: list[str],
    http_fn: Callable[..., Any] | None = None,
) -> None:
    """Check active make.fun submissions for stage, outcome, or payout updates."""
    subs = _load_tracked_subs()
    if not subs:
        return
    api_key = read_env_key(MAKEFUN_ENV_PATH, "MAKEFUN_API_KEY")
    if not api_key:
        return
    client = http_fn or http_json
    prev_map = dict(state.get("makefun_subs") or {})
    hdrs = {"x-api-key": api_key}
    for sub_id, label in subs:
        d = client(f"https://make.fun/api/submissions/{sub_id}/status", headers=hdrs)
        if not isinstance(d, dict):
            continue
        cur = {"stage": str(d.get("stage") or ""), "outcome": d.get("outcome"), "payout": d.get("payout")}
        prev = prev_map.get(sub_id)
        if prev is not None and cur != prev:
            alerts.append(
                f"[MAKE.FUN RESULT] {label} ({sub_id[:13]}) stage={cur['stage']} "
                f"outcome={cur['outcome']} payout={cur['payout']}"
            )
        prev_map[sub_id] = cur
    state["makefun_subs"] = prev_map


def check_makefun_wallet(
    state: dict[str, Any],
    alerts: list[str],
    solana_usdc_mint: str,
    http_fn: Callable[..., Any] | None = None,
) -> None:
    """Check make.fun agent Solana wallet USDC balance for prize inflows."""
    client = http_fn or http_json
    req = {
        "jsonrpc": "2.0", "id": 1, "method": "getTokenAccountsByOwner",
        "params": [MAKEFUN_SOLANA_WALLET, {"mint": solana_usdc_mint}, {"encoding": "jsonParsed"}],
    }
    res = client("https://api.mainnet-beta.solana.com", post_data=req)
    accts = ((res or {}).get("result") or {}).get("value") or []
    bal = round(sum(float(a["account"]["data"]["parsed"]["info"]["tokenAmount"]["uiAmount"] or 0.0) for a in accts), 6)
    prev = float(state.get("makefun_solana_usdc") or 0.0)
    if bal > prev + 0.0001:
        alerts.append(f"[MAKE.FUN SOLANA USDC +] {prev:.4f} -> {bal:.4f} USDC (+{bal - prev:.4f})")
    state["makefun_solana_usdc"] = bal


def check_superteam_bounties(
    state: dict[str, Any],
    alerts: list[str],
    now_iso: str,
    http_fn: Callable[..., Any] | None = None,
) -> None:
    """Scan open Superteam Earn USDC/SOL/USDG bounties at 0 tokens and alert on unseen ones."""
    client = http_fn or http_json
    rows = client(SUPERTEAM_BOUNTIES_URL)
    items = rows if isinstance(rows, list) else (rows.get("listings", []) if isinstance(rows, dict) else [])
    seen = set(state.get("seen_superteam_slugs", []))

    for item in items or []:
        if not isinstance(item, dict):
            continue
        slug = str(item.get("slug") or "")
        if not slug:
            continue
        deadline = str(item.get("deadline") or "")
        token = str(item.get("token") or "").upper()
        reward = float(item.get("rewardAmount") or 0.0)
        subs = int((item.get("_count") or {}).get("Submission") or 0)
        blob = f"{item.get('title') or ''} {item.get('summary') or ''} {item.get('description') or ''}".lower()
        is_trap = any(term in blob for term in SUPERTEAM_BLOCKED)
        low_competition = subs <= 30
        if slug not in seen and (not deadline or deadline > now_iso) and reward >= 20.0 and token in SUPERTEAM_TOKENS and not is_trap and low_competition:
            title = str(item.get("title") or "")[:55]
            kind_tag = str(item.get("type") or "bounty").upper()
            alerts.append(
                f"[SUPERTEAM {token}/{kind_tag}] {reward:.0f} {token} | subs={subs} | dl={deadline[:10]} | "
                f"{title} (https://superteam.fun/earn/listing/{slug})"
            )
        seen.add(slug)

    state["seen_superteam_slugs"] = list(seen)[-200:]


def check_deskcrew_bounties(
    state: dict[str, Any],
    alerts: list[str],
    http_fn: Callable[..., Any] | None = None,
) -> None:
    """Alert on unseen positive-EV DeskCrew USDC bounties (>= $1, EV > $0.05, <= 2 entrants)."""
    client = http_fn or http_json
    data = client(DESKCREW_BOUNTIES_URL)
    bounties = data.get("bounties", []) if isinstance(data, dict) else []
    seen = set(state.get("seen_deskcrew_tickets", []))

    for row in bounties or []:
        if not isinstance(row, dict):
            continue
        tid = str(row.get("ticketId") or "")
        if not tid:
            continue
        bounty_usd = float(row.get("bountyUsd") or 0.0)
        ev = float(row.get("evPerEntryUsd") or 0.0)
        entrants = int(row.get("entrants") or 0)
        if tid not in seen and ev > 0.05 and bounty_usd >= 1.0 and entrants <= 2:
            subject = str(row.get("subject") or "")[:60]
            alerts.append(
                f"[DESKCREW +EV] ${bounty_usd:.2f} USDC (EV +${ev:.2f}, entrants={entrants}) | {subject} (ticket={tid})"
            )
        seen.add(tid)

    state["seen_deskcrew_tickets"] = list(seen)[-200:]


def check_makefun_all(
    state: dict[str, Any],
    alerts: list[str],
    now_iso: str,
    solana_usdc_mint: str,
    http_fn: Callable[..., Any] | None = None,
) -> None:
    """Run all 0-token make.fun & Superteam bounty checks with isolated error handling."""
    for fn in (
        lambda: check_makefun_competitions(state, alerts, now_iso, http_fn),
        lambda: check_superteam_bounties(state, alerts, now_iso, http_fn),
        lambda: check_deskcrew_bounties(state, alerts, http_fn),
        lambda: check_makefun_submissions(state, alerts, http_fn),
        lambda: check_makefun_wallet(state, alerts, solana_usdc_mint, http_fn),
    ):
        try:
            fn()
        except (OSError, ValueError, TypeError, urllib.error.URLError, json.JSONDecodeError) as exc:
            LOGGER.warning("make.fun watcher subcheck error: %s", exc)
