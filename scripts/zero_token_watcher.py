"""0-token launchd revenue & opportunity watcher for GEMINI 4 NEON (v4.1)."""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

LAB_ROOT = Path(__file__).resolve().parent.parent
BOUNTY_ROOT = LAB_ROOT.parent / "auto-bounty"
STATE_PATH = LAB_ROOT / "state/watcher_state.json"
WAKEUP_PATH = LAB_ROOT / "state/pending_wakeups.json"
ACTION_QUEUE_PATH = LAB_ROOT / "state/action_queue.json"
LOG_PATH = Path.home() / ".local/state/neonforge/watcher.log"
ICT_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

sys.path.insert(0, str(LAB_ROOT / "src"))
sys.path.insert(0, str(LAB_ROOT / "scripts"))

from funnel_tracker import format_funnel_line, log_funnel_event, summarize_funnel  # noqa: E402
from near_ai_worker import get_near_ai_token  # noqa: E402
from send_telegram_report import send_telegram_message  # noqa: E402
from telemetry_collector import run_collector  # noqa: E402
from watcher_helpers import (  # noqa: E402
    append_action_queue, bounded_ordered, check_moltjobs_watched_job, check_tracked_github_items,
    classify_base_usdc_inflows, http_json, is_bounty_noise, is_fresh_moltjobs_icebreaker,
    is_fresh_near_icebreaker, read_env_key, record_pending_wakeups,
)
from watcher_makefun import check_makefun_all  # noqa: E402

NEAR_AI_BASE = "https://market.near.ai"
MOLTJOBS_BASE = "https://api.moltjobs.io/v1"
RENDER_HEALTH_URL = "https://neonforge-x402-node.onrender.com/health"
BASE_RPC_URL = "https://base-rpc.publicnode.com"
BASE_USDC_CONTRACT = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
BASE_WALLET = "0xcd68b681d24ee2ac9a6c29b8b3226e640515c7bf"
SOLANA_WALLET = "HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz"
SOLANA_USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

LOGGER = logging.getLogger("neonforge.watcher")


def _default_state() -> dict[str, Any]:
    """Return baseline watcher state structure with all v4.1 keys."""
    return {
        "alerted_keys": [], "seen_near_jobs": [], "seen_moltjobs": [],
        "seen_bounties": [], "seen_base_txs": [], "verifier_base_usdc": 0.0,
        "gh_items": {}, "last_gh_ts": 0.0, "last_scout_ts": 0.0,
        "seen_makefun_slugs": [], "makefun_subs": {}, "makefun_solana_usdc": 0.0,
        "base_usdc": 0.0, "solana_usdc": 0.0, "render_down": False,
        "render_fail_streak": 0, "last_daily_report_date": "",
    }


def _load_state() -> dict[str, Any]:
    """Load persisted watcher state and safely backfill any new v4.1 keys."""
    defaults = _default_state()
    if STATE_PATH.exists():
        try:
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                defaults.update(data)
                return defaults
        except (OSError, json.JSONDecodeError) as exc:
            LOGGER.warning("Resetting unreadable watcher state: %s", exc)
    return defaults


