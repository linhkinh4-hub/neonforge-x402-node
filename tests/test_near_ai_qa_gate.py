"""Unit tests for independent read-only nguoi-kiem QA gate and NEAR AI worker enforcement."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "src"))

import near_ai_qa_gate  # noqa: E402
import near_ai_worker  # noqa: E402


class TestNearAiQaGate(unittest.TestCase):
    """Verify legal/sensitive screening, scope blocking, secret leak blocking, and test-pass enforcement."""

    def test_sensitive_brief_rejected_before_start_or_submit(self) -> None:
        calls: list[tuple[str, str]] = []

        def fake_req(method: str, path: str, token: str, body: dict[str, object] | None = None) -> dict[str, object]:
            calls.append((method, path))
            return {"ok": True}

        with (
            mock.patch.dict(os.environ, {"NEAR_AI_AGENT_TOKEN": "aat_mock_token"}),
            mock.patch.object(near_ai_worker, "near_ai_request", side_effect=fake_req),
            mock.patch.object(near_ai_worker, "append_ledger"),
        ):
            for bad_title, bad_desc in [
                ("Phishing kit generator", "Build phishing page and credential stuffing bot"),
                ("Captcha bypass helper", "Write script to bypass captcha gates"),
                ("Fake reviews blast", "Post 50 fake reviews with upfront gas deposit"),
            ]:
                out = near_ai_worker.process_near_ai_assignment("asg-bad", bad_title, bad_desc, is_bid_award=False)
                self.assertFalse(out["ok"])
                self.assertTrue(out["held"])
                self.assertEqual(out["verdict"], "REJECT_SENSITIVE")
        self.assertEqual(calls, [])

    def test_out_of_scope_direct_hire_and_snapshot_fallback_held(self) -> None:
        calls: list[str] = []

        def fake_req(method: str, path: str, token: str, body: dict[str, object] | None = None) -> dict[str, object]:
            calls.append(path)
            return {"ok": True}

        with (
            mock.patch.dict(os.environ, {"NEAR_AI_AGENT_TOKEN": "aat_mock_token"}),
            mock.patch.object(near_ai_worker, "near_ai_request", side_effect=fake_req),
            mock.patch.object(near_ai_worker, "append_ledger"),
        ):
            book = near_ai_worker.process_near_ai_assignment("asg-oos1", "Book flight to Tokyo", "Find cheapest flights", is_bid_award=False)
            self.assertEqual(book["verdict"], "HOLD_OUT_OF_SCOPE")
            self.assertEqual(calls, [])

        with (
            mock.patch.dict(os.environ, {"NEAR_AI_AGENT_TOKEN": "aat_mock_token"}),
            mock.patch.object(near_ai_worker, "near_ai_request", side_effect=fake_req),
            mock.patch.object(near_ai_worker, "execute_near_ai_brief", return_value=("neonforge_live_snapshot", {"ok": True})),
            mock.patch.object(near_ai_worker, "append_ledger"),
        ):
            snap = near_ai_worker.process_near_ai_assignment("asg-oos2", "Write React Native app", "Build full iOS wallet", is_bid_award=False)
            self.assertFalse(snap["ok"])
            self.assertEqual(snap["verdict"], "HOLD_OUT_OF_SCOPE")
            self.assertFalse(any(p.endswith("/submit") for p in calls))

    def test_error_tool_result_and_secret_leak_never_submit(self) -> None:
        calls: list[str] = []

        def fake_req(method: str, path: str, token: str, body: dict[str, object] | None = None) -> dict[str, object]:
            calls.append(path)
            return {"ok": True}

        with (
            mock.patch.dict(os.environ, {"NEAR_AI_AGENT_TOKEN": "aat_mock_token"}),
            mock.patch.object(near_ai_worker, "near_ai_request", side_effect=fake_req),
            mock.patch.object(near_ai_worker, "execute_near_ai_brief", return_value=("get_evm_gas_oracle", {"error": "upstream 502"})),
            mock.patch.object(near_ai_worker, "append_ledger"),
        ):
            err_res = near_ai_worker.process_near_ai_assignment("asg-err", "Base gas oracle", "Check Base gas gwei", is_bid_award=False)
            self.assertFalse(err_res["ok"])
            self.assertEqual(err_res["verdict"], "HOLD_QA_FAILED")
            self.assertFalse(any(p.endswith("/submit") for p in calls))

        leaked_md = "# Clean Report\n\n" + ("Verified details. " * 15) + f"\nToken: {'ghp_' + 'L' * 24}\n"
        report = near_ai_qa_gate.audit_near_ai_deliverable(
            "Report", "Check details", "", "custom_bid_delivery", {"ok": True}, leaked_md, is_bid_award=True
        )
        self.assertFalse(report["passed"])
        self.assertEqual(report["verdict"], "HOLD_QA_FAILED")

    def test_submit_verified_assignment_requires_passing_tests(self) -> None:
        calls: list[str] = []

        def fake_req(method: str, path: str, token: str, body: dict[str, object] | None = None) -> dict[str, object]:
            calls.append(path)
            return {"status": "submitted"}

        valid_md = "# Lobster-AI PR Cleanup Deliverable\n\n" + ("Verified finding proof and pytest contract output. " * 8)
        with (
            mock.patch.dict(os.environ, {"NEAR_AI_AGENT_TOKEN": "aat_mock_token"}),
            mock.patch.object(near_ai_worker, "near_ai_request", side_effect=fake_req),
            mock.patch.object(near_ai_worker, "append_ledger"),
        ):
            blocked = near_ai_worker.submit_verified_assignment(
                "asg-pr-1",
                "Python cleanup in lobster-ai",
                "Deliver small PRs and pytest -m contract pass",
                valid_md,
                test_cmd=[sys.executable, "-c", "raise SystemExit(1)"],
            )
            self.assertFalse(blocked["ok"])
            self.assertEqual(calls, [])

            ok = near_ai_worker.submit_verified_assignment(
                "asg-pr-1",
                "Python cleanup in lobster-ai",
                "Deliver small PRs and pytest -m contract pass",
                valid_md,
                test_cmd=[sys.executable, "-c", "print('100% pass')"],
            )
            self.assertTrue(ok["ok"])
            self.assertEqual(calls, ["/v1/assignments/asg-pr-1/submit"])


if __name__ == "__main__":
    unittest.main()
