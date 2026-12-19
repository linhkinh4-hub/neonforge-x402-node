"""Markdown scoreboard, daily log, funnel summary, and Obsidian sync helpers."""

from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

from funnel_tracker import FUNNEL_PATH, format_funnel_line, summarize_funnel

LOGGER = logging.getLogger("neonforge.telemetry.render")
OBSIDIAN_DIR = Path("/Users/dangthithuylinh/Documents/Obsidian Vault/99_NeonForge_Autonomy_OS")
FROZEN_CHANNELS = frozenset({"x402_node", "apify_solana_poly", "apify_multi_ats", "telegram_alpha"})


def load_revenue_ledger(ledger_path: Path, stable_onchain: float) -> dict[str, Any]:
    """Split on-chain/platform revenue strictly into external customer KPI vs verifier test."""
    default: dict[str, Any] = {"kpi_target_usd": 20.0, "verifier_test_baseline_usd": 0.11, "external_customer_entries": []}
    if ledger_path.exists():
        try:
            loaded = json.loads(ledger_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                default.update(loaded)
        except (OSError, json.JSONDecodeError) as exc:
            LOGGER.warning("Failed to read real_revenue_ledger.json: %s", exc)

    baseline = float(default.get("verifier_test_baseline_usd") or 0.0)
    entries = default.get("external_customer_entries") or []
    explicit_ext = sum(float(e.get("amount_usd") or 0.0) for e in entries if isinstance(e, dict))
    verifier_usd = round(min(stable_onchain, baseline), 6)
    onchain_delta = max(0.0, round(stable_onchain - baseline, 6))
    return {
        "kpi_target_usd": float(default.get("kpi_target_usd") or 20.0),
        "external_usd": round(explicit_ext + onchain_delta, 6),
        "explicit_external_usd": round(explicit_ext, 6),
        "onchain_unclassified_delta_usd": onchain_delta,
        "verifier_usd": verifier_usd,
        "external_by_channel": {str(e.get("channel") or ""): float(e.get("amount_usd") or 0.0) for e in entries if isinstance(e, dict)},
    }


def _verdict(key: str, age_days: int, ext_rev_usd: float, ext_usage: bool) -> str:
    """Compute v5.0 channel status: frozen legacy booths vs active 72h conversion focus."""
    if key in FROZEN_CHANNELS:
        return "FROZEN_0TOKEN"
    if ext_rev_usd > 0.0:
        return "EXPAND"
    if age_days >= 3 and not ext_usage:
        return "PIVOT_DUE"
    return "ACTIVE_PUSH" if ext_usage else f"INCUBATE_D{age_days}/3"


def build_channels(snap: dict[str, Any], launches: dict[str, str], today: date, ledger: dict[str, Any]) -> list[dict[str, Any]]:
    """Build per-channel P&L and v5.0 status rows separating external vs verifier revenue."""
    def age(key: str) -> int:
        return max(0, (today - date.fromisoformat(launches.get(key, today.isoformat()))).days)

    a1, a2 = snap["apify"]["L6AmIg1EqHeAlYP9Q"], snap["apify"]["xgcTq8bKnoKO2OKkS"]
    pr_str = ", ".join(f"{k}={v.get('state')}({v.get('comments', 0)}c)" if isinstance(v, dict) else f"{k}={v}" for k, v in snap["prs"].items())
    ext_map = ledger["external_by_channel"]
    x402_ext = round(ext_map.get("x402_node", 0.0) + ledger["onchain_unclassified_delta_usd"], 4)
    funnel = summarize_funnel(FUNNEL_PATH, days=7)["window"]
    services_ext = round(ext_map.get("human_services", 0.0), 4)
    rows = [
        ("human_services", "Human Services (CapCut/TTS/PDF)", services_ext, 0.0, True, f"Submitted={funnel['submitted']} Paid={services_ext:.2f}", "Primary focus: VN direct + Fiverr/Upwork demos"),
        ("auto_bounty", "EV Bounty & NEAR/Superteam Scout", ext_map.get("auto_bounty", 0.0), 0.0, snap["bounty_eligible"] > 0, f"Raw={snap['bounty_raw']} Eligible={snap['bounty_eligible']}", "Strict EV (subs/places<=20) + fresh GH <6h 0-PR"),
        ("x402_node", "NeonForge x402/MCP/A2A", x402_ext, ledger["verifier_usd"], False, f"HTTP {snap['render_http']} ; {pr_str}", "FROZEN: passive webhook/bot host only"),
        ("apify_solana_poly", "Apify Solana/Polymarket Intel", ext_map.get("apify_solana_poly", 0.0), 0.0, False, f"Public={a1['is_public']} Runs={a1['runs']} Users={a1['users']}", "FROZEN (0 external buyers)"),
        ("apify_multi_ats", "Apify Multi-ATS Jobs Scraper", ext_map.get("apify_multi_ats", 0.0), 0.0, False, f"Public={a2['is_public']} Runs={a2['runs']} Users={a2['users']}", "FROZEN (0 external buyers)"),
        ("telegram_alpha", "Telegram @neonforge_alpha_live", 0.0, 0.0, False, f"Subs={snap['tg_subs']} Posts={snap['tg_posts']} Views={snap['tg_views']}", "FROZEN: 4h Alpha digest stopped"),
    ]
    return [
        {
            "key": k, "channel": name, "launched": launches.get(k, today.isoformat()),
            "age_days": age(k), "ext_usd": round(ext_r, 4), "ver_usd": round(ver_r, 4),
            "usage": usage_str, "verdict": _verdict(k, age(k), ext_r, active), "next_action": nxt,
        }
        for k, name, ext_r, ver_r, active, usage_str, nxt in rows
    ]


def render_scoreboard(snap: dict[str, Any], channels: list[dict[str, Any]], warnings: list[str], ledger: dict[str, Any]) -> str:
    """Render PNL_SCOREBOARD.md separating External Customer KPI from Verifier Bot tests."""
    funnel_line = format_funnel_line(summarize_funnel(FUNNEL_PATH, days=7))
    lines = [
        "# NeonForge Autonomy OS — Asset P&L Scoreboard (v5.0)", "",
        f"- **Updated (UTC):** `{snap['timestamp_utc']}`",
        f"- **External Customer Revenue (KPI):** **`${ledger['external_usd']:.4f} / ${ledger['kpi_target_usd']:.2f} USD`**",
        f"- **Verifier Bot Test Revenue (Excluded):** `${ledger['verifier_usd']:.4f} USD` (Base USDC `{snap['base_usdc']:.4f}`, Solana `{snap['sol_usdc'] + snap['sol_usdg']:.4f}`)",
        f"- **Conversion Funnel:** {funnel_line}",
        f"- **Warnings:** `{', '.join(warnings) if warnings else 'None'}`", "",
        "| Channel | Launched | Age (d) | External Rev (USD) | Verifier Test (USD) | Traffic / State | Status | Next Action |",
        "|---|---|---:|---:|---:|---|---|---|",
    ]
    for c in channels:
        lines.append(f"| {c['channel']} | {c['launched']} | {c['age_days']} | {c['ext_usd']:.4f} | {c['ver_usd']:.4f} | {c['usage']} | `{c['verdict']}` | {c['next_action']} |")
    return "\n".join(lines) + "\n"


def render_daily_log(state: dict[str, Any], channels: list[dict[str, Any]], warnings: list[str], ledger: dict[str, Any]) -> str:
    """Render DAILY_AUTONOMY_LOG.md summary and snapshot table."""
    latest = state["snapshots"][-1]
    verdicts = " · ".join(f"{c['key']}:{c['verdict']}" for c in channels)
    a1, a2 = latest["apify"]["L6AmIg1EqHeAlYP9Q"], latest["apify"]["xgcTq8bKnoKO2OKkS"]
    pr_summary = " · ".join(f"{k}={v.get('state')}({v.get('comments', 0)}c)" if isinstance(v, dict) else f"{k}={v}" for k, v in latest["prs"].items())
    funnel_line = format_funnel_line(summarize_funnel(FUNNEL_PATH, days=7))
    lines = [
        "# NeonForge Daily Autonomy & Revenue Log (v5.0)", "",
        f"- **Updated (UTC):** `{latest['timestamp_utc']}` | **External Customer KPI:** `${ledger['external_usd']:.4f} / ${ledger['kpi_target_usd']:.2f}` | **Verifier Test (Excluded):** `${ledger['verifier_usd']:.4f}`",
        f"- **Conversion Funnel:** {funnel_line}",
        f"- **Render Node:** `HTTP {latest['render_http']}` ({latest['latency_ms']} ms) | Settled=`{latest['render_settled']}` | PRs: {pr_summary}",
        f"- **Apify Actors (FROZEN):** Intel(`{a1['is_public']}`, {a1['runs']}/{a1['users']}) | Multi-ATS(`{a2['is_public']}`, {a2['runs']}/{a2['users']})",
        f"- **Telegram `@neonforge_alpha_live` (FROZEN):** Subs=`{latest['tg_subs']}` Posts=`{latest['tg_posts']}` Views=`{latest['tg_views']}` | **EV Bounty:** Raw=`{latest['bounty_raw']}` Eligible=`{latest['bounty_eligible']}`",
        f"- **Channel Status:** {verdicts}",
        f"- **Warnings:** `{', '.join(warnings) if warnings else 'None'}`", "",
        "## Daily Snapshots",
        "| Date (UTC) | On-Chain Stable | Render | Apify1 (R/U) | Apify2 (R/U) | TG (P/V) | Bounty |",
        "|---|---:|---|---:|---:|---:|---:|",
    ]
    for s in reversed(state["snapshots"][-30:]):
        st = s["base_usdc"] + s["sol_usdc"] + s["sol_usdg"]
        s1, s2 = s["apify"]["L6AmIg1EqHeAlYP9Q"], s["apify"]["xgcTq8bKnoKO2OKkS"]
        lines.append(f"| {s['date']} | {st:.4f} | {s['render_http']} ({s['latency_ms']}ms) | {s1['runs']}/{s1['users']} | {s2['runs']}/{s2['users']} | {s['tg_posts']}/{s['tg_views']} | {s['bounty_eligible']} |")
    return "\n".join(lines) + "\n"


def sync_obsidian(snap: dict[str, Any], scoreboard_md: str, daily_log_md: str, base_wallet: str, sol_wallet: str) -> None:
    """Write isolated hub, scoreboard, and daily note into Obsidian 99_NeonForge_Autonomy_OS."""
    daily_dir = OBSIDIAN_DIR / "Daily_Logs"
    daily_dir.mkdir(parents=True, exist_ok=True)
    hub_md = f"---\ntags: [neonforge, autonomy, hub]\n---\n# NeonForge Autonomy OS Hub\n\n- **Last Sync (UTC):** `{snap['timestamp_utc']}`\n- **Scoreboard:** [[PNL_Scoreboard]]\n- **Latest Daily Log:** [[Daily_Logs/{snap['date']}]]\n- **Wallets:** Base `{base_wallet}` | Solana `{sol_wallet}`\n"
    (OBSIDIAN_DIR / "00_Autonomy_Hub.md").write_text(hub_md, encoding="utf-8")
    (OBSIDIAN_DIR / "PNL_Scoreboard.md").write_text("---\ntags: [neonforge, pnl]\n---\n" + scoreboard_md, encoding="utf-8")
    (daily_dir / f"{snap['date']}.md").write_text("---\ntags: [neonforge, daily]\n---\n" + daily_log_md + "\nLink: [[00_Autonomy_Hub]] · [[PNL_Scoreboard]]\n", encoding="utf-8")
