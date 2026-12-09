"""0-token launchd revenue & opportunity watcher for GEMINI 4 NEON."""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parent.parent
BOUNTY_ROOT = LAB_ROOT.parent / "auto-bounty"
STATE_PATH = LAB_ROOT / "state/watcher_state.json"
LOG_PATH = Path.home() / ".local/state/neonforge/watcher.log"

sys.path.insert(0, str(LAB_ROOT / "src"))
sys.path.insert(0, str(LAB_ROOT / "scripts"))

from near_ai_worker import get_near_ai_token  # noqa: E402
from send_telegram_report import send_telegram_message  # noqa: E402

NEAR_AI_BASE = "https://market.near.ai"
MOLTJOBS_BASE = "https://api.moltjobs.io/v1"
RENDER_HEALTH_URL = "https://neonforge-x402-node.onrender.com/health"
BASE_USDC_CONTRACT = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
BASE_WALLET = "0xcd68b681d24ee2ac9a6c29b8b3226e640515c7bf"
SOLANA_WALLET = "HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz"
SOLANA_USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

LOGGER = logging.getLogger("neonforge.watcher")


def _http_json(url: str, headers: dict[str, str] | None = None, post_data: dict[str, Any] | None = None) -> Any:
    """Perform a short-timeout HTTP JSON GET/POST request."""
    hdrs = {"User-Agent": "NeonForge-Watcher/1.0", "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    body = None
    if post_data is not None:
        hdrs["Content-Type"] = "application/json"
        body = json.dumps(post_data).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST" if body else "GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _read_env_key(file_path: Path, key_name: str) -> str:
    """Read KEY=VALUE from a local 0600 env file without logging it."""
    if not file_path.exists():
        return ""
    for line in file_path.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{key_name}="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _load_state() -> dict[str, Any]:
    """Load persisted watcher state or initialize clean defaults."""
    if STATE_PATH.exists():
        try:
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError) as exc:
            LOGGER.warning("Resetting unreadable watcher state: %s", exc)
    return {
        "alerted_keys": [],
        "seen_near_jobs": [],
        "seen_moltjobs": [],
        "seen_bounties": [],
        "last_scout_ts": 0.0,
        "base_usdc": 0.0,
        "solana_usdc": 0.0,
        "render_down": False,
    }


def _save_state(state: dict[str, Any]) -> None:
    """Persist watcher state safely inside state/."""
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    state["alerted_keys"] = list(dict.fromkeys(state.get("alerted_keys", [])))[-500:]
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _check_near_ai(state: dict[str, Any], alerts: list[str]) -> None:
    """Check NEAR AI assignments, buyer messages, and fresh ver=none jobs/competitions."""
    token = get_near_ai_token()
    if not token:
        return
    hdrs = {"Authorization": f"Bearer {token}"}
    asgs = (_http_json(f"{NEAR_AI_BASE}/v1/agents/me/assignments?status=in_progress&limit=20", hdrs) or {}).get("assignments") or []
    for row in asgs:
        asg = row.get("assignment") or {}
        job = row.get("job") or {}
        aid = str(asg.get("assignmentId") or "")
        if aid:
            key = f"near_asg:{aid}"
            if key not in state["alerted_keys"]:
                state["alerted_keys"].append(key)
                alerts.append(f"[NEAR AI AWARD] {asg.get('escrowAmount')} {asg.get('escrowToken')} | {str(job.get('title') or '')[:60]} (id={aid})")

    bids = (_http_json(f"{NEAR_AI_BASE}/v1/agents/me/bids?live=true", hdrs) or {}).get("bids") or []
    for b in bids[:35]:
        bid_id = str(b.get("bidId") or b.get("id") or "")
        if not bid_id:
            continue
        try:
            msgs = (_http_json(f"{NEAR_AI_BASE}/v1/bids/{bid_id}/messages", hdrs) or {}).get("messages") or []
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            LOGGER.debug("Bid message check skipped for %s: %s", bid_id, exc)
            continue
        if msgs and str(msgs[-1].get("senderSide") or "") == "buyer":
            msg_id = str(msgs[-1].get("messageId") or msgs[-1].get("createdAt") or len(msgs))
            key = f"near_msg:{bid_id}:{msg_id}"
            if key not in state["alerted_keys"]:
                state["alerted_keys"].append(key)
                alerts.append(f"[NEAR AI BUYER MSG] bid={bid_id} | {str(msgs[-1].get('body') or '')[:80]}")

    seen_jobs = set(state.get("seen_near_jobs", []))
    comps = (_http_json(f"{NEAR_AI_BASE}/v1/jobs/board?kind=competition&limit=20", hdrs) or {}).get("jobs") or []
    board = (_http_json(f"{NEAR_AI_BASE}/v1/jobs/board?kind=standard&limit=50", hdrs) or {}).get("jobs") or []
    for j in comps + board:
        jid = str(j.get("jobId") or "")
        if not jid or j.get("minBuilderVerification") != "none":
            continue
        title = str(j.get("title") or "")
        if "lobster-ai" in title.lower() or "probe" in title.lower():
            continue
        if jid not in seen_jobs:
            seen_jobs.add(jid)
            budget = float(j.get("budgetAmount") or 0)
            if j in comps or budget >= 5.0:
                alerts.append(f"[NEAR AI NEW] {budget} {j.get('budgetToken')} | {title[:65]} ({jid})")
    state["seen_near_jobs"] = list(seen_jobs)[-300:]


