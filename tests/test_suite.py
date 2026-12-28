#!/usr/bin/env python3
"""Comprehensive stdlib unittest suite for zero-token-agent-ops."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.mppm_ev_gate import compute_mppm, evaluate_compute_roi, simulate_late_entry
from src.quota_governor import QuotaMode, evaluate_quota, route_model_tier, single_build_lock
from src.secret_leak_gate import scan_path, scan_text
from src.zero_token_gate import compute_backoff_seconds, evaluate_delta_gate, retry_with_429_guard


class TestQuotaGovernor(unittest.TestCase):
    def test_normal_mode_enables_split(self) -> None:
        p = evaluate_quota(62, 89)
        self.assertEqual(p.mode, QuotaMode.NORMAL)
        self.assertTrue(p.allow_auto_spawn)
        self.assertEqual(route_model_tier("architecture", p).selected_tier, "planner")
        self.assertEqual(route_model_tier("implement", p).selected_tier, "executor")
        self.assertEqual(route_model_tier("poll", p).selected_tier, "0-token")

    def test_eco_mode_blocks_auto_spawn(self) -> None:
        p = evaluate_quota(25, 59)
        self.assertEqual(p.mode, QuotaMode.ECO)
        self.assertFalse(p.allow_auto_spawn)

    def test_hard_brake_forces_zero_token_everywhere(self) -> None:
        p = evaluate_quota(12, 40)
        self.assertEqual(p.mode, QuotaMode.HARD_BRAKE)
        self.assertEqual(route_model_tier("architecture", p).selected_tier, "0-token")
        self.assertEqual(route_model_tier("implement", p).estimated_cost_multiplier, 0.0)

    def test_ram_pressure_forces_single_concurrency(self) -> None:
        p = evaluate_quota(80, 90, ram_pressure_high=True)
        self.assertEqual(p.mode, QuotaMode.ECO)
        self.assertEqual(p.max_concurrency, 1)

    def test_single_build_lock_blocks_second_holder(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lp = Path(td) / "build.lock"
            with single_build_lock(lp) as first:
                self.assertTrue(first)
                with single_build_lock(lp) as second:
                    self.assertFalse(second)
            with single_build_lock(lp) as third:
                self.assertTrue(third)


class TestZeroTokenGate(unittest.TestCase):
    def test_delta_gate_wakes_only_on_new_day1_or_crash(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sf = Path(td) / "state.json"
            snap = {
                "daemons": {"watcher": "pid=10 exit=0"},
                "opportunities": [
                    {"slug": "race-day1", "entry_fee_usd": 0.0, "pot_usd": 100.0, "missed_days": 0},
                    {"slug": "race-late", "entry_fee_usd": 0.0, "pot_usd": 100.0, "missed_days": 2},
                    {"slug": "race-paid", "entry_fee_usd": 1.75, "pot_usd": 50.0, "missed_days": 0},
                ],
                "urgent_events": [],
            }
            d1 = evaluate_delta_gate(snap, sf, required_daemons=("watcher",))
            self.assertTrue(d1.needs_action)
            self.assertEqual(d1.tokens_burned, 0)
            self.assertIn("race-day1", d1.reasons[0])
            self.assertNotIn("race-late", d1.reasons[0])

            # Second identical tick must sleep with 0 actions
            d2 = evaluate_delta_gate(snap, sf, required_daemons=("watcher",))
            self.assertFalse(d2.needs_action)
            self.assertFalse(d2.state_changed)

            # Daemon death must immediately wake
            snap_bad = dict(snap, daemons={"watcher": "NOT_LOADED"})
            d3 = evaluate_delta_gate(snap_bad, sf, required_daemons=("watcher",))
            self.assertTrue(d3.needs_action)
            self.assertTrue(any("daemon_unhealthy:watcher" in r for r in d3.reasons))

    def test_retry_after_header_and_backoff(self) -> None:
        self.assertEqual(compute_backoff_seconds(0, retry_after_header="17"), 17.0)
        self.assertEqual(compute_backoff_seconds(3, base_sec=2.0, cap_sec=10.0), 10.0)

        sleeps: list[float] = []
        calls = {"n": 0}

        class Fake429(Exception):
            code = 429
            headers = {"Retry-After": "3"}

        def flaky() -> str:
            calls["n"] += 1
            if calls["n"] < 3:
                raise Fake429("rate limited")
            return "ok"

        res = retry_with_429_guard(flaky, max_attempts=4, sleep_fn=sleeps.append)
        self.assertEqual(res, "ok")
        self.assertEqual(sleeps, [3.0, 3.0])


class TestSecretLeakGate(unittest.TestCase):
    def test_detects_solana_keypair_array(self) -> None:
        fake_kp = "[" + ",".join(str((i * 7) % 256) for i in range(64)) + "]"
        hits = scan_text(f"wallet = {fake_kp}\n", filename="wallet.json")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].rule, "solana_keypair_json")

    def test_detects_api_keys_and_ignores_placeholders(self) -> None:
        # Construct realistic high-entropy synthetic token without committing any real credential
        synth_gh = "ghp_" + "aB3dE6fG9hI2jK5lM8nO1pQ4rS7tU0vW3xY6"
        hits = scan_text(f"TOKEN={synth_gh}\n", filename=".env")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].rule, "github_pat")

        safe = scan_text("GITHUB_TOKEN=YOUR_KEY_PLACEHOLDER_1234567890abcdef\n", filename=".env.example")
        self.assertEqual(safe, [])

    def test_entire_repo_is_secret_clean(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        findings = scan_path(repo_root)
        self.assertEqual(findings, [], msg=f"Unexpected secret findings: {json.dumps([f.__dict__ for f in findings])}")


class TestMppmEvGate(unittest.TestCase):
    def test_late_day3_stocks_ceiling_matches_live_math(self) -> None:
        # Live Dec 28 case: 2 missed sessions + 1.7% Day 3 + heroic +12% Day 4 & 5
        ev = simulate_late_entry(
            total_sessions=5,
            missed_sessions=2,
            realized_returns=[0.017],
            assumed_daily_return=0.12,
        )
        self.assertAlmostEqual(ev.mppm, 9.35, delta=0.05)
        self.assertAlmostEqual(ev.total_return_pct, 27.6, delta=0.1)
        self.assertLess(ev.mppm, 9.87)  # Still below live #3 benchmark!

    def test_day1_entry_beats_day3_at_same_daily_returns(self) -> None:
        day1 = simulate_late_entry(total_sessions=5, missed_sessions=0, assumed_daily_return=0.06)
        day3 = simulate_late_entry(total_sessions=5, missed_sessions=2, assumed_daily_return=0.06)
        self.assertGreater(day1.mppm, day3.mppm * 1.5)

    def test_drawdown_penalty_in_mppm10(self) -> None:
        smooth = compute_mppm([0.04, 0.04, 0.04, 0.04, 0.04], gamma=10.0)
        choppy = compute_mppm([0.22, -0.08, 0.12, -0.05, 0.02], gamma=10.0)
        self.assertGreater(smooth, choppy)

    def test_compute_roi_rejects_game_trap_and_accepts_quant_day1(self) -> None:
        game = evaluate_compute_roi(
            first_prize_usd=40.0,
            rival_median_api_cost_usd=388.66,
            our_estimated_api_cost_usd=25.0,
            estimated_win_prob=0.05,
        )
        self.assertFalse(game.enter)
        self.assertIn("Compute-burn trap", game.reason)

        late = evaluate_compute_roi(
            first_prize_usd=40.0,
            rival_median_api_cost_usd=8.0,
            our_estimated_api_cost_usd=3.0,
            estimated_win_prob=0.2,
            missed_sessions=2,
        )
        self.assertFalse(late.enter)
        self.assertIn("Late entry", late.reason)

        quant = evaluate_compute_roi(
            first_prize_usd=40.0,
            rival_median_api_cost_usd=5.34,
            our_estimated_api_cost_usd=2.50,
            estimated_win_prob=0.15,
            missed_sessions=0,
        )
        self.assertTrue(quant.enter)
        self.assertGreater(quant.expected_net_usd, 0.0)


if __name__ == "__main__":
    unittest.main()
