"""Unit tests for v5.1 hardening: desk/v1 EV, bounded_ordered, Render debounce, Cascade & QA."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "scripts"))
sys.path.insert(0, str(LAB_ROOT / "services"))

import cascade_wakeup  # noqa: E402
import makefun_ev  # noqa: E402
import order_cli  # noqa: E402
import watcher_helpers  # noqa: E402
import watcher_makefun  # noqa: E402
import zero_token_watcher  # noqa: E402


class TestV51Hardening(unittest.TestCase):
    NOW_ISO = "2026-12-20T03:00:00Z"

    def test_desk_campaign_uses_contributors_not_join_entries(self) -> None:
        item = {
            "slug": "desk-spec-rego-20261218",
            "title": "Rego in JS",
            "category": "Code",
            "harnessKind": "desk/v1",
            "status": "open",
            "entryFeeUsd": None,
            "potUsd": "250.00",
            "paidPlaces": 50,
            "submissionCount": 10818,
            "deadline": "2026-12-25T12:00:00Z",
        }
        desk_map = {
            "desk-spec-rego-20261218": {
                "slug": "spec-rego",
                "contributors": 19,
                "settled": 27,
                "repo_url": "https://github.com/makedotfun/spec-rego",
                "units_mode": "open",
            }
        }
        ev = makefun_ev.evaluate_makefun_bounty(item, self.NOW_ISO, desk_map=desk_map)
        self.assertTrue(ev["eligible"])
        self.assertEqual(ev["domain_kind"], "desk_campaign")
        self.assertEqual(ev["desk_contributors"], 19)
        self.assertIn("desk(contrib=19)", makefun_ev.format_ev_alert(ev, prefix="MAKE.FUN DESK"))

    def test_bounded_ordered_and_action_queue(self) -> None:
        kept = watcher_helpers.bounded_ordered(["a", "b", "c"], ["b", "d", "e"], cap=3)
        self.assertEqual(kept, ["c", "d", "e"])
        with tempfile.TemporaryDirectory() as td:
            qp = Path(td) / "action_queue.json"
            added = watcher_helpers.append_action_queue(
                qp,
                ["[NEAR AI AWARD] 10 USDC", "[MAKE.FUN DESK] EV=$2.50", "[ALERT] Noise"],
                self.NOW_ISO,
            )
            self.assertEqual(added, 2)
            rows = json.loads(qp.read_text(encoding="utf-8"))
            self.assertEqual(rows[0]["tier"], "money")
            self.assertEqual(rows[1]["tier"], "discovery")
            self.assertEqual(watcher_helpers.append_action_queue(qp, ["[NEAR AI AWARD] 10 USDC"], self.NOW_ISO), 0)

    def test_render_debounce_requires_two_failures(self) -> None:
        state = zero_token_watcher._default_state()
        state["base_usdc"] = 0.117
        alerts: list[str] = []
        calls = {"n": 0}

        def fake_http(url: str, post_data: object = None) -> dict[str, object]:
            if "base-rpc" in url:
                return {"result": hex(117000)}
            if "solana" in url:
                return {"result": {"value": []}}
            calls["n"] += 1
            if calls["n"] in (1, 2):
                raise OSError("transient")
            return {"status": "ok"}

        with mock.patch.object(zero_token_watcher, "http_json", side_effect=fake_http):
            zero_token_watcher._check_balances_and_health(state, alerts)
            self.assertEqual(alerts, [])
            self.assertEqual(state["render_fail_streak"], 1)
            zero_token_watcher._check_balances_and_health(state, alerts)
            self.assertEqual(len(alerts), 1)
            self.assertIn("DOWN", alerts[0])
            zero_token_watcher._check_balances_and_health(state, alerts)
            self.assertEqual(len(alerts), 2)
            self.assertIn("RECOVERED", alerts[1])
            self.assertEqual(state["render_fail_streak"], 0)

    def test_superteam_filters_region_and_x_thread(self) -> None:
        rows = [
            {"slug": "ukr-only", "title": "Deep Dive", "rewardAmount": 800, "token": "USDG", "region": "UKRAINE", "deadline": "2026-12-25T00:00:00Z"},
            {"slug": "x-thread", "title": "Write a Twitter thread on LP", "rewardAmount": 300, "token": "USDC", "region": "GLOBAL", "deadline": "2026-12-25T00:00:00Z"},
            {"slug": "global-ok", "title": "Build Solana Indexer", "rewardAmount": 500, "token": "USDC", "region": "GLOBAL", "_count": {"Submission": 5}, "deadline": "2026-12-25T00:00:00Z"},
        ]
        state: dict[str, list[str]] = {}
        alerts: list[str] = []
        watcher_makefun.check_superteam_bounties(state, alerts, self.NOW_ISO, http_fn=lambda _u: rows)
        self.assertEqual(len(alerts), 1)
        self.assertIn("global-ok", alerts[0])

    def test_cascade_wakeup_guards_and_triage(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            qp = Path(td) / "action_queue.json"
            qp.write_text(json.dumps([{"ts": self.NOW_ISO, "tier": "discovery", "alert": "[MAKE.FUN DESK] Spec Rego", "status": "pending"}]), encoding="utf-8")

            def low_quota_run(*_a: object, **_kw: object) -> SimpleNamespace:
                return SimpleNamespace(returncode=0, stdout="Gemini Models\tWeekly Limit Remaining\t10%\nGemini Models\tFive Hour Limit Remaining\t90%\n", stderr="")

            res_guard = cascade_wakeup.process_action_queue(qp, run_fn=low_quota_run, ram_level="low")
            self.assertEqual(res_guard["status"], "deferred_guard")

            def ok_run(cmd: list[str], **_kw: object) -> SimpleNamespace:
                if "usage" in cmd:
                    return SimpleNamespace(returncode=0, stdout="Gemini Models\tWeekly Limit Remaining\t80%\nGemini Models\tFive Hour Limit Remaining\t90%\n", stderr="")
                return SimpleNamespace(returncode=0, stdout='{"verdict":"GO","win_prob_est":0.45,"reason":"active desk"}', stderr="")

            notified: list[str] = []
            res_ok = cascade_wakeup.process_action_queue(qp, run_fn=ok_run, notify_fn=notified.append, ram_level="low")
            self.assertEqual(res_ok["status"], "ok")
            self.assertEqual(res_ok["results"][0]["status"], "awaiting_user_go")
            self.assertEqual(len(notified), 1)

    def test_ebur128_lufs_parser(self) -> None:
        sample = "Summary:\n\n  Integrated loudness:\n    I:         -16.6 LUFS\n    Threshold: -26.7 LUFS\n"
        self.assertAlmostEqual(order_cli.parse_ebur128_lufs(sample) or 0.0, -16.6, places=1)


if __name__ == "__main__":
    unittest.main()
