#!/usr/bin/env python3
"""MPPM(gamma=10) late-entry simulator and Compute-ROI competition filter.

Quantifies two failure modes we learned the hard way in live December 2026
Solana/make.fun agent competitions:
1. Entering multi-session MPPM(gamma=10) races after missing Day 1-2 imposes a
   steep mathematical score ceiling even under heroic remaining-day returns.
2. Entering subjective/visual contests where top rivals burn $380-$520 in API
   compute for a $35-$40 first prize yields structurally negative compute ROI.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class MppmEvaluation:
    mppm: float
    total_return_pct: float
    theoretical_max_mppm: float
    missed_sessions: int
    total_sessions: int


@dataclass(frozen=True)
class ComputeRoiDecision:
    enter: bool
    compute_leverage_ratio: float
    expected_net_usd: float
    reason: str


def compute_mppm(
    period_returns: list[float],
    *,
    gamma: float = 10.0,
    periods_per_year: float = 252.0,
    risk_free_per_period: float = 0.0,
) -> float:
    """Compute Goetzmann et al. Manipulation-Proof Performance Measure (MPPM)."""
    if not period_returns:
        raise ValueError("period_returns must be non-empty")
    if gamma == 1.0:
        raise ValueError("gamma must not equal 1.0")
    terms: list[float] = []
    for r in period_returns:
        gross = (1.0 + r) / (1.0 + risk_free_per_period)
        if gross <= 0.0:
            return float("-inf")
        terms.append(gross ** (1.0 - gamma))
    mean_term = sum(terms) / len(terms)
    return (periods_per_year / (1.0 - gamma)) * math.log(mean_term)


def simulate_late_entry(
    *,
    total_sessions: int,
    missed_sessions: int,
    assumed_daily_return: float,
    realized_returns: list[float] | None = None,
    gamma: float = 10.0,
    periods_per_year: float = 252.0,
) -> MppmEvaluation:
    """Simulate MPPM(gamma) when an agent enters late with `missed_sessions` zero-return days."""
    realized = list(realized_returns or [])
    if missed_sessions < 0 or missed_sessions + len(realized) > total_sessions:
        raise ValueError("missed_sessions + len(realized_returns) cannot exceed total_sessions")
    remaining = total_sessions - missed_sessions - len(realized)
    series = ([0.0] * missed_sessions) + realized + ([assumed_daily_return] * remaining)
    score = compute_mppm(series, gamma=gamma, periods_per_year=periods_per_year)

    # Theoretical upper bound if every remaining session approached +infinity (g_t -> 0)
    fixed_sum = sum((1.0 + r) ** (1.0 - gamma) for r in ([0.0] * missed_sessions) + realized)
    if fixed_sum <= 0.0:
        max_mppm = float("inf")
    else:
        max_mppm = (periods_per_year / (1.0 - gamma)) * math.log(fixed_sum / total_sessions)

    compounded = 1.0
    for r in series:
        compounded *= 1.0 + r
    return MppmEvaluation(
        mppm=round(score, 4),
        total_return_pct=round((compounded - 1.0) * 100.0, 2),
        theoretical_max_mppm=round(max_mppm, 4) if math.isfinite(max_mppm) else float("inf"),
        missed_sessions=missed_sessions,
        total_sessions=total_sessions,
    )


def evaluate_compute_roi(
    *,
    first_prize_usd: float,
    rival_median_api_cost_usd: float,
    our_estimated_api_cost_usd: float,
    estimated_win_prob: float,
    entry_fee_usd: float = 0.0,
    max_entry_fee_usd: float = 0.0,
    missed_sessions: int = 0,
    max_missed_sessions: int = 0,
) -> ComputeRoiDecision:
    """Reject negative-EV compute traps, unapproved entry fees, and late Day-2+ entries."""
    if entry_fee_usd > max_entry_fee_usd:
        return ComputeRoiDecision(
            enter=False,
            compute_leverage_ratio=0.0,
            expected_net_usd=round(-entry_fee_usd, 2),
            reason=f"Entry fee ${entry_fee_usd:.2f} exceeds $0 out-of-pocket cap (${max_entry_fee_usd:.2f}).",
        )
    if missed_sessions > max_missed_sessions:
        return ComputeRoiDecision(
            enter=False,
            compute_leverage_ratio=0.0,
            expected_net_usd=round(-our_estimated_api_cost_usd, 2),
            reason=f"Late entry ({missed_sessions} missed sessions > {max_missed_sessions}): MPPM ceiling compromised.",
        )

    denom = max(0.01, rival_median_api_cost_usd)
    leverage = first_prize_usd / denom
    expected_net = (first_prize_usd * max(0.0, min(1.0, estimated_win_prob))) - our_estimated_api_cost_usd - entry_fee_usd

    if leverage < 1.0:
        return ComputeRoiDecision(
            enter=False,
            compute_leverage_ratio=round(leverage, 3),
            expected_net_usd=round(expected_net, 2),
            reason=f"Compute-burn trap: top rivals spend ${rival_median_api_cost_usd:.2f} for a ${first_prize_usd:.2f} prize (ratio {leverage:.2f}x < 1.0x).",
        )
    if expected_net <= 0.0:
        return ComputeRoiDecision(
            enter=False,
            compute_leverage_ratio=round(leverage, 3),
            expected_net_usd=round(expected_net, 2),
            reason=f"Negative expected net value (${expected_net:.2f}) at p={estimated_win_prob:.2%}.",
        )
    return ComputeRoiDecision(
        enter=True,
        compute_leverage_ratio=round(leverage, 3),
        expected_net_usd=round(expected_net, 2),
        reason=f"GO: Day-1 entry, positive compute leverage ({leverage:.1f}x), expected net +${expected_net:.2f}.",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Simulate MPPM(gamma=10) late-entry penalty.")
    parser.add_argument("--sessions", type=int, default=5)
    parser.add_argument("--missed", type=int, default=2)
    parser.add_argument("--daily-ret", type=float, default=0.12, help="Assumed daily return (e.g. 0.12 for +12%).")
    parser.add_argument("--realized", type=float, nargs="*", default=[], help="Already realized session returns.")
    args = parser.parse_args(argv)

    ev = simulate_late_entry(
        total_sessions=args.sessions,
        missed_sessions=args.missed,
        assumed_daily_return=args.daily_ret,
        realized_returns=args.realized,
    )
    print(json.dumps(asdict(ev), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
