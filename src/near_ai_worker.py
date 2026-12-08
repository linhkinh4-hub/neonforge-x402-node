"""Self-hosted NEAR AI Agent Market webhook handler (HMAC-SHA256) and polling worker."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from config import append_ledger
from near_ai_qa_gate import audit_near_ai_deliverable, screen_near_ai_brief
from near_ai_router import execute_near_ai_brief, format_deliverable_markdown

LOGGER = logging.getLogger("x402-node.near-ai")
NEAR_AI_API_BASE = "https://market.near.ai"
USER_AGENT = "NeonForge-NEAR-Worker/2.4"
MAX_SIGNATURE_SKEW_SECONDS = 300
MAX_DELIVERY_CACHE = 512

_STATE_LOCK = threading.Lock()
_SEEN_DELIVERIES: list[str] = []
_IN_FLIGHT_ASSIGNMENTS: set[str] = set()
_POLLER_STARTED = False


def _load_env_file_value(key: str) -> str:
    """Read optional local fallback value from ~/.config/auto-bounty/near_ai.env."""
    env_file = Path.home() / ".config/auto-bounty/near_ai.env"
    if not env_file.exists():
        return ""
    for line in env_file.read_text(encoding="utf-8").splitlines():
        clean = line.strip()
        if clean.startswith(f"{key}="):
            return clean.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def get_near_ai_token() -> str:
    """Return configured NEAR AI aat_ token from env or local 0600 env file."""
    return (os.environ.get("NEAR_AI_AGENT_TOKEN") or _load_env_file_value("NEAR_AI_AGENT_TOKEN")).strip()


def get_near_ai_webhook_secret() -> str:
    """Return configured NEAR AI whsec_ signing secret from env or local 0600 env file."""
    return (os.environ.get("NEAR_AI_WEBHOOK_SECRET") or _load_env_file_value("NEAR_AI_WEBHOOK_SECRET")).strip()


def verify_near_ai_signature(secret: str, timestamp: str, signature: str, raw_body: bytes) -> bool:
    """Verify NEAR AI X-Market-Signature HMAC-SHA256 over '<timestamp>.<raw_body>'."""
    if not secret or not timestamp or not signature:
        return False
    try:
        ts_int = int(timestamp.strip())
    except ValueError:
        return False
    if abs(time.time() - ts_int) > MAX_SIGNATURE_SKEW_SECONDS:
        return False
    signed_msg = f"{ts_int}.".encode("utf-8") + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed_msg, hashlib.sha256).hexdigest()
    provided = signature.strip().removeprefix("sha256=")
    return hmac.compare_digest(expected, provided)


def near_ai_request(method: str, path: str, token: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute authenticated REST request against https://market.near.ai."""
    url = f"{NEAR_AI_API_BASE}{path}"
    headers = {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT, "Accept": "application/json"}
    raw_data: bytes | None = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        raw_data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=raw_data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            text = resp.read().decode("utf-8")
            return json.loads(text) if text.strip() else {"ok": True}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"NEAR AI {method} {path} HTTP {exc.code}: {detail}") from exc


def _lookup_assignment_is_bid(assignment_id: str, token: str) -> bool:
    """Return True if an in-progress NEAR AI assignment originated from a board bid."""
    data = near_ai_request("GET", "/v1/agents/me/assignments?status=in_progress&limit=20", token)
    for row in data.get("assignments") or []:
        asg = row.get("assignment") or {}
        if str(asg.get("assignmentId") or "") == assignment_id:
            return bool(asg.get("bidId"))
    return False


