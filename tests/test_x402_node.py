"""Automated end-to-end tests for NeonForge x402 v2 12-endpoint USDC node & MCP bridge."""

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
from unittest import mock
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "src"))

from analyzer_bundles import build_solana_token_dossier, build_web_security_geo_dossier
from analyzer_alpha import audit_solana_whales, get_jupiter_quote, get_polymarket_edge
from analyzer_chain import _solana_rpc, audit_solana_wallet, decode_solana_tx, get_solana_trending, solana_ping
from analyzer_market import compute_crypto_indicators
from analyzer_repo import audit_github_repo
from analyzer_solana import audit_solana_token_risk
from analyzer_web import audit_web_geo, extract_clean_doc
from broadcast_alpha import build_alpha_digest
from config import load_config
from server import ROUTE_HANDLERS, X402Server
from ssrf_guard import validate_public_http_url
from x402_protocol import BASE_MAINNET_NETWORK, PayAIFacilitatorClient


class TestNeonForgeX402Node(unittest.TestCase):
    """Verify PayAI live integration, OpenAPI 3.1, HTTP 402 v2 flow, all 12 analyzers, and MCP."""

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
            with mock.patch("server.append_ledger"):
                self._run_server_discovery_checks(srv.base_url)
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=3)

    def _run_server_discovery_checks(self, base: str) -> None:
        if True:
            with urllib.request.urlopen(f"{base}/health", timeout=5) as r:
                health = json.loads(r.read().decode("utf-8"))
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["endpoints"], 20)

            with urllib.request.urlopen(f"{base}/openapi.json", timeout=5) as r:
                spec = json.loads(r.read().decode("utf-8"))
                self.assertEqual(spec["openapi"], "3.1.0")
                self.assertEqual(spec["info"]["contact"]["email"], "linhkinh4@gmail.com")
                self.assertEqual(len(spec["paths"]), 23)
                self.assertEqual(spec["paths"]["/v1/ping"]["get"]["x-payment-info"]["price"]["amount"], "0.001")
                self.assertEqual(spec["paths"]["/v1/defi/protocol-tvl"]["get"]["x-payment-info"]["price"]["amount"], "0.002")
                self.assertEqual(spec["paths"]["/v1/polymarket/edge"]["get"]["x-payment-info"]["price"]["amount"], "0.015")
                self.assertEqual(spec["paths"]["/v1/bundle/solana-token-dossier"]["post"]["x-payment-info"]["price"]["amount"], "0.15")
                self.assertEqual(spec["paths"]["/v1/bundle/web-security-geo-dossier"]["post"]["x-payment-info"]["price"]["amount"], "0.2")
                for route in ROUTE_HANDLERS:
                    self.assertIn("get", spec["paths"][route])
                    self.assertIn("post", spec["paths"][route])
                    self.assertEqual(spec["paths"][route]["post"]["x-payment-info"]["price"]["currency"], "USD")

            with urllib.request.urlopen(f"{base}/favicon.svg", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("image/svg+xml", r.headers.get("Content-Type", ""))

            with urllib.request.urlopen(urllib.request.Request(f"{base}/v1/polymarket/edge", method="OPTIONS"), timeout=5) as r:
                self.assertEqual(r.status, 204)
                self.assertIn("PAYMENT-REQUIRED", r.headers.get("Access-Control-Expose-Headers", ""))

            with urllib.request.urlopen(f"{base}/.well-known/x402", timeout=5) as r:
                catalog = json.loads(r.read().decode("utf-8"))
                self.assertEqual(catalog["x402Version"], 2)
                self.assertEqual(len(catalog["services"]), 20)

            for method, path, body_bytes, expected_amt in (
                ("GET", "/v1/ping", None, "1000"),
                ("GET", "/v1/evm/gas-oracle", None, "1000"),
                ("GET", "/v1/defi/protocol-tvl", None, "2000"),
                ("GET", "/v1/polymarket/edge", None, "15000"),
                ("GET", "/v1/solana/token-risk", None, "10000"),
                ("POST", "/v1/audit/web-geo", b"", "10000"),
                ("POST", "/v1/bundle/solana-token-dossier", b"", "150000"),
                ("POST", "/v1/bundle/web-security-geo-dossier", b"", "200000"),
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

    def test_optional_evm_pay_to_and_network_matching(self) -> None:
        cfg = load_config()
        old_evm = os.environ.get("EVM_PAY_TO")
        os.environ["EVM_PAY_TO"] = "0x1111111111111111111111111111111111111111"
        try:
            client = PayAIFacilitatorClient(cfg)
            accepts = client.build_payment_requirements("/v1/ping", "test", 1000, "https://example.com")
            self.assertEqual(len(accepts), 2)
            base_entry = accepts[0]
            self.assertEqual(base_entry["network"], BASE_MAINNET_NETWORK)
            self.assertEqual(base_entry["extra"]["name"], "USD Coin")
            self.assertEqual(base_entry["extra"]["version"], "2")
            self.assertEqual(accepts[1]["network"], "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp")

            sol_hdr = base64.b64encode(json.dumps({"x402Version": 2, "accepted": {"network": "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp"}}).encode()).decode()
            base_hdr = base64.b64encode(json.dumps({"x402Version": 2, "accepted": {"network": "eip155:8453"}}).encode()).decode()
            self.assertEqual(client.select_matching_requirement(sol_hdr, accepts)["network"], "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp")
            self.assertEqual(client.select_matching_requirement(base_hdr, accepts)["network"], "eip155:8453")
        finally:
            if old_evm is None:
                os.environ.pop("EVM_PAY_TO", None)
            else:
                os.environ["EVM_PAY_TO"] = old_evm

    def test_live_alpha_polymarket_jupiter_and_whales(self) -> None:
        poly_res = get_polymarket_edge(3)
        self.assertEqual(poly_res["source"], "polymarket_gamma_clob")
        self.assertGreater(poly_res["count"], 0)
        self.assertIn("edge_signal", poly_res["markets"][0])

        jup_res = get_jupiter_quote("SOL", "USDC", 1_000_000_000, 50)
        self.assertTrue(int(jup_res["out_amount"]) > 0)
        self.assertGreater(jup_res["hops"], 0)
        self.assertIn(jup_res["impact_verdict"], {"LOW_IMPACT", "MODERATE_IMPACT", "HIGH_SLIPPAGE"})

        whales_res = audit_solana_whales("DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263")
        self.assertIn(whales_res["whale_verdict"], {"WHALE_DOMINATED", "MODERATE_WHALES", "DISTRIBUTED"})
        self.assertGreater(whales_res["top10_pct"], 0)

    def test_live_chain_and_market_analyzers(self) -> None:
        ping_res = solana_ping("smoke")
        self.assertTrue(ping_res["pong"])
        self.assertEqual(ping_res["echo"], "smoke")
        self.assertIsNotNone(ping_res["solana_slot"])

        wallet_res = audit_solana_wallet("HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz")
        self.assertIn(wallet_res["activity_tier"], {"DORMANT", "ACTIVE", "POWER_USER"})

        trending_res = get_solana_trending(5)
        self.assertGreater(trending_res["count"], 0)

        ind_res = compute_crypto_indicators("SOL", "1h")
        self.assertIn(ind_res["trend_signal"], {"BULLISH", "BEARISH", "NEUTRAL"})

        with self.assertRaises(ValueError):
            decode_solana_tx("bad-signature")
        sigs = _solana_rpc("getSignaturesForAddress", ["DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", {"limit": 1}])
        tx_res = decode_solana_tx(sigs[0]["signature"])
        self.assertIn(tx_res["status"], {"SUCCESS", "FAILED"})

    def test_live_web_repo_and_solana_token_analyzers(self) -> None:
        web_res = audit_web_geo("https://x402.org")
        self.assertEqual(web_res["http_status"], 200)
        self.assertGreater(extract_clean_doc("https://x402.org")["word_count"], 20)
        self.assertIn("star_farming_detected", " ".join(audit_github_repo("https://github.com/SecureBananaLabs/bug-bounty")["risk_flags"]))
        bonk_mint = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
        self.assertIn(audit_solana_token_risk(bonk_mint)["verdict"], {"SAFE", "CAUTION", "RUG_RISK"})

    def test_mcp_bridge_initialize_and_list_12_tools(self) -> None:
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
        tool_names = [t["name"] for t in lines[1]["result"]["tools"]]
        self.assertEqual(len(tool_names), 20)
        self.assertIn("audit_ssl_and_headers", tool_names)
        self.assertIn("detect_web_tech_stack", tool_names)
        self.assertIn("inspect_dns_domain", tool_names)
        self.assertIn("get_defi_protocol_tvl", tool_names)
        self.assertIn("get_evm_gas_oracle", tool_names)
        self.assertIn("get_polymarket_edge", tool_names)
        self.assertIn("get_jupiter_quote", tool_names)
        self.assertIn("audit_solana_whales", tool_names)
        self.assertIn("get_solana_token_dossier", tool_names)
        self.assertIn("get_web_security_geo_dossier", tool_names)

    def test_a2a_remote_mcp_terminal_and_telegram_webhook(self) -> None:
        cfg = load_config()
        srv = X402Server(("127.0.0.1", 0), cfg)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            with mock.patch("server.append_ledger"), mock.patch("a2a_mcp_http.append_ledger"):
                self._run_a2a_remote_mcp_checks(srv.base_url)
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=3)

    def _run_a2a_remote_mcp_checks(self, base: str) -> None:
        if True:
            with urllib.request.urlopen(f"{base}/.well-known/agent.json", timeout=5) as r:
                card = json.loads(r.read().decode("utf-8"))
                self.assertEqual(card["schemaVersion"], "1.0")
                self.assertEqual(len(card["skills"]), 20)

            with urllib.request.urlopen(f"{base}/", timeout=5) as r:
                html_body = r.read().decode("utf-8")
                self.assertIn("NeonForge Alpha Terminal", html_body)

            for method_name, check_fn in (
                ("initialize", lambda d: self.assertEqual(d["result"]["serverInfo"]["name"], "neonforge-x402-mcp")),
                ("tools/list", lambda d: self.assertEqual(len(d["result"]["tools"]), 20)),
            ):
                req = urllib.request.Request(
                    f"{base}/mcp",
                    data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method_name, "params": {}}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    check_fn(json.loads(r.read().decode("utf-8")))

            paid_req = urllib.request.Request(
                f"{base}/mcp",
                data=json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "solana_ping", "arguments": {}}}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(paid_req, timeout=8)
            self.assertEqual(ctx.exception.code, 402)
            self.assertIsNotNone(ctx.exception.headers.get("PAYMENT-REQUIRED"))

            tg_req = urllib.request.Request(
                f"{base}/webhook/telegram",
                data=json.dumps({"message": {"chat": {"id": 123}, "text": "/rug DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"}}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(tg_req, timeout=15) as r:
                tg_res = json.loads(r.read().decode("utf-8"))
                self.assertTrue(tg_res["ok"])
                self.assertIn("Verdict:", tg_res["reply_preview"])
                self.assertIn("jup.ag/swap", tg_res["buttons"][0][0]["url"])

            with urllib.request.urlopen(f"{base}/api/preview/radar", timeout=15) as r:
                radar = json.loads(r.read().decode("utf-8"))
                self.assertIn("polymarket", radar)
                self.assertIn("trending", radar)

            with urllib.request.urlopen(
                f"{base}/v1/preview/solana-token-dossier?mint=So11111111111111111111111111111111111111112",
                timeout=20,
            ) as r:
                preview = json.loads(r.read().decode("utf-8"))
                self.assertTrue(preview["preview_only"])
                self.assertEqual(preview["full_dossier_x402"], "/v1/bundle/solana-token-dossier")
                self.assertEqual(preview["price_usdc"], "0.15")

    def test_broadcast_alpha_digest_dry_run(self) -> None:
        text, buttons = build_alpha_digest()
        self.assertIn("NeonForge 4h Alpha Radar", text)
        self.assertTrue(buttons and "jup.ag/swap" in buttons[0][1]["url"])

    def test_bundle_analyzers_combine_signals(self) -> None:
        with (
            mock.patch("analyzer_bundles.audit_solana_token_risk", return_value={"mint": "M1", "symbol": "TOK", "verdict": "SAFE", "safety_score": 90, "agent_action_hint": "ALLOW_SWAP"}),
            mock.patch("analyzer_bundles.audit_solana_whales", return_value={"top10_pct": 25.0, "whale_verdict": "DISTRIBUTED"}),
            mock.patch("analyzer_bundles.get_jupiter_quote", return_value={"out_amount": "12345", "impact_verdict": "LOW_IMPACT"}),
        ):
            tok = build_solana_token_dossier("M1")
            self.assertEqual(tok["bundle_price_usdc"], "0.15")
            self.assertEqual(tok["symbol"], "TOK")
            self.assertEqual(tok["whale_concentration"]["whale_verdict"], "DISTRIBUTED")
            self.assertEqual(tok["jupiter_exit_quote"]["out_amount"], "12345")

        with (
            mock.patch("analyzer_bundles.audit_ssl_and_headers", return_value={"security_score": 88, "grade": "A"}),
            mock.patch("analyzer_bundles.detect_web_tech_stack", return_value={"detected_technologies": ["Cloudflare"]}),
            mock.patch("analyzer_bundles.inspect_dns_domain", return_value={"email_security": {"has_spf": True, "has_dmarc": True}}),
            mock.patch("analyzer_bundles.audit_web_geo", return_value={"geo_seo_score": 82}),
        ):
            web = build_web_security_geo_dossier("example.com")
            self.assertEqual(web["bundle_price_usdc"], "0.20")
            self.assertEqual(web["target_url"], "https://example.com")
            self.assertEqual(web["security_grade"], "A")
            self.assertEqual(web["geo_seo_score"], 82)


if __name__ == "__main__":
    unittest.main()
