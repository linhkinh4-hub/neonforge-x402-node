"""Automated end-to-end tests for NeonForge x402 Solana USDC node and MCP bridge."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "src"))

from analyzer_repo import audit_github_repo
from analyzer_solana import audit_solana_token_risk
from analyzer_web import audit_web_geo, extract_clean_doc
from config import load_config
from server import X402Server
from ssrf_guard import validate_public_http_url
from x402_protocol import PayAIFacilitatorClient


class TestNeonForgeX402Node(unittest.TestCase):
    """Verify PayAI live integration, SSRF protection, HTTP 402 flow, analyzers, and MCP."""

    def test_payai_facilitator_live_solana_supported(self) -> None:
        cfg = load_config()
        client = PayAIFacilitatorClient(cfg)
        fee_payer = client.get_solana_fee_payer()
        self.assertTrue(len(fee_payer) >= 32, f"Unexpected feePayer: {fee_payer}")

    def test_ssrf_guard_blocks_private_ips(self) -> None:
        bad_urls = [
            "http://127.0.0.1:8080/admin",
            "http://localhost:8787/health",
            "http://169.254.169.254/latest/meta-data/",
            "file:///etc/passwd",
            "http://10.0.0.1/internal",
        ]
        for bad in bad_urls:
            with self.assertRaises(ValueError, msg=f"Expected ValueError for {bad}"):
                validate_public_http_url(bad)

    def test_server_discovery_and_402_challenge(self) -> None:
        cfg = load_config()
        srv = X402Server(("127.0.0.1", 0), cfg)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            base = srv.base_url
            with urllib.request.urlopen(f"{base}/health", timeout=5) as r:
                health = json.loads(r.read().decode("utf-8"))
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["solana_pay_to"], "HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz")

            with urllib.request.urlopen(f"{base}/.well-known/x402", timeout=5) as r:
                catalog = json.loads(r.read().decode("utf-8"))
                self.assertEqual(len(catalog["services"]), 4)

            with urllib.request.urlopen(f"{base}/llms.txt", timeout=5) as r:
                llms_txt = r.read().decode("utf-8")
                self.assertIn("HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz", llms_txt)

            req = urllib.request.Request(
                f"{base}/v1/audit/web-geo",
                data=json.dumps({"url": "https://x402.org"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=8)
            err = ctx.exception
            self.assertEqual(err.code, 402)
            pay_hdr = err.headers.get("PAYMENT-REQUIRED")
            self.assertIsNotNone(pay_hdr)
            decoded = json.loads(base64.b64decode(pay_hdr or "").decode("utf-8"))
            accept = decoded["accepts"][0]
            self.assertEqual(accept["network"], "solana")
            self.assertEqual(accept["payTo"], "HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz")
            self.assertEqual(accept["asset"], "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v")
            self.assertEqual(accept["maxAmountRequired"], "20000")
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=3)

    def test_live_analyzers_real_targets(self) -> None:
        web_res = audit_web_geo("https://x402.org")
        self.assertEqual(web_res["http_status"], 200)
        self.assertIn("geo_seo_score", web_res)

        doc_res = extract_clean_doc("https://x402.org")
        self.assertGreater(doc_res["word_count"], 20)
        self.assertTrue(len(doc_res["markdown"]) > 50)

        repo_res = audit_github_repo("https://github.com/SecureBananaLabs/bug-bounty")
        self.assertEqual(repo_res["repo"], "SecureBananaLabs/bug-bounty")
        flags_joined = " ".join(repo_res["risk_flags"])
        self.assertIn("star_farming_detected", flags_joined)

    def test_mcp_bridge_initialize_and_list_tools(self) -> None:
        rpc_input = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}),
        ]) + "\n"
        proc = subprocess.run(
            [sys.executable, str(LAB_ROOT / "src/mcp_bridge.py")],
            input=rpc_input,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "neonforge-x402-mcp")
        tool_names = [t["name"] for t in lines[1]["result"]["tools"]]
        self.assertEqual(tool_names, ["audit_web_geo", "audit_github_repo", "extract_clean_doc", "audit_solana_token_risk"])

    def test_live_solana_token_risk_bonk(self) -> None:
        with self.assertRaises(ValueError):
            audit_solana_token_risk("not-a-valid-mint")
        bonk_mint = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
        res = audit_solana_token_risk(bonk_mint)
        self.assertEqual(res["mint"], bonk_mint)
        self.assertIn(res["verdict"], {"SAFE", "CAUTION", "RUG_RISK"})
        self.assertIn(res["agent_action_hint"], {"ALLOW_SWAP", "REDUCE_SIZE", "BLOCK_SWAP"})
        self.assertGreater(res["market"]["total_liquidity_usd"], 0)
        self.assertTrue(0 <= res["safety_score"] <= 100)


if __name__ == "__main__":
    unittest.main()
