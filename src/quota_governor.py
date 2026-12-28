#!/usr/bin/env python3
"""Quota-aware state machine and single-concurrency lock for constrained hosts.

Designed for 8GB-RAM developer machines running multi-agent automation under
rolling 5-hour and weekly LLM quota caps. Zero third-party dependencies.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Iterator


class QuotaMode(str, Enum):
    NORMAL = "NORMAL"
    ECO = "ECO"
    HARD_BRAKE = "HARD_BRAKE"


@dataclass(frozen=True)
class QuotaPolicy:
    mode: QuotaMode
    max_concurrency: int
    planner_model: str
    executor_model: str
    allow_auto_spawn: bool
    reason: str


@dataclass(frozen=True)
class ModelTierRoute:
    task_kind: str
    selected_tier: str
    model: str
    estimated_cost_multiplier: float
    rationale: str


def evaluate_quota(
    five_hour_pct: float,
    weekly_pct: float,
    *,
    eco_5h: float = 25.0,
    eco_weekly: float = 30.0,
    brake_5h: float = 15.0,
    brake_weekly: float = 10.0,
    ram_pressure_high: bool = False,
) -> QuotaPolicy:
    """Classify rolling quota + memory pressure into a deterministic operating mode."""
    h5 = max(0.0, min(100.0, float(five_hour_pct)))
    wk = max(0.0, min(100.0, float(weekly_pct)))

    if h5 <= brake_5h or wk <= brake_weekly:
        return QuotaPolicy(
            mode=QuotaMode.HARD_BRAKE,
            max_concurrency=1,
            planner_model="none",
            executor_model="0-token-python",
            allow_auto_spawn=False,
            reason=f"Quota floor breached (5h={h5:.0f}%, weekly={wk:.0f}%): deterministic scripts only.",
        )

    if h5 <= eco_5h or wk <= eco_weekly or ram_pressure_high:
        why = "RAM pressure high" if ram_pressure_high else f"5h={h5:.0f}%, weekly={wk:.0f}%"
        return QuotaPolicy(
            mode=QuotaMode.ECO,
            max_concurrency=1 if ram_pressure_high else 2,
            planner_model="flagship-medium",
            executor_model="fast-high",
            allow_auto_spawn=False,
            reason=f"ECO throttle active ({why}): defer auto-spawns until 5h>=35% & weekly>=25%.",
        )

    return QuotaPolicy(
        mode=QuotaMode.NORMAL,
        max_concurrency=2,
        planner_model="flagship-xhigh",
        executor_model="fast-high",
        allow_auto_spawn=(h5 >= 35.0 and wk >= 25.0),
        reason=f"Healthy headroom (5h={h5:.0f}%, weekly={wk:.0f}%): planner/executor split enabled.",
    )


def route_model_tier(task_kind: str, policy: QuotaPolicy) -> ModelTierRoute:
    """Assign 0-token Python, fast executor, or flagship planner strictly by task class."""
    kind = task_kind.strip().lower()
    zero_token_tasks = {
        "poll",
        "heartbeat",
        "healthcheck",
        "wallet_balance",
        "leaderboard_scan",
        "risk_stop",
        "eod_flatten",
        "secret_scan",
    }
    if kind in zero_token_tasks or policy.mode == QuotaMode.HARD_BRAKE:
        return ModelTierRoute(
            task_kind=kind,
            selected_tier="0-token",
            model="python3-stdlib",
            estimated_cost_multiplier=0.0,
            rationale="Deterministic loop or HARD_BRAKE active; zero LLM tokens permitted.",
        )

    planner_tasks = {"architecture", "strategy_math", "post_mortem", "security_audit", "final_review"}
    if kind in planner_tasks:
        return ModelTierRoute(
            task_kind=kind,
            selected_tier="planner",
            model=policy.planner_model,
            estimated_cost_multiplier=1.0,
            rationale="High-leverage design or audit step; bounded to 1-3 turns.",
        )

    return ModelTierRoute(
        task_kind=kind,
        selected_tier="executor",
        model=policy.executor_model,
        estimated_cost_multiplier=0.35,
        rationale="Implementation, tests, or iteration offloaded to fast executor tier.",
    )


@contextlib.contextmanager
def single_build_lock(lock_path: Path) -> Iterator[bool]:
    """Non-blocking POSIX flock guaranteeing at most 1 heavy build runs at a time."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    acquired = False
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            acquired = True
            os.ftruncate(fd, 0)
            os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        except BlockingIOError:
            acquired = False
        yield acquired
    finally:
        if acquired:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
        os.close(fd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate LLM quota mode and task routing.")
    parser.add_argument("--five-hour", type=float, required=True, help="Remaining 5h quota percentage (0-100).")
    parser.add_argument("--weekly", type=float, required=True, help="Remaining weekly quota percentage (0-100).")
    parser.add_argument("--task", default="poll", help="Task kind (poll, architecture, implement, security_audit).")
    parser.add_argument("--ram-high", action="store_true", help="Flag high host memory pressure.")
    args = parser.parse_args(argv)

    policy = evaluate_quota(args.five_hour, args.weekly, ram_pressure_high=args.ram_high)
    route = route_model_tier(args.task, policy)
    print(json.dumps({"policy": asdict(policy), "route": asdict(route)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
