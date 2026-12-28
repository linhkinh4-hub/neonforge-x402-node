#!/usr/bin/env python3
"""0-token fast-exit watcher gate and HTTP 429 Retry-After backoff helper.

Core rule: periodic background polling NEVER invokes an LLM. A deterministic
Python daemon checks feeds, health, and deadlines, writes a compact JSON brief,
and sets `needs_action=True` ONLY on genuine state transitions.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable


@dataclass
class GateDecision:
    needs_action: bool
    reasons: list[str] = field(default_factory=list)
    state_changed: bool = False
    state_hash: str = ""
    tokens_burned: int = 0


def stable_digest(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def evaluate_delta_gate(
    current_snapshot: dict[str, Any],
    state_file: Path,
    *,
    required_daemons: tuple[str, ...] = (),
    min_free_pot_usd: float = 20.0,
) -> GateDecision:
    """Compare live deterministic snapshot against persisted state; wake LLM only on real delta."""
    prev: dict[str, Any] = {}
    if state_file.exists():
        try:
            prev = json.loads(state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            prev = {}

    reasons: list[str] = []

    # 1. Daemon health gate
    daemons = current_snapshot.get("daemons") or {}
    for name in required_daemons:
        st = str(daemons.get(name, "NOT_LOADED"))
        if st == "NOT_LOADED" or ("exit=0" not in st and "running" not in st.lower()):
            reasons.append(f"daemon_unhealthy:{name}({st})")

    # 2. Brand-new $0-fee Day-1 opportunities (ignore already-seen slugs)
    seen_slugs = set(prev.get("seen_slugs") or [])
    new_hits: list[str] = []
    for item in current_snapshot.get("opportunities") or []:
        slug = str(item.get("slug") or "")
        fee = float(item.get("entry_fee_usd") or 0.0)
        pot = float(item.get("pot_usd") or 0.0)
        missed_days = int(item.get("missed_days") or 0)
        if slug and slug not in seen_slugs and fee == 0.0 and pot >= min_free_pot_usd and missed_days == 0:
            new_hits.append(slug)
            seen_slugs.add(slug)
    if new_hits:
        reasons.append(f"new_day1_free_opportunities:{','.join(sorted(new_hits))}")

    # 3. Pre-close promotion or claim events
    for ev in current_snapshot.get("urgent_events") or []:
        reasons.append(f"urgent:{ev}")

    curr_hash = stable_digest(current_snapshot)
    changed = curr_hash != str(prev.get("last_hash") or "")

    state_file.parent.mkdir(parents=True, exist_ok=True)
    next_state = {
        "last_hash": curr_hash,
        "seen_slugs": sorted(seen_slugs),
        "updated_at": int(time.time()),
    }
    state_file.write_text(json.dumps(next_state, indent=2) + "\n", encoding="utf-8")

    return GateDecision(
        needs_action=bool(reasons),
        reasons=reasons,
        state_changed=changed,
        state_hash=curr_hash,
        tokens_burned=0,
    )


def compute_backoff_seconds(
    attempt: int,
    *,
    retry_after_header: str | None = None,
    base_sec: float = 2.0,
    cap_sec: float = 120.0,
) -> float:
    """Honor HTTP 429 Retry-After headers before falling back to capped exponential backoff."""
    if retry_after_header:
        try:
            parsed = float(retry_after_header.strip())
            if parsed > 0:
                return min(cap_sec, parsed)
        except ValueError:
            pass
    exp = base_sec * (2 ** max(0, attempt))
    return min(cap_sec, exp)


def retry_with_429_guard(
    fn: Callable[[], Any],
    *,
    max_attempts: int = 4,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> Any:
    """Execute a network call while cleanly backing off on HTTP 429 or transient errors."""
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            code = getattr(exc, "code", None)
            hdrs = getattr(exc, "headers", None)
            retry_after = hdrs.get("Retry-After") if hdrs and hasattr(hdrs, "get") else None
            if attempt + 1 >= max_attempts:
                break
            delay = compute_backoff_seconds(attempt, retry_after_header=retry_after)
            if code == 429 or retry_after or attempt < max_attempts - 1:
                sleep_fn(delay)
    assert last_exc is not None
    raise last_exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a 0-token delta gate demonstration.")
    parser.add_argument("--state", type=Path, default=Path("/tmp/zero_token_gate_demo.json"))
    parser.add_argument("--demo", action="store_true", help="Run a deterministic demo check.")
    args = parser.parse_args(argv)

    sample = {
        "daemons": {"watcher": "pid=101 exit=0", "trading_fleet": "pid=102 exit=0"},
        "opportunities": [
            {"slug": "new-day1-quant-race", "entry_fee_usd": 0.0, "pot_usd": 100.0, "missed_days": 0},
            {"slug": "late-day3-trap", "entry_fee_usd": 0.0, "pot_usd": 100.0, "missed_days": 2},
        ],
        "urgent_events": [],
    }
    decision = evaluate_delta_gate(sample, args.state, required_daemons=("watcher", "trading_fleet"))
    print(json.dumps(asdict(decision), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
