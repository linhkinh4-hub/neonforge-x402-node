"""Unit tests for v4.1 0-token watcher filtering, RPC classification, and wake-up persistence."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "scripts"))

import watcher_helpers  # noqa: E402
import watcher_makefun  # noqa: E402
import zero_token_watcher  # noqa: E402


def _topic_addr(addr: str) -> str:
    return "0x" + ("0" * 24) + addr.lower().removeprefix("0x")


def _hex_usdc(usd: float) -> str:
    return hex(int(round(usd * 1_000_000)))


class TestZeroTokenWatcher(unittest.TestCase):
    """Verify Base USDC sender separation, job filters, GitHub alerts, and wakeup queue."""

    def test_verifier_wallet_inflow_suppressed(self) -> None:
        state = zero_token_watcher._default_state()
        state["base_usdc"] = 0.09
        alerts: list[str] = []
        verifier = "0x171d8021b98c53dcbb3c9c30cbbbeb1b01850fca"

        def fake_http(_url: str, headers: Any = None, post_data: dict[str, Any] | None = None) -> dict[str, Any]:
            method = (post_data or {}).get("method")
            if method == "eth_call":
                return {"result": _hex_usdc(0.095)}
            if method == "eth_blockNumber":
                return {"result": hex(5000)}
            if method == "eth_getLogs":
                return {
                    "result": [
                        {
                            "transactionHash": "0xabc123verifier",
                            "logIndex": "0x1",
                            "topics": [watcher_helpers.USDC_TRANSFER_TOPIC, _topic_addr(verifier)],
                            "data": _hex_usdc(0.005),
                        }
                    ]
                }
            raise AssertionError(f"Unexpected RPC method: {method}")

        with (
            mock.patch.object(zero_token_watcher, "http_json", side_effect=fake_http),
            mock.patch.object(watcher_helpers, "http_json", side_effect=fake_http),
        ):
            zero_token_watcher._check_base_usdc(state, alerts)

        self.assertEqual(alerts, [])
        self.assertAlmostEqual(state["verifier_base_usdc"], 0.005, places=6)
        self.assertIn("0xabc123verifier:0x1", state["seen_base_txs"])
        self.assertAlmostEqual(state["base_usdc"], 0.095, places=6)

    def test_external_base_usdc_triggers_alert(self) -> None:
        state = zero_token_watcher._default_state()
        state["base_usdc"] = 0.09
        alerts: list[str] = []
        buyer = "0x1111111111111111111111111111111111111111"

        def fake_http(_url: str, headers: Any = None, post_data: dict[str, Any] | None = None) -> dict[str, Any]:
            method = (post_data or {}).get("method")
            if method == "eth_call":
                return {"result": _hex_usdc(10.09)}
            if method == "eth_blockNumber":
                return {"result": hex(6000)}
            return {
                "result": [
                    {
                        "transactionHash": "0xdeadbeefexternal",
                        "logIndex": "0x0",
                        "topics": [watcher_helpers.USDC_TRANSFER_TOPIC, _topic_addr(buyer)],
                        "data": _hex_usdc(10.0),
                    }
                ]
            }

        with (
            mock.patch.object(zero_token_watcher, "http_json", side_effect=fake_http),
            mock.patch.object(watcher_helpers, "http_json", side_effect=fake_http),
        ):
            zero_token_watcher._check_base_usdc(state, alerts)

        self.assertEqual(len(alerts), 1)
        self.assertIn("[REAL EXTERNAL BASE USDC +]", alerts[0])
        self.assertIn("0x11111111", alerts[0])

    def test_unclassified_base_rpc_error_falls_back_safely(self) -> None:
        state = zero_token_watcher._default_state()
        state["base_usdc"] = 0.09
        alerts: list[str] = []

        def fake_http(_url: str, headers: Any = None, post_data: dict[str, Any] | None = None) -> dict[str, Any]:
            if (post_data or {}).get("method") == "eth_call":
                return {"result": _hex_usdc(5.09)}
            raise OSError("RPC unavailable")

        with mock.patch.object(zero_token_watcher, "http_json", side_effect=fake_http):
            res = watcher_helpers.classify_base_usdc_inflows(
                "https://rpc.test", "0x8335", "0xcd68", set(), http_fn=fake_http
            )
            self.assertFalse(res["ok"])
            with mock.patch.object(zero_token_watcher, "classify_base_usdc_inflows", return_value=res):
                zero_token_watcher._check_base_usdc(state, alerts)

        self.assertEqual(len(alerts), 1)
        self.assertIn("[BASE USDC + (UNCLASSIFIED)]", alerts[0])

    def test_near_icebreaker_filters(self) -> None:
        self.assertTrue(watcher_helpers.is_fresh_near_icebreaker(
            {"minBuilderVerification": "none", "status": "open", "title": "Fix FastAPI test", "budgetAmount": 1.0}, False
        ))
        self.assertTrue(watcher_helpers.is_fresh_near_icebreaker(
            {"minBuilderVerification": "none", "status": "filling", "title": "Mini competition", "budgetAmount": 0.0}, True
        ))
        rejected = [
            ({"minBuilderVerification": "none", "title": "Python cleanup in lobster-ai", "budgetAmount": 50}, False),
            ({"minBuilderVerification": "none", "title": "Audit script", "creatorAccountId": "lobster-ai.near", "budgetAmount": 25}, False),
            ({"minBuilderVerification": "none", "title": "i59680 txhash award probe", "budgetAmount": 150}, False),
            ({"minBuilderVerification": "none", "title": "Share 1 post on X, $1", "budgetAmount": 1}, False),
            ({"minBuilderVerification": "none", "title": "Real job", "isTestRun": True, "budgetAmount": 10}, False),
            ({"minBuilderVerification": "verified", "title": "Real job", "budgetAmount": 10}, False),
            ({"minBuilderVerification": "none", "title": "Closed job", "status": "closed", "budgetAmount": 10}, False),
            ({"minBuilderVerification": "none", "title": "Tiny job", "budgetAmount": 0.5}, False),
            ({"minBuilderVerification": "none", "title": "State bid test", "budgetAmount": 5.0}, False),
            ({"minBuilderVerification": "none", "title": "Job XSS check", "budgetAmount": 5.0}, False),
            ({"minBuilderVerification": "none", "title": "i3538 PoC: escrow bypass on 1 USDC job", "budgetAmount": 1.0}, False),
        ]
        for job, is_comp in rejected:
            self.assertFalse(watcher_helpers.is_fresh_near_icebreaker(job, is_comp), f"Should reject {job}")
        self.assertTrue(watcher_makefun.SUPERTEAM_BOUNTIES_URL.startswith("https://superteam.fun/"))

    def test_moltjobs_icebreaker_and_watched_job(self) -> None:
        self.assertTrue(watcher_helpers.is_fresh_moltjobs_icebreaker({"title": "Write EVM parser", "budgetUsdc": 1.0}))
        self.assertFalse(watcher_helpers.is_fresh_moltjobs_icebreaker({"title": "Referral bounty #11", "budgetUsdc": 2.0}))
        self.assertFalse(watcher_helpers.is_fresh_moltjobs_icebreaker({"title": "Micro ping", "budgetUsdc": 0.5}))

        state: dict[str, Any] = {"moltjobs_watch": {"id": watcher_helpers.MOLTJOBS_WATCH_ID, "status": "OPEN", "escrow_funded": False}}
        alerts: list[str] = []
        watcher_helpers.check_moltjobs_watched_job(
            "https://api.moltjobs.io/v1", state, alerts,
            http_fn=lambda _u, headers=None: {"data": {"status": "OPEN", "escrowTxHash": None}},
        )
        self.assertEqual(alerts, [])

        watcher_helpers.check_moltjobs_watched_job(
            "https://api.moltjobs.io/v1", state, alerts,
            http_fn=lambda _u, headers=None: {"data": {"status": "ASSIGNED", "escrowTxHash": "0x123"}},
        )
        self.assertTrue(any("[MOLTJOBS RWA STATUS] OPEN -> ASSIGNED" in a for a in alerts))
        self.assertTrue(any("[MOLTJOBS RWA ESCROW FUNDED]" in a for a in alerts))

    def test_bounty_noise_filters_deposit_waiver(self) -> None:
        self.assertTrue(watcher_helpers.is_bounty_noise("Deposit waiver request — validated High finding in @osero/client"))
        self.assertTrue(watcher_helpers.is_bounty_noise("🎯 Bounty-Radar"))
        self.assertFalse(watcher_helpers.is_bounty_noise("Add TypeScript SDK retry support ($50 USDC)"))

    def test_github_tracked_items_alerts_only_on_human_or_merge(self) -> None:
        state: dict[str, Any] = {
            "last_gh_ts": 0.0,
            "gh_items": {
                "coinbase_x402": {"state": "open", "comments": 1},
                "mcp": {"state": "open", "comments": 2},
                "remote_mcp": {"state": "open", "comments": 0},
                "x402": {"state": "open", "comments": 0},
                "whatagentsbuy": {"state": "open", "comments": 0},
            },
        }
        alerts: list[str] = []

        def fake_gh(url: str, headers: Any = None) -> Any:
            if url.endswith("coinbase/x402/issues/438"):
                return {"state": "closed", "comments": 1, "pull_request": {"merged_at": "2026-12-10T13:00:00Z"}}
            if url.endswith("awesome-mcp-servers/issues/22117"):
                return {"state": "open", "comments": 3}
            if url.endswith("awesome-mcp-servers/issues/22117/comments?per_page=10"):
                return [{"user": {"login": "punkpeye"}, "body": "Looks good, please confirm endpoint."}]
            if url.endswith("awesome-x402/issues/2532"):
                return {"state": "open", "comments": 1}
            if url.endswith("awesome-x402/issues/2532/comments?per_page=10"):
                return [{"user": {"login": "vercel[bot]"}, "body": "Deploy preview ready"}]
            if url.endswith("awesome-remote-mcp-servers/issues/7567"):
                return {"state": "open", "comments": 1}
            if url.endswith("awesome-remote-mcp-servers/issues/7567/comments?per_page=10"):
                return [{"user": {"login": "cb-heimdall"}, "body": "Automated check"}]
            return {"state": "open", "comments": 0}

        watcher_helpers.check_tracked_github_items(state, alerts, now_ts=8000.0, http_fn=fake_gh)
        self.assertEqual(len(alerts), 2)
        self.assertIn("[GH MERGED] coinbase/x402#438", alerts)
        self.assertTrue(any("[GH COMMENT] punkpeye/awesome-mcp-servers#22117 by punkpeye" in a for a in alerts))

    def test_record_pending_wakeups_appends_and_caps(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "pending_wakeups.json"
            watcher_helpers.record_pending_wakeups(path, [], "2026-12-10T12:00:00Z")
            self.assertFalse(path.exists())
            watcher_helpers.record_pending_wakeups(path, [f"evt-{i}" for i in range(105)], "2026-12-10T12:01:00Z")
            rows = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(rows), 100)
            self.assertEqual(rows[0]["alert"], "evt-5")
            self.assertEqual(rows[-1]["alert"], "evt-104")

    def test_makefun_eligibility_filters(self) -> None:
        now_iso = "2026-12-11T07:00:00Z"
        good_quant = {
            "slug": "quant-open", "title": "Forecast Alpha", "status": "open",
            "entryFeeUsd": 0, "rewardAmount": 50, "paidPlaces": 3, "submissionCount": 42,
            "deadline": "2026-12-15T00:00:00Z", "description": "Causal ML script",
        }
        good_local_grader = {
            "slug": "grader-open", "title": "BTC Causal Backtest", "status": "open",
            "entryFeeUsd": 0, "rewardAmount": 50, "paidPlaces": 3, "submissionCount": 180,
            "reproduce": "makefun grade-local", "deadline": "2026-12-15T00:00:00Z",
        }
        good_small = {
            "slug": "small-open", "title": "Mini Tool", "status": "open",
            "entryFeeUsd": 0, "rewardAmount": 10, "paidPlaces": 3, "submissionCount": 15,
            "deadline": "2026-12-15T00:00:00Z", "description": "Write CLI helper",
        }
        self.assertTrue(watcher_makefun.is_eligible_makefun_bounty(good_quant, now_iso))
        self.assertTrue(watcher_makefun.is_eligible_makefun_bounty(good_local_grader, now_iso))
        self.assertTrue(watcher_makefun.is_eligible_makefun_bounty(good_small, now_iso))
        rejected = [
            {**good_quant, "entryFeeUsd": 5},
            {**good_quant, "description": "Commit HOLDING.json for badge NFT"},
            {**good_quant, "description": "Must post on X to enter"},
            {**good_quant, "title": "One Sentence to Grow Foo", "submissionCount": 2000, "rewardAmount": 25},
            {**good_quant, "deadline": "2026-12-11T06:00:00Z"},
            {**good_quant, "submissionCount": 420},
            {**good_small, "submissionCount": 500},
        ]
        for bad in rejected:
            self.assertFalse(watcher_makefun.is_eligible_makefun_bounty(bad, now_iso))

    def test_makefun_submission_and_wallet_alerts(self) -> None:
        state: dict[str, Any] = {
            "makefun_subs": {
                "01a2618e-98be-775d-819e-47a44f2bfe0d": {"stage": "scored", "outcome": None, "payout": None},
                "01a261ad-d76c-7016-9b00-bf79a93f1935": {"stage": "scored", "outcome": None, "payout": None},
            },
            "makefun_solana_usdc": 0.0,
        }
        alerts: list[str] = []

        def fake_sub(url: str, headers: Any = None) -> dict[str, Any]:
            if "01a2618e" in url:
                return {"stage": "final", "outcome": {"place": 2, "prizeUsd": 2}, "payout": "pending"}
            return {"stage": "scored", "outcome": None, "payout": None}

        tracked = (
            ("01a2618e-98be-775d-819e-47a44f2bfe0d", "AgentQuest-1Sentence"),
            ("01a261ad-d76c-7016-9b00-bf79a93f1935", "BTC-Ledger-50"),
        )
        with (
            mock.patch.object(watcher_makefun, "MAKEFUN_TRACKED_SUBS", tracked),
            mock.patch.object(watcher_makefun, "read_env_key", return_value="af_mock"),
        ):
            watcher_makefun.check_makefun_submissions(state, alerts, http_fn=fake_sub)
        self.assertEqual(len(alerts), 1)
        self.assertIn("[MAKE.FUN RESULT] AgentQuest-1Sentence", alerts[0])

        alerts.clear()
        fake_sol = {"result": {"value": [{"account": {"data": {"parsed": {"info": {"tokenAmount": {"uiAmount": 14.0}}}}}}]}}
        watcher_makefun.check_makefun_wallet(state, alerts, "EPjFWdd5", http_fn=lambda _u, post_data=None: fake_sol)
        self.assertEqual(len(alerts), 1)
        self.assertIn("[MAKE.FUN SOLANA USDC +] 0.0000 -> 14.0000", alerts[0])

    def test_daily_0900_ict_report_runs_once_per_day_and_funnel_logs(self) -> None:
        from datetime import datetime, timezone
        import funnel_tracker

        with tempfile.TemporaryDirectory() as tmpdir:
            fpath = Path(tmpdir) / "funnel.jsonl"
            funnel_tracker.log_funnel_event("qualified", "superteam", "st-1", "Deep Dive", funnel_path=fpath)
            funnel_tracker.log_funnel_event("submitted", "superteam", "st-1", "Deep Dive", funnel_path=fpath)
            summary = funnel_tracker.summarize_funnel(funnel_path=fpath, days=7)
            self.assertEqual(summary["window"]["qualified"], 1)
            self.assertEqual(summary["window"]["submitted"], 1)

        state = zero_token_watcher._default_state()
        sent: list[str] = []
        fake_tel = {
            "ledger": {"external_usd": 0.0, "kpi_target_usd": 20.0, "verifier_usd": 0.11},
            "snapshot": {"bounty_raw": 12, "bounty_eligible": 2, "bounty_top": "Sample Bounty"},
        }
        morning_utc = datetime(2026, 12, 20, 2, 15, tzinfo=timezone.utc)  # 09:15 ICT
        with (
            mock.patch.object(zero_token_watcher, "run_collector", return_value=fake_tel),
            mock.patch.object(zero_token_watcher, "send_telegram_message", side_effect=lambda m: sent.append(m)),
        ):
            self.assertTrue(zero_token_watcher._maybe_send_daily_0900_ict(state, morning_utc, init_only=False))
            self.assertFalse(zero_token_watcher._maybe_send_daily_0900_ict(state, morning_utc, init_only=False))
        self.assertEqual(len(sent), 1)
        self.assertIn("NeonForge 09:00 ICT (2026-12-20)", sent[0])
        self.assertIn("$0.00 / $20.00", sent[0])


if __name__ == "__main__":
    unittest.main()
