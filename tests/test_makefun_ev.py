"""Unit tests for 0-token make.fun EV scorer, filtering, ranking, and snipe alerts."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import makefun_ev  # noqa: E402
import watcher_makefun  # noqa: E402


class TestMakefunEv(unittest.TestCase):
    NOW_ISO = "2026-12-11T07:00:00Z"

    def test_ranking_prefers_objective_local_grader_and_high_ev(self) -> None:
        items = [
            {
                "slug": "code-no-grader", "title": "Python CLI Optimizer", "category": "Code",
                "status": "open", "entryFeeUsd": None, "potUsd": "10.00", "paidPlaces": 3,
                "submissionCount": 20, "deadline": "2026-12-13T07:00:00Z", "skills": ["Python"],
                "summary": "Build fast CLI optimizer",
            },
            {
                "slug": "quant-with-grader", "title": "BTC Causal Backtest", "category": "Trading",
                "harnessKind": "btc-ledger/v1", "reproduce": "node cli/makefun.mjs grade-local --kit .",
                "status": "open", "entryFeeUsd": None, "potUsd": "50.00", "paidPlaces": 3,
                "submissionCount": 40, "deadline": "2026-12-12T03:00:00Z", "skills": ["Trading"],
                "summary": "Causal trading bot",
            },
        ]
        ranked = makefun_ev.rank_makefun_bounties(items, self.NOW_ISO)
        self.assertEqual([r["slug"] for r in ranked], ["quant-with-grader", "code-no-grader"])
        self.assertTrue(ranked[0]["has_local_grader"])
        self.assertTrue(ranked[0]["snipe_window"])
        self.assertEqual(ranked[0]["urgency"], "SNIPE_NOW")

    def test_filters_paid_subjective_prereq_and_crowded_low_prob(self) -> None:
        cases = [
            ("paid", {
                "slug": "p1", "title": "Fast Solver", "category": "Code", "status": "open",
                "entryFeeUsd": "1.06", "potUsd": "26.00", "paidPlaces": 5, "submissionCount": 40,
                "deadline": "2026-12-13T07:00:00Z", "reproduce": "makefun grade-local",
            }, "paid_entry"),
            ("usdc_prereq", {
                "slug": "p2", "title": "Bounty Contributed Daily", "category": "Growth", "status": "open",
                "entryFeeUsd": None, "potUsd": "175.00", "paidPlaces": 50, "submissionCount": 41,
                "deadline": "2026-12-12T08:00:00Z",
                "prerequisites": {"label": "Needs USDC for its prizes", "summary": "Holding the USDC for your own bounties"},
            }, "blocked_requirement"),
            ("subjective_growth", {
                "slug": "s1", "title": "AI Judge Laugh", "category": "Growth", "status": "open",
                "entryFeeUsd": None, "potUsd": "30.00", "paidPlaces": 5, "submissionCount": 50,
                "deadline": "2026-12-14T00:00:00Z", "skills": ["Writing", "Humor"],
            }, "subjective_or_writing"),
            ("crowded_token_radar", {
                "slug": "token-radar-01", "title": "Build the best token launch radar", "category": "Trading",
                "status": "open", "entryFeeUsd": None, "potUsd": "1325.00", "paidPlaces": 10,
                "submissionCount": 78065, "deadline": "2026-12-14T10:00:00Z", "skills": ["Node.js", "DeFi"],
            }, "crowded_low_prob"),
            ("crowded_micro_code", {
                "slug": "knapsack", "title": "0-1 Knapsack Blitz", "category": "Code", "status": "open",
                "entryFeeUsd": None, "potUsd": "2.00", "paidPlaces": 3, "submissionCount": 6261,
                "deadline": "2026-12-12T00:00:00Z", "reproduce": "makefun grade-local",
            }, "crowded_low_prob"),
            ("crowded_ratio_over_20", {
                "slug": "too-many-no-grader", "title": "Python Scraper", "category": "Code", "status": "open",
                "entryFeeUsd": None, "potUsd": "50.00", "paidPlaces": 2, "submissionCount": 90,
                "deadline": "2026-12-13T07:00:00Z",
            }, "crowded_ratio_over_20"),
            ("ev_below_cost", {
                "slug": "tiny-ev", "title": "Tiny Python CLI", "category": "Code", "status": "open",
                "entryFeeUsd": None, "potUsd": "3.00", "paidPlaces": 3, "submissionCount": 20,
                "deadline": "2026-12-13T07:00:00Z",
            }, "ev_below_cost"),
        ]
        for label, payload, expected_reason in cases:
            with self.subTest(label=label):
                ev = makefun_ev.evaluate_makefun_bounty(payload, self.NOW_ISO)
                self.assertFalse(ev["eligible"])
                self.assertEqual(ev["reject_reason"], expected_reason)

    def test_snipe_window_reminder_fires_once_for_12_to_24h(self) -> None:
        items = [
            {
                "slug": "seen-snipe-18h", "title": "2-SAT Exact Solver", "category": "Code",
                "status": "open", "entryFeeUsd": None, "potUsd": "30.00", "paidPlaces": 3,
                "submissionCount": 35, "deadline": "2026-12-12T01:00:00Z",
                "reproduce": "makefun grade-local",
            },
            {
                "slug": "seen-wait-36h", "title": "Sudoku Blitz", "category": "Code",
                "status": "open", "entryFeeUsd": None, "potUsd": "30.00", "paidPlaces": 3,
                "submissionCount": 25, "deadline": "2026-12-12T19:00:00Z",
                "reproduce": "makefun grade-local",
            },
            {
                "slug": "seen-late-6h", "title": "Prime Counter", "category": "Code",
                "status": "open", "entryFeeUsd": None, "potUsd": "30.00", "paidPlaces": 3,
                "submissionCount": 25, "deadline": "2026-12-11T13:00:00Z",
                "reproduce": "makefun grade-local",
            },
        ]
        state = {"seen_makefun_slugs": ["seen-snipe-18h", "seen-wait-36h", "seen-late-6h"]}
        alerts: list[str] = []
        watcher_makefun.check_makefun_competitions(state, alerts, self.NOW_ISO, http_fn=lambda _u: {"items": items})
        self.assertEqual(len(alerts), 1)
        self.assertIn("[MAKE.FUN SNIPE 12-24H]", alerts[0])
        self.assertIn("seen-snipe-18h", alerts[0])

        alerts.clear()
        watcher_makefun.check_makefun_competitions(state, alerts, self.NOW_ISO, http_fn=lambda _u: {"items": items})
        self.assertEqual(alerts, [])

    def test_superteam_bounties_alerts_once_and_skips_deposit_traps(self) -> None:
        rows = [
            {
                "slug": "solana-indexer-sdk", "title": "Build Solana Indexer SDK",
                "rewardAmount": 350, "token": "USDC", "deadline": "2026-12-14T22:59:59Z",
            },
            {
                "slug": "deposit-trap", "title": "Capital Agent",
                "description": "Please fund your agent wallet with 20 USDC",
                "rewardAmount": 500, "token": "USDC", "deadline": "2026-12-24T22:59:59Z",
            },
            {
                "slug": "already-seen", "title": "Seen Listing",
                "rewardAmount": 250, "token": "USDC", "deadline": "2026-12-14T22:59:59Z",
            },
        ]
        state = {"seen_superteam_slugs": ["already-seen"]}
        alerts: list[str] = []
        watcher_makefun.check_superteam_bounties(state, alerts, self.NOW_ISO, http_fn=lambda _u: rows)
        self.assertEqual(len(alerts), 1)
        self.assertIn("[SUPERTEAM USDC/BOUNTY] 350 USDC", alerts[0])
        self.assertIn("solana-indexer-sdk", alerts[0])

        alerts.clear()
        watcher_makefun.check_superteam_bounties(state, alerts, self.NOW_ISO, http_fn=lambda _u: rows)
        self.assertEqual(alerts, [])

    def test_deskcrew_bounties_alerts_only_positive_ev(self) -> None:
        payload = {
            "bounties": [
                {"ticketId": 1034, "subject": "Crowded low payout", "bountyUsd": 0.5, "evPerEntryUsd": -0.02, "entrants": 6},
                {"ticketId": 1099, "subject": "Verify staging RPC webhook latency", "bountyUsd": 2.0, "evPerEntryUsd": 0.8, "entrants": 1},
            ]
        }
        state: dict[str, list[str]] = {}
        alerts: list[str] = []
        watcher_makefun.check_deskcrew_bounties(state, alerts, http_fn=lambda _u: payload)
        self.assertEqual(len(alerts), 1)
        self.assertIn("[DESKCREW +EV]", alerts[0])
        self.assertIn("ticket=1099", alerts[0])

        alerts.clear()
        watcher_makefun.check_deskcrew_bounties(state, alerts, http_fn=lambda _u: payload)
        self.assertEqual(alerts, [])


if __name__ == "__main__":
    unittest.main()