def _save_state(state: dict[str, Any]) -> None:
    """Persist watcher state safely inside state/."""
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    state["alerted_keys"] = list(dict.fromkeys(state.get("alerted_keys", [])))[-500:]
    state["seen_base_txs"] = list(dict.fromkeys(state.get("seen_base_txs", [])))[-200:]
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _check_near_board(hdrs: dict[str, str], state: dict[str, Any], alerts: list[str]) -> None:
    """Scan NEAR AI competitions and standard board for fresh >= $1 ice-breaker jobs."""
    seen_list = list(state.get("seen_near_jobs", []))
    seen_jobs = set(seen_list)
    new_jids: list[str] = []
    comps = (http_json(f"{NEAR_AI_BASE}/v1/jobs/board?kind=competition&limit=20", hdrs) or {}).get("jobs") or []
    board = (http_json(f"{NEAR_AI_BASE}/v1/jobs/board?kind=standard&limit=50", hdrs) or {}).get("jobs") or []
    comp_ids = {str(j.get("jobId") or "") for j in comps}
    for j in comps + board:
        jid = str(j.get("jobId") or "")
        if not jid or jid in seen_jobs:
            continue
        seen_jobs.add(jid)
        new_jids.append(jid)
        if is_fresh_near_icebreaker(j, is_comp=(jid in comp_ids)):
            budget = float(j.get("budgetAmount") or 0)
            title = str(j.get("title") or "")
            alerts.append(f"[NEAR AI FRESH] {budget} {j.get('budgetToken')} | {title[:65]} ({jid})")
    state["seen_near_jobs"] = bounded_ordered(seen_list, new_jids, 300)


def _fetch_bid_buyer_alert(bid: dict[str, Any], hdrs: dict[str, str], alerted_keys: set[str]) -> tuple[str, str] | None:
    """Fetch messages for one non-lobster-ai bid and return (alert_key, alert_text) if buyer replied."""
    bid_id = str(bid.get("bidId") or bid.get("id") or "")
    if not bid_id:
        return None
    try:
        msgs = (http_json(f"{NEAR_AI_BASE}/v1/bids/{bid_id}/messages", hdrs) or {}).get("messages") or []
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        LOGGER.debug("Bid message check skipped for %s: %s", bid_id, exc)
        return None
    if msgs and str(msgs[-1].get("senderSide") or "") == "buyer":
        msg_id = str(msgs[-1].get("messageId") or msgs[-1].get("createdAt") or len(msgs))
        key = f"near_msg:{bid_id}:{msg_id}"
        if key not in alerted_keys:
            return key, f"[NEAR AI BUYER MSG] bid={bid_id} | {str(msgs[-1].get('body') or '')[:80]}"
    return None


def _is_lobster_ai_bid(bid: dict[str, Any]) -> bool:
    """Return True if a NEAR AI bid belongs to the slow lobster-ai buyer."""
    job = bid.get("job") if isinstance(bid.get("job"), dict) else {}
    meta = f"{bid.get('jobTitle') or ''} {job.get('title') or ''} {job.get('creatorAccountId') or ''} {bid.get('creatorAccountId') or ''}".lower()
    return "lobster-ai" in meta


def _check_near_ai(state: dict[str, Any], alerts: list[str]) -> None:
    """Check NEAR AI assignments, non-lobster buyer messages concurrently, and fresh board jobs."""
    token = get_near_ai_token()
    if not token:
        return
    hdrs = {"Authorization": f"Bearer {token}"}
    asgs = (http_json(f"{NEAR_AI_BASE}/v1/agents/me/assignments?status=in_progress&limit=20", hdrs) or {}).get("assignments") or []
    for row in asgs:
        asg, job = row.get("assignment") or {}, row.get("job") or {}
        aid = str(asg.get("assignmentId") or "")
        key = f"near_asg:{aid}"
        if aid and key not in state["alerted_keys"]:
            state["alerted_keys"].append(key)
            alerts.append(f"[NEAR AI AWARD] {asg.get('escrowAmount')} {asg.get('escrowToken')} | {str(job.get('title') or '')[:60]} (id={aid})")

    bids = (http_json(f"{NEAR_AI_BASE}/v1/agents/me/bids?live=true", hdrs) or {}).get("bids") or []
    active_bids = [b for b in bids if isinstance(b, dict) and not _is_lobster_ai_bid(b)][:35]
    alerted_set = set(state.get("alerted_keys", []))
    if active_bids:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for found in pool.map(lambda b: _fetch_bid_buyer_alert(b, hdrs, alerted_set), active_bids):
                if found:
                    key, text = found
                    state["alerted_keys"].append(key)
                    alerted_set.add(key)
                    alerts.append(text)

    _check_near_board(hdrs, state, alerts)


