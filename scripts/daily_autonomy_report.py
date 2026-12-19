"""0-token daily on-chain, Render, Apify, Telegram, and auto-bounty tracker + 3-day evolution gate."""

from __future__ import annotations

import json
import logging
import re
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger("neonforge.autonomy_report")
ROOT_DIR = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT_DIR / "state" / "autonomy_metrics.json"
LOG_FILE = ROOT_DIR / "DAILY_AUTONOMY_LOG.md"
BOUNTY_FILE = ROOT_DIR.parent / "auto-bounty" / "state" / "last_scout_top3.json"

BASE_WALLET = "0xcd68b681d24ee2ac9a6c29b8b3226e640515c7bf"
BASE_USDC_CONTRACT = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
BASE_RPC_URL = "https://mainnet.base.org"

SOL_WALLET = "HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz"
SOL_USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SOL_USDG_MINT = "2u1tszSeqZ3qBWF3uNGPFc8TzMk2tdiwknnRMWGWjGWH"
SOL_RPC_URL = "https://api.mainnet-beta.solana.com"

RENDER_URL = "https://neonforge-x402-node.onrender.com"
TELEGRAM_PUBLIC_URL = "https://t.me/s/neonforge_alpha_live"
APIFY_ACTOR_ID = "L6AmIg1EqHeAlYP9Q"


