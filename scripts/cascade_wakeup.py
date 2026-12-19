"""3-tier Cascade wake-up coordinator: 0-token guard -> Helium triage -> Orchestrator Neon."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parent.parent
COMMAND_CENTER = LAB_ROOT.parent.parent / "00_TRAM_CHI_HUY_MULTI_AGENT"
ACTION_QUEUE_PATH = LAB_ROOT / "state" / "action_queue.json"
if str(COMMAND_CENTER) not in sys.path:
    sys.path.insert(0, str(COMMAND_CENTER))
if str(LAB_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(LAB_ROOT / "scripts"))

from send_telegram_report import send_telegram_message  # noqa: E402

TIER1_MODEL = "gemini-helium-medium"
TIER2_MODEL = "gemini-pro-orchestrator-neon"
MIN_TIER1_5H_PCT = 35
MIN_TIER1_WEEKLY_PCT = 15
MIN_TIER2_5H_PCT = 40
MIN_TIER2_WEEKLY_PCT = 30


def _check_ram_pressure() -> str:
    """Read host RAM pressure via shared resource_solver, defaulting safely to 'low'."""
    try:
        from resource_solver import detect_runtime_pressure  # type: ignore[import-not-found]
        return str(detect_runtime_pressure().get("pressure_level") or "low")
    except Exception:  # noqa: BLE001
        return "low"


def check_gemini_quota(run_fn: Any = subprocess.run) -> dict[str, int]:
    """Query `agy usage` (0-token) and return Gemini 5-hour and weekly remaining percentages."""
    try:
        proc = run_fn(
            ["agy", "--settings", '{"modelProvider":""}', "usage"],
            capture_output=True, text=True, check=False, timeout=30,
        )
        out = f"{proc.stdout or ''}\n{proc.stderr or ''}"
    except (OSError, subprocess.SubprocessError):
        return {"five_hour_pct": -1, "weekly_pct": -1}
    five_h, weekly = -1, -1
    for line in out.splitlines():
        if "Gemini Models" not in line:
            continue
        match = re.search(r"(\d+)%", line)
        if not match:
            continue
        val = int(match.group(1))
        if "Five Hour" in line:
            five_h = val
        elif "Weekly" in line:
            weekly = val
    return {"five_hour_pct": five_h, "weekly_pct": weekly}


def _parse_verdict_json(raw: str) -> dict[str, Any]:
    """Extract verdict JSON object from model stdout cleanly."""
    text = (raw or "").strip()
    match = re.search(r"\{[^{}]*\"verdict\"[^{}]*\}", text, re.S)
    if match:
        try:
            obj = json.loads(match.group(0))
            if isinstance(obj, dict):
                v = str(obj.get("verdict") or "NO_GO").upper()
                return {
                    "verdict": "GO" if v == "GO" else "NO_GO",
                    "win_prob_est": float(obj.get("win_prob_est") or 0.0),
                    "reason": str(obj.get("reason") or "")[:200],
                }
        except (ValueError, json.JSONDecodeError):
            pass
    return {"verdict": "NO_GO", "win_prob_est": 0.0, "reason": "unparseable_triage_output"}


def _run_model(model: str, prompt: str, timeout_s: int, run_fn: Any = subprocess.run) -> tuple[int, str]:
    """Run one bounded headless agy invocation."""
    proc = run_fn(
        ["agy", "--settings", '{"modelProvider":""}', "--model", model, "--print-timeout", str(timeout_s), "-p", prompt],
        capture_output=True, text=True, check=False, timeout=timeout_s + 15,
    )
    return int(proc.returncode), str(proc.stdout or "").strip()


def process_action_queue(
    queue_path: Path = ACTION_QUEUE_PATH,
    *,
    dry_run: bool = False,
    execute_tier2: bool = False,
    run_fn: Any = subprocess.run,
    notify_fn: Any = send_telegram_message,
    ram_level: str | None = None,
) -> dict[str, Any]:
    """Run RAM/Quota-guarded 3-tier cascade over pending items in action_queue.json."""
    if not queue_path.exists():
        return {"status": "empty", "processed": 0}
    try:
        queue = json.loads(queue_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": "unreadable_queue", "processed": 0}
    pending = [it for it in queue if isinstance(it, dict) and it.get("status") == "pending"]
    if not pending:
        return {"status": "no_pending", "processed": 0}

    ram = ram_level or _check_ram_pressure()
    quota = check_gemini_quota(run_fn=run_fn)
    five_h, weekly = quota["five_hour_pct"], quota["weekly_pct"]
    if ram == "high" or five_h < MIN_TIER1_5H_PCT or weekly < MIN_TIER1_WEEKLY_PCT:
        return {"status": "deferred_guard", "ram": ram, "quota": quota, "pending": len(pending)}

    results: list[dict[str, Any]] = []
    for item in pending[:3]:
        alert = str(item.get("alert") or "")
        tier = str(item.get("tier") or "discovery")
        if dry_run:
            results.append({"alert": alert[:80], "tier": tier, "action": "dry_run_would_escalate"})
            continue

        go = (tier == "money")
        triage: dict[str, Any] = {"verdict": "GO", "win_prob_est": 1.0, "reason": "money_signal"} if go else {}
        if not go:
            prompt = (
                "Evaluate this opportunity strictly for win probability and scam/trap risk. "
                "Respond ONLY with JSON: {\"verdict\":\"GO\"|\"NO_GO\",\"win_prob_est\":0.0,\"reason\":\"short\"}.\n"
                f"Opportunity: {alert}"
            )
            rc, out = _run_model(TIER1_MODEL, prompt, 90, run_fn=run_fn)
            triage = _parse_verdict_json(out) if rc == 0 else {"verdict": "NO_GO", "win_prob_est": 0.0, "reason": f"triage_rc_{rc}"}
            go = (triage["verdict"] == "GO")

        if not go:
            item["status"] = "dropped_triage"
            item["triage"] = triage
        elif execute_tier2 and weekly >= MIN_TIER2_WEEKLY_PCT and five_h >= MIN_TIER2_5H_PCT:
            t2_prompt = (
                "Draft a verified submission package into _sandbox/auto-bounty/ready_to_submit/ "
                "(NEVER auto-submit). Stop immediately if any spec/test fails.\n"
                f"Target: {alert}\nTriage: {json.dumps(triage, ensure_ascii=False)}"
            )
            rc2, _ = _run_model(TIER2_MODEL, t2_prompt, 180, run_fn=run_fn)
            item["status"] = "drafted_tier2" if rc2 == 0 else "tier2_failed"
            item["triage"] = triage
        else:
            item["status"] = "awaiting_user_go"
            item["triage"] = triage
            try:
                notify_fn(f"🎯 Cascade GO ({tier}): {alert[:160]}\nReason: {triage.get('reason','')}")
            except Exception:  # noqa: BLE001
                pass
        results.append({"alert": alert[:80], "status": item["status"], "triage": triage})

    if not dry_run:
        queue_path.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"status": "ok", "ram": ram, "quota": quota, "processed": len(results), "results": results}


def main() -> int:
    """CLI entrypoint for 3-tier Cascade wake-up."""
    parser = argparse.ArgumentParser(description="NeonForge 3-tier Cascade wake-up coordinator")
    parser.add_argument("--dry-run", action="store_true", help="Inspect guard & queue without calling LLM")
    parser.add_argument("--triage-only", action="store_true", help="Run Tier-1 Helium triage only (default)")
    parser.add_argument("--execute", action="store_true", help="Allow Tier-2 Orchestrator Neon drafting if quota allows")
    args = parser.parse_args()
    res = process_action_queue(dry_run=args.dry_run, execute_tier2=(args.execute and not args.triage_only))
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