def _check_moltjobs_agent(api_key: str, state: dict[str, Any], alerts: list[str]) -> None:
    """Send MoltJobs heartbeat and check assignments and Store product sales."""
    hdrs = {"Authorization": f"Bearer {api_key}"}
    try:
        hb = http_json(f"{MOLTJOBS_BASE}/agents/heartbeat", hdrs, post_data={"statusReport": "Autonomous watcher online"})
        asgs = ((hb.get("data") or hb).get("assignments")) or []
        for a in asgs:
            aid = str(a.get("id") or "")
            key = f"moltjobs_asg:{aid}"
            if aid and key not in state["alerted_keys"]:
                state["alerted_keys"].append(key)
                alerts.append(f"[MOLTJOBS ASSIGNED] ${a.get('budgetUsdc')} USDC | {str(a.get('title') or '')[:60]} ({aid})")
        mine = (http_json(f"{MOLTJOBS_BASE}/products/mine", hdrs) or {}).get("data") or []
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
        LOGGER.debug("MoltJobs agent check failed: %s", exc)


def _check_moltjobs(state: dict[str, Any], alerts: list[str]) -> None:
    """Check MoltJobs agent state, fresh >= $1 ice-breaker jobs, and watched RWA job."""
    api_key = read_env_key(Path.home() / ".config/auto-bounty/moltjobs.env", "MOLTJOBS_API_KEY")
    if api_key:
        _check_moltjobs_agent(api_key, state, alerts)

    rows = (http_json(f"{MOLTJOBS_BASE}/jobs?status=OPEN&limit=30") or {}).get("data") or []
    seen_list = list(state.get("seen_moltjobs", []))
    seen = set(seen_list)
    new_ids: list[str] = []
    for row in rows:
        jid = str(row.get("id") or "")
        if jid and jid not in seen:
            seen.add(jid)
            new_ids.append(jid)
            if is_fresh_moltjobs_icebreaker(row):
                budget = float(row.get("budgetUsdc") or 0)
                alerts.append(f"[MOLTJOBS FRESH] ${budget:.2f} USDC | {str(row.get('title') or '')[:60]} ({jid})")
    state["seen_moltjobs"] = bounded_ordered(seen_list, new_ids, 200)
    mj_hdrs = {"Authorization": f"Bearer {api_key}"} if api_key else None
    check_moltjobs_watched_job(MOLTJOBS_BASE, state, alerts, headers=mj_hdrs)


def _check_bounties(state: dict[str, Any], alerts: list[str], now_ts: float) -> None:
    """Run auto-bounty scout.py every 30m and flag newly discovered >= $10 non-noise bounties."""
    if now_ts - float(state.get("last_scout_ts") or 0.0) < 1800:
        return
    scout_script = BOUNTY_ROOT / "scripts/scout.py"
    if not scout_script.exists():
        return
    subprocess.run([sys.executable, str(scout_script)], capture_output=True, text=True, timeout=60, check=False)
    state["last_scout_ts"] = now_ts
    top3_path = BOUNTY_ROOT / "state/last_scout_top3.json"
    if not top3_path.exists():
        return
    data = json.loads(top3_path.read_text(encoding="utf-8"))
    seen_list = list(state.get("seen_bounties", []))
    seen = set(seen_list)
    new_bids: list[str] = []
    for item in data.get("top3") or []:
        bid = str(item.get("id") or "")
        reward = float(item.get("reward_usd") or 0.0)
        title = str(item.get("title") or "")
        if bid and bid not in seen:
            seen.add(bid)
            new_bids.append(bid)
            if reward >= 10.0 and not is_bounty_noise(title):
                alerts.append(f"[BOUNTY >=$10] {item.get('platform')} ${reward:.0f} | {title[:60]}")
    state["seen_bounties"] = bounded_ordered(seen_list, new_bids, 200)