def _post_json(url: str, payload: dict[str, Any], timeout: float = 12.0) -> dict[str, Any]:
    """Send HTTP POST JSON request with browser-safe User-Agent and decode JSON response."""
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "NeonForge-Metrics/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_text(url: str, timeout: float = 12.0) -> tuple[int, str, float]:
    """Fetch URL via HTTP GET and return (status_code, body_text, latency_ms)."""
    started = time.monotonic()
    req = urllib.request.Request(url, headers={"User-Agent": "NeonForge-Metrics/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", "ignore")
        return resp.status, raw, round((time.monotonic() - started) * 1000.0, 1)


def fetch_base_balances(warnings: list[str]) -> dict[str, float]:
    """Query Base mainnet ETH and USDC balances for the receiving EVM address."""
    eth_bal, usdc_bal = 0.0, 0.0
    try:
        eth_res = _post_json(
            BASE_RPC_URL,
            {"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [BASE_WALLET, "latest"]},
        )
        eth_bal = round(int(eth_res.get("result", "0x0"), 16) / 1e18, 6)
        call_data = f"0x70a08231{'0' * 24}{BASE_WALLET.lower().removeprefix('0x')}"
        usdc_res = _post_json(
            BASE_RPC_URL,
            {"jsonrpc": "2.0", "id": 2, "method": "eth_call", "params": [{"to": BASE_USDC_CONTRACT, "data": call_data}, "latest"]},
        )
        usdc_bal = round(int(usdc_res.get("result", "0x0"), 16) / 1e6, 6)
    except (OSError, ValueError, urllib.error.URLError) as exc:
        warnings.append(f"base_rpc: {exc}")
    return {"base_eth": eth_bal, "base_usdc": usdc_bal}


def _spl_mint_balance(mint: str, warnings: list[str]) -> float:
    """Query SPL token balance for SOL_WALLET and mint via Solana JSON-RPC."""
    try:
        res = _post_json(
            SOL_RPC_URL,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "getTokenAccountsByOwner",
                "params": [SOL_WALLET, {"mint": mint}, {"encoding": "jsonParsed"}],
            },
        )
        total = 0.0
        for acc in (res.get("result") or {}).get("value") or []:
            info = ((acc.get("account") or {}).get("data") or {}).get("parsed", {}).get("info", {})
            ui_amt = (info.get("tokenAmount") or {}).get("uiAmount")
            total += float(ui_amt or 0.0)
        return round(total, 6)
    except (OSError, ValueError, urllib.error.URLError) as exc:
        warnings.append(f"solana_spl({mint[:6]}): {exc}")
        return 0.0


def fetch_solana_balances(warnings: list[str]) -> dict[str, float]:
    """Query Solana mainnet SOL, USDC, and USDG balances."""
    sol_bal = 0.0
    try:
        res = _post_json(SOL_RPC_URL, {"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [SOL_WALLET]})
        lamports = int((res.get("result") or {}).get("value") or 0)
        sol_bal = round(lamports / 1e9, 6)
    except (OSError, ValueError, urllib.error.URLError) as exc:
        warnings.append(f"solana_rpc: {exc}")
    return {
        "sol": sol_bal,
        "sol_usdc": _spl_mint_balance(SOL_USDC_MINT, warnings),
        "sol_usdg": _spl_mint_balance(SOL_USDG_MINT, warnings),
    }


def fetch_render_status(warnings: list[str]) -> dict[str, Any]:
    """Check Render /health and extract live telemetry row counts from homepage."""
    status, latency_ms, telemetry_rows, settled_events = 0, 0.0, 0, 0
    try:
        status, _, latency_ms = _get_text(f"{RENDER_URL}/health")
        _, html_body, _ = _get_text(RENDER_URL)
        if "No x402 settlements yet" not in html_body:
            tbl_match = re.search(r"Recent Telemetry.*?<tbody>?(.*?)</table>", html_body, re.DOTALL | re.IGNORECASE)
            if tbl_match:
                rows = re.findall(r"<tr><td>", tbl_match.group(1))
                telemetry_rows = len(rows)
                settled_events = len(re.findall(r"paid_success|settlement", tbl_match.group(1), re.IGNORECASE))
    except (OSError, urllib.error.URLError) as exc:
        warnings.append(f"render: {exc}")
    return {
        "http_status": status,
        "latency_ms": latency_ms,
        "telemetry_rows": telemetry_rows,
        "settled_events": settled_events,
    }


def fetch_telegram_stats(warnings: list[str]) -> dict[str, Any]:
    """Parse public Telegram channel HTML for subscribers, posts, and total views."""
    subs, posts, total_views = "0", 0, 0
    try:
        _, body, _ = _get_text(TELEGRAM_PUBLIC_URL)
        posts = body.count("tgme_widget_message_wrap")
        sub_m = re.search(r"tgme_channel_info_counter\">.*?counter_value\">([^<]+)<", body, re.DOTALL)
        if sub_m:
            subs = sub_m.group(1).strip()
        for raw_v in re.findall(r"tgme_widget_message_views\">([^<]+)<", body):
            clean = raw_v.strip().upper()
            if clean.endswith("K"):
                total_views += int(float(clean[:-1]) * 1000)
            elif clean.isdigit():
                total_views += int(clean)
    except (OSError, ValueError, urllib.error.URLError) as exc:
        warnings.append(f"telegram: {exc}")
    return {"subscribers": subs, "posts": posts, "views_total": total_views}


def fetch_apify_stats(warnings: list[str]) -> dict[str, Any]:
    """Query Apify Actor stats via apify-cli when locally authenticated."""
    info: dict[str, Any] = {"is_public": False, "runs": 0, "users": 0, "users_7d": 0}
    if not (Path.home() / ".apify" / "auth.json").exists():
        return info
    try:
        proc = subprocess.run(
            ["npx", "-y", "apify-cli", "actors", "info", APIFY_ACTOR_ID, "--json"],
            capture_output=True, text=True, timeout=15, check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout)
            stats = data.get("stats") or {}
            info = {
                "is_public": bool(data.get("isPublic")),
                "runs": int(stats.get("totalRuns") or 0),
                "users": int(stats.get("totalUsers") or 0),
                "users_7d": int(stats.get("totalUsers7Days") or 0),
            }
        else:
            warnings.append(f"apify_cli rc={proc.returncode}")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        warnings.append(f"apify_cli: {exc}")
    return info


def read_bounty_snapshot(warnings: list[str]) -> dict[str, Any]:
    """Read latest auto-bounty scout state from disk when available."""
    if not BOUNTY_FILE.exists():
        return {"raw": 0, "eligible": 0, "top_title": "-"}
    try:
        data = json.loads(BOUNTY_FILE.read_text(encoding="utf-8"))
        top = (data.get("top3") or [{}])[0] if data.get("top3") else {}
        return {
            "raw": int(data.get("raw_count") or 0),
            "eligible": int(data.get("eligible_count") or 0),
            "top_title": str(top.get("title") or "-")[:48],
        }
    except (OSError, json.JSONDecodeError) as exc:
        warnings.append(f"bounty_read: {exc}")
        return {"raw": 0, "eligible": 0, "top_title": "-"}


def _load_kpi_ledger() -> dict[str, float]:
    """Read real_revenue_ledger.json as single source of truth for KPI target & verifier baseline."""
    ledger_path = ROOT_DIR / "state" / "real_revenue_ledger.json"
    kpi_target, baseline, explicit_ext = 20.0, 0.117, 0.0
    if ledger_path.exists():
        try:
            data = json.loads(ledger_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                kpi_target = float(data.get("kpi_target_usd") or 20.0)
                baseline = float(data.get("verifier_test_baseline_usd") or 0.117)
                explicit_ext = sum(float(e.get("amount_usd") or 0.0) for e in (data.get("external_customer_entries") or []) if isinstance(e, dict))
        except (OSError, json.JSONDecodeError):
            pass
    return {"kpi_target": kpi_target, "baseline": baseline, "explicit_ext": explicit_ext}


def _evaluate_evolution_gate(snapshots: list[dict[str, Any]], start_iso: str) -> dict[str, Any]:
    """Determine v5.0 channel status using external customer revenue only (frozen legacy booths)."""
    days_elapsed = max(0, (datetime.now(timezone.utc).date() - datetime.fromisoformat(start_iso).date()).days)
    latest = snapshots[-1]
    total_usdc = latest["base_usdc"] + latest["sol_usdc"] + latest["sol_usdg"]
    ledger = _load_kpi_ledger()
    external_usd = round(max(0.0, total_usdc - ledger["baseline"]) + ledger["explicit_ext"], 4)
    actions = [
        "x402_node: FROZEN_0TOKEN",
        "apify: FROZEN_0TOKEN",
        "telegram: FROZEN_0TOKEN",
        f"kpi: ${external_usd:.4f} / ${ledger['kpi_target']:.2f}",
    ]
    return {
        "days_elapsed": days_elapsed,
        "review_due": days_elapsed > 0 and days_elapsed % 3 == 0,
        "external_usd": external_usd,
        "kpi_target": ledger["kpi_target"],
        "verifier_usd": round(min(total_usdc, ledger["baseline"]), 4),
        "recommendations": actions,
    }


def _render_markdown(state: dict[str, Any], gate: dict[str, Any], warnings: list[str]) -> str:
    """Format state metrics into clean Markdown table for DAILY_AUTONOMY_LOG.md (v5.0)."""
    latest = state["snapshots"][-1]
    total_stable = latest["base_usdc"] + latest["sol_usdc"] + latest["sol_usdg"]
    lines = [
        "# NeonForge Daily Autonomy & Revenue Log (v5.0)",
        "",
        f"- **Updated (UTC):** `{latest['timestamp_utc']}` | **External Customer KPI:** `${gate['external_usd']:.4f} / ${gate['kpi_target']:.2f}` | **Verifier/Excluded:** `${gate['verifier_usd']:.4f}`",
        f"- **On-Chain Total:** `{total_stable:.4f} USDC/USDG` (Base: `{latest['base_usdc']:.4f}` USDC, `{latest['base_eth']:.6f}` ETH | Solana: `{latest['sol_usdc']:.4f}` USDC, `{latest['sol_usdg']:.4f}` USDG, `{latest['sol']:.6f}` SOL)",
        f"- **Render Node (webhook host):** `HTTP {latest['render_http']}` ({latest['latency_ms']} ms) | Telemetry Rows: `{latest['render_rows']}` | Settled: `{latest['render_settled']}`",
        f"- **Apify Actor (`L6AmIg1EqHeAlYP9Q`, FROZEN):** Public=`{latest['apify_is_public']}` | Runs=`{latest['apify_runs']}` | Users=`{latest['apify_users']}`",
        f"- **Telegram `@neonforge_alpha_live` (FROZEN):** Subscribers=`{latest['tg_subs']}` | Posts=`{latest['tg_posts']}` | Views=`{latest['tg_views']}`",
        f"- **auto-bounty Scout:** Raw=`{latest['bounty_raw']}` | Eligible=`{latest['bounty_eligible']}` | Top=`{latest['bounty_top']}`",
        f"- **Channel Status:** {' · '.join(gate['recommendations'])}",
        f"- **Warnings:** `{', '.join(warnings) if warnings else 'None'}`",
        "",
        "## Daily Snapshots",
        "| Date (UTC) | Stable Total | Render HTTP | Apify Runs/Users | TG Posts/Views | Bounty Eligible |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for s in reversed(state["snapshots"][-30:]):
        st = s["base_usdc"] + s["sol_usdc"] + s["sol_usdg"]
        lines.append(
            f"| {s['date']} | {st:.4f} | {s['render_http']} ({s['render_latency_ms']}ms) | "
            f"{s['apify_runs']}/{s['apify_users']} | {s['tg_posts']}/{s['tg_views']} | {s['bounty_eligible']} |"
        )
    return "\n".join(lines) + "\n"


def run_report() -> dict[str, Any]:
    """Collect 0-token metrics, persist JSON state, and write DAILY_AUTONOMY_LOG.md."""
    warnings: list[str] = []
    base, sol = fetch_base_balances(warnings), fetch_solana_balances(warnings)
    render, tg = fetch_render_status(warnings), fetch_telegram_stats(warnings)
    apify, bounty = fetch_apify_stats(warnings), read_bounty_snapshot(warnings)
    now_utc = datetime.now(timezone.utc)
    today = now_utc.date().isoformat()
    snapshot = {
        "date": today, "timestamp_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        **base, **sol, "render_http": render["http_status"], "render_latency_ms": render["latency_ms"],
        "render_rows": render["telemetry_rows"], "render_settled": render["settled_events"],
        "apify_is_public": apify["is_public"], "apify_runs": apify["runs"], "apify_users": apify["users"],
        "tg_subs": tg["subscribers"], "tg_posts": tg["posts"], "tg_views": tg["views_total"],
        "bounty_raw": bounty["raw"], "bounty_eligible": bounty["eligible"], "bounty_top": bounty["top_title"],
    }
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {"experiment_started_at": today, "snapshots": []}
    snapshots = [s for s in state.get("snapshots", []) if s.get("date") != today]
    snapshots.append(snapshot)
    state["snapshots"] = snapshots[-90:]
    gate = _evaluate_evolution_gate(state["snapshots"], state["experiment_started_at"])
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    LOG_FILE.write_text(_render_markdown(state, gate, warnings), encoding="utf-8")
    return {"snapshot": snapshot, "gate": gate, "warnings": warnings}


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    print(json.dumps(run_report(), ensure_ascii=False))