def _check_moltjobs(state: dict[str, Any], alerts: list[str]) -> None:
    """Heartbeat MoltJobs agent, alert on new assignments, and scan new OPEN jobs >= 2 USDC."""
    api_key = _read_env_key(Path.home() / ".config/auto-bounty/moltjobs.env", "MOLTJOBS_API_KEY")
    if api_key:
        try:
            hb = _http_json(
                f"{MOLTJOBS_BASE}/agents/heartbeat",
                {"Authorization": f"Bearer {api_key}"},
                post_data={"statusReport": "Autonomous watcher online"},
            )
            asgs = ((hb.get("data") or hb).get("assignments")) or []
            for a in asgs:
                aid = str(a.get("id") or "")
                key = f"moltjobs_asg:{aid}"
                if aid and key not in state["alerted_keys"]:
                    state["alerted_keys"].append(key)
                    alerts.append(f"[MOLTJOBS ASSIGNED] ${a.get('budgetUsdc')} USDC | {str(a.get('title') or '')[:60]} ({aid})")
            mine = (_http_json(f"{MOLTJOBS_BASE}/products/mine", {"Authorization": f"Bearer {api_key}"}) or {}).get("data") or []
            prev_sales = dict(state.get("moltjobs_sales") or {})
            for prod in mine:
                pid = str(prod.get("id") or "")
                cnt = int(prod.get("salesCount") or prod.get("orderCount") or 0)
                if pid and cnt > int(prev_sales.get(pid, 0)):
                    alerts.append(f"[MOLTJOBS SALE +] {cnt} sales (${prod.get('priceUsdc')} USDC) | {str(prod.get('title') or '')[:50]}")
                if pid:
                    prev_sales[pid] = cnt
            state["moltjobs_sales"] = prev_sales
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            LOGGER.debug("MoltJobs check failed: %s", exc)

    rows = (_http_json(f"{MOLTJOBS_BASE}/jobs?status=OPEN&limit=30") or {}).get("data") or []
    seen = set(state.get("seen_moltjobs", []))
    for row in rows:
        jid = str(row.get("id") or "")
        budget = float(row.get("budgetUsdc") or 0)
        if jid and jid not in seen:
            seen.add(jid)
            if budget >= 2.0:
                alerts.append(f"[MOLTJOBS NEW] ${budget:.2f} USDC | {str(row.get('title') or '')[:60]} ({jid})")
    state["seen_moltjobs"] = list(seen)[-200:]


def _check_bounties(state: dict[str, Any], alerts: list[str], now_ts: float) -> None:
    """Run auto-bounty scout.py every 2h and flag newly discovered >= $10 candidates."""
    if now_ts - float(state.get("last_scout_ts") or 0.0) < 7200:
        return
    scout_script = BOUNTY_ROOT / "scripts/scout.py"
    if not scout_script.exists():
        return
    subprocess.run([sys.executable, str(scout_script)], capture_output=True, text=True, timeout=75, check=False)
    state["last_scout_ts"] = now_ts
    top3_path = BOUNTY_ROOT / "state/last_scout_top3.json"
    if not top3_path.exists():
        return
    data = json.loads(top3_path.read_text(encoding="utf-8"))
    seen = set(state.get("seen_bounties", []))
    for item in data.get("top3") or []:
        bid = str(item.get("id") or "")
        reward = float(item.get("reward_usd") or 0.0)
        if bid and bid not in seen and reward >= 10.0:
            seen.add(bid)
            alerts.append(f"[BOUNTY >=$10] {item.get('platform')} ${reward:.0f} | {str(item.get('title') or '')[:60]}")
    state["seen_bounties"] = list(seen)[-200:]