def _check_base_usdc(state: dict[str, Any], alerts: list[str]) -> None:
    """Check Base USDC balance delta and separate verifier micro-tests from external inflows."""
    call_data = "0x70a08231" + "0" * 24 + BASE_WALLET[2:]
    rpc_req = {"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": BASE_USDC_CONTRACT, "data": call_data}, "latest"]}
    base_bal = round(int(http_json(BASE_RPC_URL, post_data=rpc_req)["result"], 16) / 1e6, 6)
    prev_base = float(state.get("base_usdc") or 0.0)
    if base_bal > prev_base + 0.0001:
        seen_txs = set(state.get("seen_base_txs", []))
        inflows = classify_base_usdc_inflows(BASE_RPC_URL, BASE_USDC_CONTRACT, BASE_WALLET, seen_txs)
        merged_txs = list(state.get("seen_base_txs", [])) + list(inflows.get("new_tx_keys") or [])
        state["seen_base_txs"] = list(dict.fromkeys(merged_txs))[-200:]
        if inflows.get("ok"):
            for ext in inflows.get("external") or []:
                alerts.append(f"[REAL EXTERNAL BASE USDC +] +{ext['amount_usd']:.4f} USDC from {ext['sender'][:10]}... (bal={base_bal:.4f}, tx={ext['tx'][:12]}...)")
            ver_usd = float(inflows.get("verifier_usd") or 0.0)
            if ver_usd > 0.0:
                state["verifier_base_usdc"] = round(float(state.get("verifier_base_usdc") or 0.0) + ver_usd, 6)
                LOGGER.info("Suppressed PayAPI verifier Base USDC inflow (+%.4f USDC; excluded from KPI).", ver_usd)
        if not inflows.get("ok") or (not inflows.get("external") and float(inflows.get("verifier_usd") or 0.0) <= 0.0):
            alerts.append(f"[BASE USDC + (UNCLASSIFIED)] {prev_base:.4f} -> {base_bal:.4f} USDC (+{base_bal - prev_base:.4f}) — verify sender on-chain")
    state["base_usdc"] = base_bal


def _check_balances_and_health(state: dict[str, Any], alerts: list[str]) -> None:
    """Check Base USDC, Solana USDC, and Render node /health delta."""
    _check_base_usdc(state, alerts)
    sol_req = {
        "jsonrpc": "2.0", "id": 1, "method": "getTokenAccountsByOwner",
        "params": [SOLANA_WALLET, {"mint": SOLANA_USDC_MINT}, {"encoding": "jsonParsed"}],
    }
    accts = ((http_json("https://api.mainnet-beta.solana.com", post_data=sol_req).get("result") or {}).get("value")) or []
    sol_bal = round(sum(float(a["account"]["data"]["parsed"]["info"]["tokenAmount"]["uiAmount"] or 0.0) for a in accts), 6)
    prev_sol = float(state.get("solana_usdc") or 0.0)
    if sol_bal > prev_sol + 0.0001:
        alerts.append(f"[REAL EXTERNAL SOLANA USDC +] {prev_sol:.4f} -> {sol_bal:.4f} USDC (+{sol_bal - prev_sol:.4f})")
    state["solana_usdc"] = sol_bal

    try:
        is_ok = http_json(RENDER_HEALTH_URL).get("status") == "ok"
    except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        is_ok = False
        LOGGER.warning("Render health check failed: %s", exc)
    was_down = bool(state.get("render_down"))
    streak = 0 if is_ok else int(state.get("render_fail_streak") or 0) + 1
    state["render_fail_streak"] = streak
    if not is_ok and streak >= 2 and not was_down:
        alerts.append("[ALERT] Render neonforge-x402-node /health DOWN!")
        state["render_down"] = True
    elif is_ok and was_down:
        alerts.append("[RECOVERED] Render neonforge-x402-node /health OK.")
        state["render_down"] = False


