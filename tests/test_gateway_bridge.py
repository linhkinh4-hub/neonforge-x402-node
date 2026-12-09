"""Unit and integration tests for RapidAPI/Zyla gateway bridge and OpenAPI 3.0.3 export."""

from __future__ import annotations

import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "src"))

import gateway_bridge  # noqa: E402
import server  # noqa: E402
from config import load_config  # noqa: E402


class TestGatewayBridge(unittest.TestCase):
    """Verify proxy-secret validation, OpenAPI 3.0.3 bundles, and live X402Server dispatch."""

    def test_authorize_gateway_variants(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(gateway_bridge.authorize_gateway({"X-RapidAPI-Proxy-Secret": ""}))
            self.assertIsNone(gateway_bridge.authorize_gateway({"X-RapidAPI-Proxy-Secret": "abc"}))
        env = {"RAPIDAPI_PROXY_SECRET": "sec_one, sec_two", "ZYLA_PROXY_SECRET": "zyla_key"}
        with mock.patch.dict(os.environ, env, clear=False):
            self.assertIsNone(gateway_bridge.authorize_gateway({"X-RapidAPI-Proxy-Secret": "wrong"}))
            self.assertEqual(gateway_bridge.authorize_gateway({"x-rapidapi-proxy-secret": "sec_two"}), "rapidapi")
            self.assertEqual(gateway_bridge.authorize_gateway({"X-Zyla-Proxy-Secret": "zyla_key"}), "zyla")
            self.assertEqual(gateway_bridge.authorize_gateway({"X-NeonForge-Gateway-Secret": "zyla_key"}), "zyla")
            self.assertIsNone(gateway_bridge.authorize_gateway({"X-RapidAPI-Proxy-Secret": "   "}))

    def test_build_gateway_openapi_30_bundles(self) -> None:
        cfg = load_config()
        base = "https://neonforge-x402-node.onrender.com"
        for bundle, expected_count in [("solana-defi", 10), ("brand-web", 4), ("domain-security", 3), ("all", 18)]:
            doc = gateway_bridge.build_gateway_openapi_30(cfg, base, bundle)
            self.assertEqual(doc["openapi"], "3.0.3")
            self.assertEqual(len(doc["paths"]), expected_count)
            dumped = json.dumps(doc)
            self.assertNotIn("x-payment-info", dumped)
            self.assertNotIn('"402"', dumped)
        zyla_doc = gateway_bridge.build_gateway_openapi_30(cfg, base, "domain-security", zyla_clean=True)
        self.assertNotIn("contact", zyla_doc["info"])
        self.assertEqual(len(zyla_doc["paths"]), 3)

    def test_live_ephemeral_server_gateway_and_x402(self) -> None:
        cfg = load_config()
        srv = server.X402Server(("127.0.0.1", 0), cfg)
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        fake_ping = lambda body: {"pong": True, "echo": body.get("echo", ""), "solana_slot": 123}
        try:
            with (
                mock.patch.dict(os.environ, {"RAPIDAPI_PROXY_SECRET": "rapid_test_123"}, clear=False),
                mock.patch.dict(server.ROUTE_HANDLERS, {"/v1/ping": fake_ping}),
                mock.patch.object(gateway_bridge, "append_ledger"),
                mock.patch.object(server, "append_ledger"),
            ):
                with self.assertRaises(urllib.error.HTTPError) as ctx_unauth:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/ping?echo=hi", timeout=5)
                self.assertEqual(ctx_unauth.exception.code, 402)

                bad_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/v1/ping?echo=hi",
                    headers={"X-RapidAPI-Proxy-Secret": "bad_secret"},
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_bad:
                    urllib.request.urlopen(bad_req, timeout=5)
                self.assertEqual(ctx_bad.exception.code, 402)

                ok_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/v1/ping?echo=neon",
                    headers={"X-RapidAPI-Proxy-Secret": "rapid_test_123", "X-RapidAPI-User": "alice"},
                )
                with urllib.request.urlopen(ok_req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(body["gateway"], "rapidapi")
                self.assertEqual(body["data"]["echo"], "neon")

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/rapidapi-openapi.json?bundle=solana-defi", timeout=5) as spec_resp:
                    self.assertEqual(spec_resp.status, 200)
                    spec_doc = json.loads(spec_resp.read().decode("utf-8"))
                self.assertEqual(spec_doc["openapi"], "3.0.3")
                self.assertEqual(len(spec_doc["paths"]), 10)
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
