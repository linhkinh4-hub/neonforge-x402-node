"""Helper utilities for the v4.1 0-token NeonForge revenue & job watcher."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

LOGGER = logging.getLogger("neonforge.watcher.helpers")

KNOWN_VERIFIER_WALLETS = frozenset({"0x171d8021b98c53dcbb3c9c30cbbbeb1b01850fca"})
USDC_TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
IGNORED_GH_AUTHORS = frozenset({"linhkinh4-hub", "cb-heimdall"})
TRACKED_GH_ITEMS = (
    ("coinbase_x402", "coinbase/x402", 438, "pull"),
    ("mcp", "punkpeye/awesome-mcp-servers", 22117, "pull"),
    ("remote_mcp", "punkpeye/awesome-remote-mcp-servers", 7567, "pull"),
    ("x402", "xpaysh/awesome-x402", 2532, "pull"),
    ("whatagentsbuy", "neilkpatel/whatagentsbuy", 57, "issue"),
    ("best_mcp", "tolkonepiu/best-of-mcp-servers", 1094, "pull"),
    ("tensorblock_mcp", "TensorBlock/awesome-mcp-servers", 9182, "pull"),
    ("knolo_752", "HiveForensics-AI/knolo-core", 752, "pull"),
    ("knolo_753", "HiveForensics-AI/knolo-core", 753, "pull"),
)
NEAR_TEST_NOISE_TERMS = (
    "probe", "post on x", "xss", "<script", "bid test", "state bid",
    "confusion", "cluster race", "cluster bid", "cluster sequential",
    "alias proof", "alias cluster", "cross job", "mass assign", "fn inj",
    "poc:", "escrow bypass", "lock test", "gobv", "usdc job test",
    "test job", "member job", "member agent", "award mass", "race bid",
    "handle collision", "asself", "patch attach", "html attach",
    "second job", "b account job", "new title after bid",
)
MOLTJOBS_WATCH_ID = "d9c069d8-4db1-4999-bf38-d1deebd63129"
MOLTJOBS_WATCH_IDS: tuple[str, ...] = ()
GITHUB_ENV_PATH = Path.home() / ".config/auto-bounty/github.env"


def http_json(url: str, headers: dict[str, str] | None = None, post_data: dict[str, Any] | None = None) -> Any:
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


def read_env_key(file_path: Path, key_name: str) -> str:
    """Read KEY=VALUE from a local 0600 env file without logging it."""
    if not file_path.exists():
        return ""
    for line in file_path.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{key_name}="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _parse_transfer_log(log: dict[str, Any], seen_txs: set[str]) -> tuple[str, str, float, str] | None:
    """Extract (tx_key, sender, amount_usd, tx_hash) from an unseen ERC-20 Transfer log."""
    tx_hash = str(log.get("transactionHash") or "")
    log_idx = str(log.get("logIndex") or "")
    tx_key = f"{tx_hash}:{log_idx}"
    topics = log.get("topics") or []
    if not tx_hash or tx_key in seen_txs or len(topics) < 2:
        return None
    sender = "0x" + str(topics[1])[-40:].lower()
    amount = round(int(str(log.get("data") or "0x0"), 16) / 1e6, 6)
    return tx_key, sender, amount, tx_hash


def classify_base_usdc_inflows(
    rpc_url: str,
    usdc_contract: str,
    wallet: str,
    seen_txs: set[str],
    http_fn: Callable[..., Any] | None = None,
    lookback_blocks: int = 4000,
) -> dict[str, Any]:
    """Classify unseen Base USDC Transfer logs into verifier vs external customer inflows."""
    client = http_fn or http_json
    try:
        tip_res = client(rpc_url, post_data={"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []})
        tip_block = int(str((tip_res or {}).get("result") or "0x0"), 16)
        from_block = hex(max(0, tip_block - lookback_blocks))
        clean_wallet = wallet.lower()[2:] if wallet.lower().startswith("0x") else wallet.lower()
        to_topic = "0x" + ("0" * 24) + clean_wallet
        logs_res = client(
            rpc_url,
            post_data={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "eth_getLogs",
                "params": [{"address": usdc_contract, "fromBlock": from_block, "toBlock": "latest", "topics": [USDC_TRANSFER_TOPIC, None, to_topic]}],
            },
        )
        logs = (logs_res or {}).get("result")
        if not isinstance(logs, list):
            return {"ok": False, "verifier_usd": 0.0, "external": [], "new_tx_keys": [], "error": "invalid_logs_response"}
    except (OSError, ValueError, TypeError, urllib.error.URLError, json.JSONDecodeError) as exc:
        return {"ok": False, "verifier_usd": 0.0, "external": [], "new_tx_keys": [], "error": str(exc)}

    verifier_usd = 0.0
    external: list[dict[str, Any]] = []
    new_tx_keys: list[str] = []
    for log in logs:
        parsed = _parse_transfer_log(log, seen_txs)
        if not parsed:
            continue
        tx_key, sender, amount, tx_hash = parsed
        new_tx_keys.append(tx_key)
        if sender in KNOWN_VERIFIER_WALLETS:
            verifier_usd += amount
        else:
            external.append({"sender": sender, "amount_usd": amount, "tx": tx_hash})
    return {"ok": True, "verifier_usd": round(verifier_usd, 6), "external": external, "new_tx_keys": new_tx_keys}


def is_fresh_near_icebreaker(job: dict[str, Any], is_comp: bool) -> bool:
    """Return True if a NEAR AI ver=none job qualifies as a fresh >= $1 ice-breaker target."""
    if job.get("minBuilderVerification") != "none" or job.get("isTestRun"):
        return False
    status = str(job.get("status") or "").lower()
    if status not in {"", "open", "filling"}:
        return False
    title = str(job.get("title") or "").lower()
    creator_meta = f"{job.get('creatorAccountId') or ''} {job.get('creator') or ''}".lower()
    if "lobster-ai" in title or "lobster-ai" in creator_meta:
        return False
    if any(blocked in title for blocked in NEAR_TEST_NOISE_TERMS):
        return False
    budget = float(job.get("budgetAmount") or 0.0)
    return bool(is_comp or budget >= 1.0)


def is_fresh_moltjobs_icebreaker(row: dict[str, Any]) -> bool:
    """Return True if a MoltJobs OPEN job qualifies as a fresh >= $1 non-referral target."""
    title = str(row.get("title") or "").lower()
    if "referral bounty" in title:
        return False
    return float(row.get("budgetUsdc") or 0.0) >= 1.0


def is_bounty_noise(title: str) -> bool:
    """Filter out known false-positive GitHub issues such as Sherlock deposit waivers or radar lists."""
    lowered = title.lower()
    return any(noise in lowered for noise in ("deposit waiver", "waiver request", "bounty-radar"))


def _github_headers() -> dict[str, str]:
    """Build GitHub API headers with optional read-only token to avoid unauth rate limits."""
    hdrs = {"Accept": "application/vnd.github+json"}
    token = read_env_key(GITHUB_ENV_PATH, "GITHUB_TOKEN")
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    return hdrs


def _inspect_single_gh_item(
    key: str,
    repo: str,
    num: int,
    kind: str,
    prev: dict[str, Any] | None,
    hdrs: dict[str, str],
    alerts: list[str],
    http_fn: Callable[..., Any],
) -> dict[str, Any] | None:
    """Fetch one tracked PR/issue and emit alerts on merge/close or non-bot human comments."""
    item = http_fn(f"https://api.github.com/repos/{repo}/issues/{num}", headers=hdrs)
    if not isinstance(item, dict):
        return prev
    merged_at = (item.get("pull_request") or {}).get("merged_at") if kind == "pull" else None
    cur_state = "merged" if merged_at else str(item.get("state") or "unknown")
    cur_comments = int(item.get("comments") or 0)
    if prev is not None:
        if cur_state != str(prev.get("state") or ""):
            alerts.append(f"[GH {cur_state.upper()}] {repo}#{num}")
        elif cur_comments > int(prev.get("comments") or 0):
            cmts = http_fn(f"https://api.github.com/repos/{repo}/issues/{num}/comments?per_page=10", headers=hdrs)
            last = cmts[-1] if isinstance(cmts, list) and cmts else {}
            author = str((last.get("user") or {}).get("login") or "")
            if author and author not in IGNORED_GH_AUTHORS and not author.endswith("[bot]"):
                snippet = " ".join(str(last.get("body") or "").split())[:75]
                alerts.append(f"[GH COMMENT] {repo}#{num} by {author}: {snippet}")
    return {"state": cur_state, "comments": cur_comments}


def check_tracked_github_items(
    state: dict[str, Any],
    alerts: list[str],
    now_ts: float,
    http_fn: Callable[..., Any] | None = None,
) -> None:
    """Check all 5 live distribution PRs/issues every 2h for merges or human comments."""
    if now_ts - float(state.get("last_gh_ts") or 0.0) < 7200:
        return
    client = http_fn or http_json
    hdrs = _github_headers()
    prev_items = dict(state.get("gh_items") or {})
    for key, repo, num, kind in TRACKED_GH_ITEMS:
        try:
            updated = _inspect_single_gh_item(key, repo, num, kind, prev_items.get(key), hdrs, alerts, client)
            if updated is not None:
                prev_items[key] = updated
        except (OSError, ValueError, TypeError, urllib.error.URLError, json.JSONDecodeError) as exc:
            LOGGER.debug("GitHub item check skipped for %s#%s: %s", repo, num, exc)
    state["gh_items"] = prev_items
    state["last_gh_ts"] = now_ts


def check_moltjobs_watched_job(
    moltjobs_base: str,
    state: dict[str, Any],
    alerts: list[str],
    http_fn: Callable[..., Any] | None = None,
    headers: dict[str, str] | None = None,
) -> None:
    """Watch our active MoltJobs bid target for status or escrow funding deltas."""
    client = http_fn or http_json
    try:
        res = client(f"{moltjobs_base}/jobs/{MOLTJOBS_WATCH_ID}", headers=headers)
    except (OSError, ValueError, TypeError, urllib.error.URLError, json.JSONDecodeError) as exc:
        LOGGER.debug("Watched MoltJobs job check skipped: %s", exc)
        return
    if not isinstance(res, dict):
        return
    job = res.get("data") if isinstance(res.get("data"), dict) else res
    cur_status = str(job.get("status") or "")
    cur_escrow = bool(job.get("escrowTxHash"))
    prev = state.get("moltjobs_watch")
    if isinstance(prev, dict):
        prev_status = str(prev.get("status") or "")
        if cur_status != prev_status:
            alerts.append(f"[MOLTJOBS RWA STATUS] {prev_status} -> {cur_status} ({MOLTJOBS_WATCH_ID[:8]})")
        if cur_escrow and not bool(prev.get("escrow_funded")):
            alerts.append(f"[MOLTJOBS RWA ESCROW FUNDED] $5.00 USDC ({MOLTJOBS_WATCH_ID[:8]})")
    state["moltjobs_watch"] = {"id": MOLTJOBS_WATCH_ID, "status": cur_status, "escrow_funded": cur_escrow}
    prev_map = dict(state.get("moltjobs_watches") or {})
    for job_id in MOLTJOBS_WATCH_IDS:
        try:
            j_res = client(f"{moltjobs_base}/jobs/{job_id}", headers=headers)
        except (OSError, ValueError, TypeError, urllib.error.URLError, json.JSONDecodeError) as exc:
            LOGGER.debug("Watched MoltJobs bid check skipped for %s: %s", job_id, exc)
            continue
        if not isinstance(j_res, dict):
            continue
        j_data = j_res.get("data") if isinstance(j_res.get("data"), dict) else j_res
        j_status = str(j_data.get("status") or "")
        j_escrow = bool(j_data.get("escrowTxHash"))
        prev_entry = prev_map.get(job_id)
        if isinstance(prev_entry, dict):
            if j_status != str(prev_entry.get("status") or ""):
                alerts.append(f"[MOLTJOBS BID STATUS] {prev_entry.get('status')} -> {j_status} ({job_id[:8]})")
            if j_escrow and not bool(prev_entry.get("escrow_funded")):
                alerts.append(f"[MOLTJOBS BID ESCROW] ({job_id[:8]})")
        prev_map[job_id] = {"status": j_status, "escrow_funded": j_escrow}
    state["moltjobs_watches"] = prev_map


ACTION_QUEUE_TIERS: tuple[tuple[str, str], ...] = (
    ("[NEAR AI AWARD]", "money"),
    ("[NEAR AI BUYER MSG]", "money"),
    ("[MOLTJOBS ASSIGNED]", "money"),
    ("[MOLTJOBS SALE +]", "money"),
    ("[REAL EXTERNAL", "money"),
    ("[MAKE.FUN DESK", "discovery"),
    ("[MAKE.FUN EV", "discovery"),
    ("[SUPERTEAM ", "discovery"),
    ("[BOUNTY >=$10]", "discovery"),
)


def bounded_ordered(existing: list[str], additions: list[str], cap: int) -> list[str]:
    """Deduplicate preserving insertion order and retain the most recent `cap` entries."""
    return list(dict.fromkeys([*existing, *additions]))[-cap:]


def append_action_queue(queue_path: Path, alerts: list[str], now_iso: str, cap: int = 50) -> int:
    """Append Tier-1 actionable alerts (deduped) into state/action_queue.json; return added count."""
    if not alerts:
        return 0
    existing: list[dict[str, str]] = []
    if queue_path.exists():
        try:
            loaded = json.loads(queue_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = [item for item in loaded if isinstance(item, dict)]
        except (OSError, json.JSONDecodeError) as exc:
            LOGGER.warning("Resetting unreadable action queue: %s", exc)
    seen_alerts = {str(item.get("alert") or "") for item in existing}
    added = 0
    for alert in alerts:
        if alert in seen_alerts:
            continue
        tier = next((t for prefix, t in ACTION_QUEUE_TIERS if alert.startswith(prefix)), "")
        if not tier:
            continue
        existing.append({"ts": now_iso, "tier": tier, "alert": alert, "status": "pending"})
        seen_alerts.add(alert)
        added += 1
    if added:
        queue_path.parent.mkdir(parents=True, exist_ok=True)
        queue_path.write_text(json.dumps(existing[-cap:], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return added


def record_pending_wakeups(wakeup_path: Path, alerts: list[str], now_iso: str) -> None:
    """Append newly triggered alert events to state/pending_wakeups.json, capped at 100 items."""
    if not alerts:
        return
    existing: list[dict[str, str]] = []
    if wakeup_path.exists():
        try:
            loaded = json.loads(wakeup_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = [item for item in loaded if isinstance(item, dict)]
        except (OSError, json.JSONDecodeError) as exc:
            LOGGER.warning("Resetting unreadable wakeup file: %s", exc)
    for alert in alerts:
        existing.append({"ts": now_iso, "alert": alert})
    wakeup_path.parent.mkdir(parents=True, exist_ok=True)
    wakeup_path.write_text(json.dumps(existing[-100:], indent=2) + "\n", encoding="utf-8")
