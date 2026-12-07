"""Automated end-to-end tests for NeonForge x402 v2 9-endpoint USDC node & MCP bridge."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "src"))

from analyzer_chain import _solana_rpc, audit_solana_wallet, decode_solana_tx, get_solana_trending, solana_ping
from analyzer_market import compute_crypto_indicators
from analyzer_repo import audit_github_repo
from analyzer_solana import audit_solana_token_risk
from analyzer_web import audit_web_geo, extract_clean_doc
from config import load_config
from server import ROUTE_HANDLERS, X402Server
from ssrf_guard import validate_public_http_url
from x402_protocol import BASE_MAINNET_NETWORK, PayAIFacilitatorClient


class TestNeonForgeX402Node(unittest.TestCase):
    """Verify PayAI live integration, OpenAPI 3.1, HTTP 402 v2 flow, all 9 analyzers, and MCP."""

    def test_payai_facilitator_live_solana_supported(self) -> None:
        cfg = load_config()
        client = PayAIFacilitatorClient(cfg)
        fee_payer = client.get_solana_fee_payer()
        self.assertTrue(len(fee_payer) >= 32, f"Unexpected feePayer: {fee_payer}")

    def test_ssrf_guard_blocks_private_ips(self) -> None:
        for bad in (
            "http://127.0.0.1:8080/admin",
            "http://localhost:8787/health",
            "http://169.254.169.254/latest/meta-data/",
            "file:///etc/passwd",
            "http://10.0.0.1/internal",
        ):
            with self.assertRaises(ValueError, msg=f"Expected ValueError for {bad}"):
                validate_public_http_url(bad)

    def test_server_discovery_openapi_cors_and_402_v2(self) -> None:
        cfg = load_config()
        srv = X402Server(("127.0.0.1", 0), cfg)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            base = srv.base_url
            with urllib.request.urlopen(f"{base}/health", timeout=5) as r:
                health = json.loads(r.read().decode("utf-8"))
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["endpoints"], 9)

            with urllib.request.urlopen(f"{base}/openapi.json", timeout=5) as r:
                spec = json.loads(r.read().decode("utf-8"))
                self.assertEqual(spec["openapi"], "3.1.0")
                self.assertEqual(len(spec["paths"]), 11)
                self.assertEqual(spec["paths"]["/v1/ping"]["get"]["x-payment-info"]["price"]["amount"], "0.001")
                for route in ROUTE_HANDLERS:
                    self.assertIn("get", spec["paths"][route])
                    self.assertIn("post", spec["paths"][route])
                    self.assertEqual(spec["paths"][route]["post"]["x-payment-info"]["price"]["currency"], "USD")

            with urllib.request.urlopen(f"{base}/favicon.svg", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("image/svg+xml", r.headers.get("Content-Type", ""))

            with urllib.request.urlopen(urllib.request.Request(f"{base}/v1/ping", method="OPTIONS"), timeout=5) as r:
                self.assertEqual(r.status, 204)
                self.assertIn("PAYMENT-REQUIRED", r.headers.get("Access-Control-Expose-Headers", ""))

            with urllib.request.urlopen(f"{base}/.well-known/x402", timeout=5) as r:
                catalog = json.loads(r.read().decode("utf-8"))
                self.assertEqual(catalog["x402Version"], 2)
                self.assertEqual(len(catalog["services"]), 9)

            for method, path, body_bytes, expected_amt in (
                ("GET", "/v1/ping", None, "1000"),
                ("GET", "/v1/solana/token-risk", None, "10000"),
                ("POST", "/v1/audit/web-geo", b"", "10000"),
            ):
                req = urllib.request.Request(
                    f"{base}{path}",
                    data=body_bytes,
                    headers={"Content-Type": "application/json"} if body_bytes is not None else {},
                    method=method,
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req, timeout=8)
                err = ctx.exception
                self.assertEqual(err.code, 402)
                pay_hdr = err.headers.get("PAYMENT-REQUIRED")
                self.assertIsNotNone(pay_hdr)
                decoded = json.loads(base64.b64decode(pay_hdr or "").decode("utf-8"))
                self.assertEqual(decoded["x402Version"], 2)
                accept = decoded["accepts"][0]
                self.assertEqual(accept["network"], "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp")
                self.assertEqual(accept["payTo"], "HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz")
                self.assertEqual(accept["amount"], expected_amt)
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=3)

    def test_optional_evm_pay_to_and_network_matching(self) -> None:
        cfg = load_config()
        old_evm = os.environ.get("EVM_PAY_TO")
        os.environ["EVM_PAY_TO"] = "0x1111111111111111111111111111111111111111"
        try:
            client = PayAIFacilitatorClient(cfg)
            accepts = client.build_payment_requirements("/v1/ping", "test", 1000, "https://example.com")
            self.assertEqual(len(accepts), 2)
            base_entry = accepts[1]
            self.assertEqual(base_entry["network"], BASE_MAINNET_NETWORK)
            self.assertEqual(base_entry["extra"]["name"], "USD Coin")
            self.assertEqual(base_entry["extra"]["version"], "2")

            sol_hdr = base64.b64encode(json.dumps({"x402Version": 2, "accepted": {"network": "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp"}}).encode()).decode()
            base_hdr = base64.b64encode(json.dumps({"x402Version": 2, "accepted": {"network": "eip155:8453"}}).encode()).decode()
            self.assertEqual(client.select_matching_requirement(sol_hdr, accepts)["network"], "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp")
            self.assertEqual(client.select_matching_requirement(base_hdr, accepts)["network"], "eip155:8453")
        finally:
            if old_evm is None:
                os.environ.pop("EVM_PAY_TO", None)
            else:
                os.environ["EVM_PAY_TO"] = old_evm

    def test_live_chain_and_market_analyzers(self) -> None:
        ping_res = solana_ping("smoke")
        self.assertTrue(ping_res["pong"])
        self.assertEqual(ping_res["echo"], "smoke")
        self.assertIsNotNone(ping_res["solana_slot"])

        wallet_res = audit_solana_wallet("HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz")
        self.assertEqual(wallet_res["address"], "HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz")
        self.assertIn(wallet_res["activity_tier"], {"DORMANT", "ACTIVE", "POWER_USER"})

        trending_res = get_solana_trending(5)
        self.assertEqual(trending_res["chain"], "solana")
        self.assertGreater(trending_res["count"], 0)

        ind_res = compute_crypto_indicators("SOL", "1h")
        self.assertEqual(ind_res["symbol"], "SOL")
        self.assertIn(ind_res["trend_signal"], {"BULLISH", "BEARISH", "NEUTRAL"})
        self.assertTrue(0 <= ind_res["rsi_14"] <= 100)

        with self.assertRaises(ValueError):
            decode_solana_tx("bad-signature")
        sigs = _solana_rpc("getSignaturesForAddress", ["DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", {"limit": 1}])
        self.assertTrue(sigs and sigs[0].get("signature"))
        tx_res = decode_solana_tx(sigs[0]["signature"])
        self.assertIn(tx_res["status"], {"SUCCESS", "FAILED"})
        self.assertGreater(len(tx_res["programs"]), 0)

    def test_live_web_repo_and_solana_token_analyzers(self) -> None:
        web_res = audit_web_geo("https://x402.org")
        self.assertEqual(web_res["http_status"], 200)
        self.assertIn("geo_seo_score", web_res)

        doc_res = extract_clean_doc("https://x402.org")
        self.assertGreater(doc_res["word_count"], 20)

        repo_res = audit_github_repo("https://github.com/SecureBananaLabs/bug-bounty")
        self.assertIn("star_farming_detected", " ".join(repo_res["risk_flags"]))

        with self.assertRaises(ValueError):
            audit_solana_token_risk("not-a-valid-mint")
        bonk_mint = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
        res = audit_solana_token_risk(bonk_mint)
        self.assertEqual(res["mint"], bonk_mint)
        self.assertIn(res["verdict"], {"SAFE", "CAUTION", "RUG_RISK"})

    def test_mcp_bridge_initialize_and_list_9_tools(self) -> None:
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
        tool_names = [t["name"] for t in lines[1]["result"]["tools"]]
        self.assertEqual(len(tool_names), 9)
        self.assertIn("solana_ping", tool_names)
        self.assertIn("compute_crypto_indicators", tool_names)


if __name__ == "__main__":
    unittest.main()