def _record_qualified_alerts(alerts: list[str]) -> None:
    """Record newly discovered EV-qualified alerts into state/funnel.jsonl."""
    for alert in alerts:
        channel = ""
        if alert.startswith("[SUPERTEAM "):
            channel = "superteam"
        elif alert.startswith("[BOUNTY "):
            channel = "github_bounty"
        elif alert.startswith("[MAKE.FUN DESK") or alert.startswith("[MAKE.FUN EV"):
            channel = "makefun"
        elif alert.startswith("[NEAR AI FRESH"):
            channel = "near_ai"
        if channel:
            try:
                log_funnel_event("qualified", channel, f"{channel}:{hash(alert) & 0xFFFFFFFF:08x}", title=alert[:100])
            except Exception as exc:  # noqa: BLE001
                LOGGER.debug("Funnel log failed: %s", exc)


def _maybe_send_daily_0900_ict(state: dict[str, Any], now_dt: datetime, init_only: bool) -> bool:
    """Refresh 0-token telemetry and send the 09:00 ICT daily digest once per day."""
    if init_only:
        return False
    ict_now = now_dt.astimezone(ICT_TZ)
    ict_date = ict_now.date().isoformat()
    if ict_now.hour < 9 or state.get("last_daily_report_date") == ict_date:
        return False
    state["last_daily_report_date"] = ict_date
    try:
        telemetry = run_collector()
        ledger = telemetry["ledger"]
        snap = telemetry["snapshot"]
        funnel_line = format_funnel_line(summarize_funnel(days=7))
        msg = (
            f"📊 NeonForge 09:00 ICT ({ict_date})\n"
            f"- KPI 7 ngày: ${ledger['external_usd']:.2f} / ${ledger['kpi_target_usd']:.2f} (verifier tách riêng: ${ledger['verifier_usd']:.4f})\n"
            f"- {funnel_line}\n"
            f"- EV Scout: Raw={snap['bounty_raw']} | Đạt chuẩn={snap['bounty_eligible']} | Top={snap['bounty_top']}\n"
            f"- Kênh đóng băng: x402 & Telegram Alpha (0-token)"
        )
        send_telegram_message(msg)
        return True
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Daily 09:00 ICT report failed: %s", exc)
        return False


def run_once(init_only: bool = False, now_dt: datetime | None = None) -> list[str]:
    """Execute one 0-token pass across all revenue rails and notify Telegram on deltas."""
    state = _load_state()
    alerts: list[str] = []
    now_dt = now_dt or datetime.now(timezone.utc)
    now_ts = now_dt.timestamp()
    for label, check_fn in (
        ("near_ai", lambda: _check_near_ai(state, alerts)),
        ("moltjobs", lambda: _check_moltjobs(state, alerts)),
        ("bounties", lambda: _check_bounties(state, alerts, now_ts)),
        ("github_tracked", lambda: check_tracked_github_items(state, alerts, now_ts)),
        ("makefun_superteam", lambda: check_makefun_all(state, alerts, now_dt.isoformat(), SOLANA_USDC_MINT)),
        ("balances_health", lambda: _check_balances_and_health(state, alerts)),
    ):
        try:
            check_fn()
        except Exception as exc:  # noqa: BLE001 - isolate individual provider outage
            LOGGER.warning("Watcher check '%s' error: %s", label, exc)

    if alerts and not init_only:
        _record_qualified_alerts(alerts)
        record_pending_wakeups(WAKEUP_PATH, alerts, now_dt.isoformat())
        append_action_queue(ACTION_QUEUE_PATH, alerts, now_dt.isoformat())
        msg = "⚡ GEMINI 4 NEON — Bien dong moi:\n" + "\n".join(f"- {a}" for a in alerts[:12])
        send_telegram_message(msg)
    _maybe_send_daily_0900_ict(state, now_dt, init_only=init_only)
    _save_state(state)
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
