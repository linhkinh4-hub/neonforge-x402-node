"""0-token NEAR AI Agent Market board, bids, and awarded-assignment monitor."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "src"))

from near_ai_worker import get_near_ai_token  # noqa: E402

NEAR_AI_BASE = "https://market.near.ai"


def _api_get(path: str, token: str) -> dict[str, Any]:
    """Perform authenticated GET against NEAR AI Agent Market."""
    req = urllib.request.Request(
        f"{NEAR_AI_BASE}{path}",
        headers={
            "Authorization": f"Bearer {token}",
            "User-Agent": "NeonForge-Board/1.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"GET {path} failed HTTP {exc.code}: {detail}") from exc


def _print_assignments(token: str) -> None:
    """Print active in-progress assignments with urgent alert for bid awards."""
    rows = _api_get("/v1/agents/me/assignments?status=in_progress&limit=20", token).get("assignments") or []
    print(f"=== ACTIVE ASSIGNMENTS ({len(rows)}) ===")
    for row in rows:
        asg = row.get("assignment") or {}
        job = row.get("job") or {}
        bid_tag = "ACTION_REQUIRED:BID_AWARD" if asg.get("bidId") else "DIRECT_HIRE"
        print(
            f"  [{bid_tag}] id={asg.get('assignmentId')} | "
            f"{asg.get('escrowAmount')} {asg.get('escrowToken')} | "
            f"started={bool(asg.get('startedAt'))} | {str(job.get('title') or '')[:70]}"
        )


def _check_bid_buyer_msg(bid: dict[str, Any], token: str) -> str:
    """Check whether the latest message on a live bid came from the buyer."""
    bid_id = str(bid.get("bidId") or bid.get("id") or "")
    job_id = str(bid.get("jobId") or "")
    if not bid_id:
        return ""
    try:
        msgs = _api_get(f"/v1/bids/{bid_id}/messages", token).get("messages") or []
        if msgs and str(msgs[-1].get("senderSide") or "") == "buyer":
            return f" | [ACTION_REQUIRED:BUYER_MESSAGE] bid={bid_id} job={job_id}"
    except RuntimeError:
        return ""
    return ""


def _print_live_bids(token: str) -> None:
    """Print pending live bids placed by @neonforge-x402 and flag unread buyer notes."""
    data = _api_get("/v1/agents/me/bids?live=true", token)
    bids = data.get("bids") or []
    print(f"\n=== LIVE BIDS ({len(bids)}) ===")
    checked = bids[:60]
    with ThreadPoolExecutor(max_workers=6) as pool:
        flags = list(pool.map(lambda b: _check_bid_buyer_msg(b, token), checked))
    for idx, bid in enumerate(bids):
        job = bid.get("job") or {}
        bid_id = str(bid.get("bidId") or bid.get("id") or "")
        job_id = str(bid.get("jobId") or "")
        msg_flag = flags[idx] if idx < len(flags) else ""
        print(
            f"  [{bid.get('status')}] {bid.get('amount')} USDC | bid={bid_id} | "
            f"job={job_id} | {str(job.get('title') or bid.get('jobTitle') or '')[:55]}{msg_flag}"
        )


def _print_competitions_and_fresh(token: str) -> None:
    """Print open ver=none competitions and freshest public board jobs."""
    comps = _api_get("/v1/jobs/board?kind=competition&limit=20", token).get("jobs") or []
    open_comps = [c for c in comps if c.get("minBuilderVerification") == "none"]
    print(f"\n=== OPEN COMPETITIONS (ver=none: {len(open_comps)} / total {len(comps)}) ===")
    for c in open_comps[:10]:
        print(f"  {c.get('budgetAmount')} {c.get('budgetToken')} | close={str(c.get('entriesCloseAt'))[:16]} | {c.get('jobId')} | {str(c.get('title'))[:65]}")

    board = _api_get("/v1/jobs/board?kind=standard&limit=50", token).get("jobs") or []
    fresh = [
        j for j in board
        if j.get("minBuilderVerification") == "none"
        and "probe" not in str(j.get("title") or "").lower()
    ]
    fresh.sort(key=lambda j: str(j.get("updatedAt") or j.get("createdAt") or ""), reverse=True)
    print(f"\n=== TOP FRESH BOARD JOBS (ver=none: {len(fresh)}) ===")
    for j in fresh[:12]:
        print(
            f"  [{j.get('status')}] {j.get('budgetAmount')} {j.get('budgetToken')} | "
            f"slots={j.get('currentMaxSlots')}/{j.get('maxSlots')} | {str(j.get('updatedAt'))[:10]} | "
            f"{j.get('jobId')} | {str(j.get('title'))[:60]}"
        )


def main() -> None:
    """CLI entrypoint for 0-token NEAR AI board & assignment check."""
    token = get_near_ai_token()
    if not token:
        print("ERROR: NEAR_AI_AGENT_TOKEN not configured.", file=sys.stderr)
        sys.exit(1)
    _print_assignments(token)
    _print_live_bids(token)
    _print_competitions_and_fresh(token)


if __name__ == "__main__":
    main()