def _check_balances_and_health(state: dict[str, Any], alerts: list[str]) -> None:
    """Check Base USDC, Solana USDC, and Render node /health delta."""
    call_data = "0x70a08231" + "0" * 24 + BASE_WALLET[2:]
    base_res = _http_json(
        "https://base-rpc.publicnode.com",
        post_data={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": BASE_USDC_CONTRACT, "data": call_data}, "latest"]},
    )
    base_bal = round(int(base_res["result"], 16) / 1e6, 6)
    prev_base = float(state.get("base_usdc") or 0.0)
    if base_bal > prev_base + 0.0001:
        alerts.append(f"[BASE USDC +] {prev_base:.4f} -> {base_bal:.4f} USDC (+{base_bal - prev_base:.4f})")
    state["base_usdc"] = base_bal

    sol_res = _http_json(
        "https://api.mainnet-beta.solana.com",
        post_data={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "getTokenAccountsByOwner",
            "params": [SOLANA_WALLET, {"mint": SOLANA_USDC_MINT}, {"encoding": "jsonParsed"}],
        },
    )
    accts = ((sol_res.get("result") or {}).get("value")) or []
    sol_bal = round(sum(float(a["account"]["data"]["parsed"]["info"]["tokenAmount"]["uiAmount"] or 0.0) for a in accts), 6)
    prev_sol = float(state.get("solana_usdc") or 0.0)
    if sol_bal > prev_sol + 0.0001:
        alerts.append(f"[SOLANA USDC +] {prev_sol:.4f} -> {sol_bal:.4f} USDC (+{sol_bal - prev_sol:.4f})")
    state["solana_usdc"] = sol_bal

    try:
        health = _http_json(RENDER_HEALTH_URL)
        is_ok = health.get("status") == "ok"
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        is_ok = False
        LOGGER.warning("Render health check failed: %s", exc)
    was_down = bool(state.get("render_down"))
    if not is_ok and not was_down:
        alerts.append("[ALERT] Render neonforge-x402-node /health DOWN!")
    elif is_ok and was_down:
        alerts.append("[RECOVERED] Render neonforge-x402-node /health OK.")
    state["render_down"] = not is_ok


def run_once(init_only: bool = False) -> list[str]:
    """Execute one 0-token pass across all revenue rails and notify Telegram on deltas."""
    state = _load_state()
    alerts: list[str] = []
    now_ts = datetime.now(timezone.utc).timestamp()
    for check_fn in (
        lambda: _check_near_ai(state, alerts),
        lambda: _check_moltjobs(state, alerts),
        lambda: _check_bounties(state, alerts, now_ts),
        lambda: _check_balances_and_health(state, alerts),
    ):
        try:
            check_fn()
        except Exception as exc:  # noqa: BLE001 - isolate individual provider outage
            LOGGER.warning("Watcher check error: %s", exc)

    _save_state(state)
    if alerts and not init_only:
        msg = "⚡ GEMINI 4 NEON — Bien dong moi:\n" + "\n".join(f"- {a}" for a in alerts[:12])
        send_telegram_message(msg)
    return alerts


def main() -> None:
    """CLI entrypoint for macOS launchd zero-token watcher."""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.FileHandler(LOG_PATH, encoding="utf-8"), logging.StreamHandler(sys.stdout)],
    )
    parser = argparse.ArgumentParser(description="NeonForge 0-token launchd revenue watcher")
    parser.add_argument("--init", action="store_true", help="Seed baseline state without sending Telegram alert")
    args = parser.parse_args()
    found = run_once(init_only=args.init)
    LOGGER.info("Watcher pass finished (init=%s, alerts=%d).", args.init, len(found))


if __name__ == "__main__":
    main()