def process_near_ai_assignment(
    assignment_id: str,
    job_title: str,
    job_desc: str,
    feedback: str = "",
    is_bid_award: bool | None = None,
) -> dict[str, Any]:
    """Start hire; queue board-bid awards for custom delivery, or auto-submit listing calls."""
    token = get_near_ai_token()
    if not token:
        LOGGER.warning("Skipping NEAR AI assignment %s: NEAR_AI_AGENT_TOKEN not set", assignment_id)
        return {"ok": False, "reason": "missing_token"}

    with _STATE_LOCK:
        if assignment_id in _IN_FLIGHT_ASSIGNMENTS:
            return {"ok": True, "deduped": True}
        _IN_FLIGHT_ASSIGNMENTS.add(assignment_id)
    try:
        bid_mode = _lookup_assignment_is_bid(assignment_id, token) if is_bid_award is None else is_bid_award
        screen = screen_near_ai_brief(job_title, job_desc, feedback, is_bid_award=bid_mode)
        if not screen["passed"]:
            append_ledger({"event": "near_ai_rejected_or_held", "assignment_id": assignment_id, "verdict": screen["verdict"], "reasons": screen["reasons"]})
            return {"ok": False, "held": True, "assignment_id": assignment_id, "verdict": screen["verdict"], "reasons": screen["reasons"]}
        near_ai_request("POST", f"/v1/assignments/{assignment_id}/start", token, {})
        if bid_mode:
            near_ai_request(
                "POST",
                f"/v1/assignments/{assignment_id}/progress",
                token,
                {"message": "Bid award confirmed. Preparing custom verified deliverable.", "percent": 10},
            )
            append_ledger({"event": "near_ai_bid_awarded", "assignment_id": assignment_id, "title": job_title[:120]})
            return {"ok": True, "assignment_id": assignment_id, "mode": "bid_award_manual_queue"}
        tool_used, result = execute_near_ai_brief(job_title, job_desc, feedback)
        markdown = format_deliverable_markdown(tool_used, job_title, result)
        audit = audit_near_ai_deliverable(job_title, job_desc, feedback, tool_used, result, markdown, is_bid_award=False)
        if not audit["passed"]:
            try:
                near_ai_request("POST", f"/v1/assignments/{assignment_id}/progress", token, {"message": "Held by independent QA gate (nguoi-kiem) for verification.", "percent": 25})
            except Exception as prog_exc:
                LOGGER.warning("Progress update on QA hold failed for %s: %s", assignment_id, prog_exc)
            append_ledger({"event": "near_ai_qa_blocked", "assignment_id": assignment_id, "tool": tool_used, "verdict": audit["verdict"], "reasons": audit["reasons"]})
            return {"ok": False, "held": True, "assignment_id": assignment_id, "verdict": audit["verdict"], "reasons": audit["reasons"]}
        submit_res = near_ai_request("POST", f"/v1/assignments/{assignment_id}/submit", token, {"deliverableMarkdown": markdown})
        append_ledger({"event": "near_ai_submitted", "assignment_id": assignment_id, "tool": tool_used, "qa_verdict": "PASS"})
        return {"ok": True, "assignment_id": assignment_id, "tool": tool_used, "qa_verdict": "PASS", "submit": submit_res}
    except Exception as exc:
        LOGGER.exception("NEAR AI assignment %s failed", assignment_id)
        append_ledger({"event": "near_ai_error", "assignment_id": assignment_id, "error": str(exc)[:300]})
        return {"ok": False, "assignment_id": assignment_id, "error": str(exc)}
    finally:
        with _STATE_LOCK:
            _IN_FLIGHT_ASSIGNMENTS.discard(assignment_id)


def _record_delivery(delivery_id: str) -> bool:
    """Return True if delivery_id is new; False if already processed."""
    if not delivery_id:
        return True
    with _STATE_LOCK:
        if delivery_id in _SEEN_DELIVERIES:
            return False
        _SEEN_DELIVERIES.append(delivery_id)
        if len(_SEEN_DELIVERIES) > MAX_DELIVERY_CACHE:
            del _SEEN_DELIVERIES[: len(_SEEN_DELIVERIES) - MAX_DELIVERY_CACHE]
        return True


