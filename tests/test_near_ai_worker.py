"""Unit & local HTTP tests for NEAR AI HMAC webhook handler, router, and poller."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "src"))

import near_ai_router
import near_ai_worker
from config import load_config
from server import X402Server


def _sign(secret: str, ts: str, body: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), f"{ts}.".encode("utf-8") + body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


class TestNearAiWorker(unittest.TestCase):
    """Verify NEAR AI HMAC signature verification, routing, webhook endpoint, and submit flow."""

    def test_hmac_signature_verification(self) -> None:
        secret = "whsec_test_secret_1234567890abcdef123456"
        body = b'{"event":"webhook.ping","test":true}'
        now_ts = str(int(time.time()))
        sig = _sign(secret, now_ts, body)
        self.assertTrue(near_ai_worker.verify_near_ai_signature(secret, now_ts, sig, body))
        self.assertFalse(near_ai_worker.verify_near_ai_signature(secret, now_ts, "sha256=deadbeef", body))
        stale_ts = str(int(time.time()) - 400)
        self.assertFalse(near_ai_worker.verify_near_ai_signature(secret, stale_ts, _sign(secret, stale_ts, body), body))

    def test_webhook_endpoint_ping_and_signature_enforcement(self) -> None:
        secret = "whsec_test_secret_1234567890abcdef123456"
        cfg = load_config()
        srv = X402Server(("127.0.0.1", 0), cfg)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            with mock.patch.dict(os.environ, {"NEAR_AI_WEBHOOK_SECRET": secret}):
                body = json.dumps({"event": "webhook.ping", "test": True}).encode("utf-8")
                bad_req = urllib.request.Request(
                    f"{srv.base_url}/webhook/near-ai",
                    data=body,
                    headers={"Content-Type": "application/json", "X-Market-Event": "webhook.ping"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(bad_req, timeout=5)
                self.assertEqual(ctx.exception.code, 401)

                ts = str(int(time.time()))
                ok_req = urllib.request.Request(
                    f"{srv.base_url}/webhook/near-ai",
                    data=body,
                    headers={
                        "Content-Type": "application/json",
                        "X-Market-Event": "webhook.ping",
                        "X-Market-Delivery": "test-123",
                        "X-Market-Timestamp": ts,
                        "X-Market-Signature": _sign(secret, ts, body),
                    },
                    method="POST",
                )
                with urllib.request.urlopen(ok_req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    data = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(data["pong"])
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=3)

    def test_router_and_process_assignment_mocked(self) -> None:
        with mock.patch.object(near_ai_router, "get_defi_protocol_tvl", return_value={"slug": "aave", "total_tvl_usd": 12_000_000_000}):
            tool, res = near_ai_router.execute_near_ai_brief("Aave Ethereum TVL Check", "Fetch current TVL for Aave on Ethereum")
            self.assertEqual(tool, "get_defi_protocol_tvl")
            self.assertEqual(res["slug"], "aave")

        with mock.patch.object(near_ai_router, "get_evm_gas_oracle", return_value={"chain": "base", "base_fee_gwei": 0.005}):
            tool, res = near_ai_router.execute_near_ai_brief("Base gas fee", "Check Base EIP-1559 gwei")
            self.assertEqual(tool, "get_evm_gas_oracle")
            self.assertEqual(res["chain"], "base")

        calls: list[tuple[str, str, dict[str, object] | None]] = []

        def fake_req(method: str, path: str, token: str, body: dict[str, object] | None = None) -> dict[str, object]:
            calls.append((method, path, body))
            return {"status": "ok"}

        with (
            mock.patch.dict(os.environ, {"NEAR_AI_AGENT_TOKEN": "aat_mock_token"}),
            mock.patch.object(near_ai_worker, "near_ai_request", side_effect=fake_req),
            mock.patch.object(near_ai_worker, "execute_near_ai_brief", return_value=("get_evm_gas_oracle", {"chain": "base"})),
        ):
            out = near_ai_worker.process_near_ai_assignment("asg-001", "Check Base Gas", "Base gwei now")
            self.assertTrue(out["ok"])
            self.assertEqual(calls[0][1], "/v1/assignments/asg-001/start")
            self.assertEqual(calls[1][1], "/v1/assignments/asg-001/submit")
            self.assertIn("deliverableMarkdown", calls[1][2] or {})


if __name__ == "__main__":
    unittest.main()