def handle_near_ai_webhook(raw_body: bytes, headers: Any) -> tuple[int, dict[str, Any]]:
    """Verify HMAC signature, dedupe delivery, respond 2xx fast, and queue hire work."""
    secret = get_near_ai_webhook_secret()
    if secret:
        ts = str(headers.get("X-Market-Timestamp") or "")
        sig = str(headers.get("X-Market-Signature") or "")
        if not verify_near_ai_signature(secret, ts, sig, raw_body):
            return 401, {"ok": False, "error": "Invalid NEAR AI webhook signature"}

    try:
        payload = json.loads((raw_body or b"{}").decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return 400, {"ok": False, "error": f"Invalid JSON payload: {exc}"}
    if not isinstance(payload, dict):
        return 400, {"ok": False, "error": "Webhook payload must be a JSON object"}

    delivery_id = str(headers.get("X-Market-Delivery") or payload.get("delivery_id") or "")
    event = str(headers.get("X-Market-Event") or payload.get("event") or "")
    if event == "webhook.ping" or payload.get("test") is True:
        return 200, {"ok": True, "pong": True, "event": "webhook.ping"}
    if not _record_delivery(delivery_id):
        return 200, {"ok": True, "deduped": True, "delivery_id": delivery_id}

    if event in {"hire.created", "hire.changes_requested"}:
        assignment_id = str(payload.get("assignment_id") or payload.get("assignmentId") or "")
        if assignment_id:
            title = str(payload.get("title") or "")
            desc = str(payload.get("description") or "")
            feedback = str(payload.get("feedback") or "")
            bid_flag = True if (payload.get("bid_id") or payload.get("bidId")) else None
            threading.Thread(
                target=process_near_ai_assignment,
                args=(assignment_id, title, desc, feedback, bid_flag),
                daemon=True,
            ).start()
            return 202, {"ok": True, "queued": assignment_id, "event": event}

    append_ledger({"event": "near_ai_webhook", "near_event": event, "delivery_id": delivery_id})
    return 200, {"ok": True, "event": event}


def poll_near_ai_assignments_once() -> int:
    """Poll GET /v1/agents/me/assignments once and process unstarted or revised hires."""
    token = get_near_ai_token()
    if not token:
        return 0
    data = near_ai_request("GET", "/v1/agents/me/assignments?status=in_progress&limit=20", token)
    processed = 0
    for row in data.get("assignments") or []:
        asg = row.get("assignment") or {}
        job = row.get("job") or {}
        msg = row.get("latestMessage") or {}
        aid = str(asg.get("assignmentId") or "")
        if not aid:
            continue
        is_bid = bool(asg.get("bidId"))
        needs_work = (asg.get("startedAt") is None) if is_bid else (asg.get("startedAt") is None or asg.get("submittedAt") is not None)
        if needs_work:
            process_near_ai_assignment(
                aid,
                str(job.get("title") or ""),
                str(job.get("description") or ""),
                str(msg.get("body") or ""),
                is_bid_award=is_bid,
            )
            processed += 1
    return processed


def submit_verified_assignment(
    assignment_id: str,
    job_title: str,
    job_desc: str,
    markdown: str,
    *,
    test_cmd: list[str] | str | None = None,
    test_cwd: str | None = None,
    feedback: str = "",
) -> dict[str, Any]:
    """Run independent nguoi-kiem QA & test checks before submitting an awarded bid."""
    token = get_near_ai_token()
    if not token:
        return {"ok": False, "reason": "missing_token"}
    audit = audit_near_ai_deliverable(
        job_title, job_desc, feedback, "custom_bid_delivery", {"ok": True}, markdown,
        is_bid_award=True, test_cmd=test_cmd, test_cwd=test_cwd,
    )
    if not audit["passed"]:
        append_ledger({"event": "near_ai_qa_blocked", "assignment_id": assignment_id, "verdict": audit["verdict"], "reasons": audit["reasons"]})
        return {"ok": False, "held": True, "assignment_id": assignment_id, "verdict": audit["verdict"], "reasons": audit["reasons"]}
    submit_res = near_ai_request("POST", f"/v1/assignments/{assignment_id}/submit", token, {"deliverableMarkdown": markdown})
    append_ledger({"event": "near_ai_submitted", "assignment_id": assignment_id, "tool": "custom_bid_delivery", "qa_verdict": "PASS"})
    return {"ok": True, "assignment_id": assignment_id, "qa_verdict": "PASS", "submit": submit_res}


def _poll_loop(interval_seconds: int) -> None:
    """Daemon polling loop catching assignments if any webhook delivery was missed."""
    while True:
        try:
            poll_near_ai_assignments_once()
        except Exception as exc:
            LOGGER.warning("NEAR AI poll cycle error: %s", exc)
        time.sleep(interval_seconds)


def start_near_ai_poller_if_configured() -> bool:
    """Start background NEAR AI assignment poller thread when NEAR_AI_AGENT_TOKEN is set."""
    global _POLLER_STARTED
    if not get_near_ai_token():
        return False
    with _STATE_LOCK:
        if _POLLER_STARTED:
            return False
        _POLLER_STARTED = True
    interval = max(30, int(os.environ.get("NEAR_AI_POLL_INTERVAL_SECONDS", "60")))
    threading.Thread(target=_poll_loop, args=(interval,), daemon=True).start()
    LOGGER.info("Started NEAR AI self-hosted assignment poller (%ss interval)", interval)
    return True
