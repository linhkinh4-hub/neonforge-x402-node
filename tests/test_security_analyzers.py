"""Unit tests for SSL/headers, web tech-stack, and DNS/RDAP security analyzers."""

from __future__ import annotations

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

import analyzer_security  # noqa: E402
import gateway_bridge  # noqa: E402
import server  # noqa: E402
from config import load_config  # noqa: E402


class TestSecurityAnalyzers(unittest.TestCase):
    """Verify SSRF safety, analyzer outputs, and gateway HTTP 200 vs 402 dispatch."""

    def test_ssrf_blocks_internal_targets(self) -> None:
        for bad in ("http://127.0.0.1", "localhost", "http://169.254.169.254/latest", "internal.local"):
            with self.assertRaises(ValueError):
                analyzer_security.audit_ssl_and_headers(bad)
            with self.assertRaises(ValueError):
                analyzer_security.detect_web_tech_stack(bad)
            with self.assertRaises(ValueError):
                analyzer_security.inspect_dns_domain(bad)

    def test_audit_ssl_and_headers_mocked(self) -> None:
        hdrs = {
            "strict-transport-security": "max-age=31536000",
            "content-security-policy": "default-src 'self'",
            "x-frame-options": "DENY",
            "x-content-type-options": "nosniff",
            "referrer-policy": "no-referrer",
        }
        tls_stub = {
            "tls_ok": True,
            "tls_version": "TLSv1.3",
            "common_name": "example.com",
            "issuer": "DigiCert",
            "not_before": "Jan  1 00:00:00 2026 GMT",
            "not_after": "Jan  1 00:00:00 2027 GMT",
            "days_until_expiry": 120,
            "san_count": 2,
            "san_preview": ["example.com", "www.example.com"],
        }
        with (
            mock.patch.object(analyzer_security, "validate_public_http_url", return_value="https://example.com"),
            mock.patch.object(analyzer_security, "_read_tls_cert", return_value=tls_stub),
            mock.patch.object(analyzer_security, "_fetch_url", return_value=(200, hdrs, "https://example.com", "<html></html>")),
        ):
            res = analyzer_security.audit_ssl_and_headers("example.com")
        self.assertEqual(res["host"], "example.com")
        self.assertEqual(res["security_score"], 76)
        self.assertEqual(res["grade"], "B")
        self.assertIn("permissions-policy", res["missing_headers"])

    def test_detect_web_tech_stack_and_dns_intel_mocked(self) -> None:
        html = '<html><head><script id="__NEXT_DATA__"></script><script src="https://plausible.io/js/script.js"></script></head></html>'
        hdrs = {"cf-ray": "abc", "server": "cloudflare"}
        with (
            mock.patch.object(analyzer_security, "validate_public_http_url", return_value="https://example.com"),
            mock.patch.object(analyzer_security, "_fetch_url", return_value=(200, hdrs, "https://example.com", html)),
            mock.patch.object(analyzer_security, "_probe_crawl_files", return_value={"robots_txt": True, "sitemap_xml": True, "llms_txt": False}),
        ):
            stack = analyzer_security.detect_web_tech_stack("example.com")
        self.assertIn("Cloudflare", stack["cdn_hosting"])
        self.assertIn("Next.js", stack["frameworks_cms"])
        self.assertIn("Plausible", stack["analytics"])

        doh_map = {
            ("example.com", "A"): ["93.184.216.34"],
            ("example.com", "AAAA"): [],
            ("example.com", "MX"): ["10 aspmx.l.google.com."],
            ("example.com", "NS"): ["ns1.example.com."],
            ("example.com", "TXT"): ["v=spf1 include:_spf.google.com ~all"],
            ("_dmarc.example.com", "TXT"): ["v=DMARC1; p=reject;"],
        }
        with (
            mock.patch.object(analyzer_security, "validate_public_http_url", return_value="https://example.com"),
            mock.patch.object(analyzer_security, "_query_doh", side_effect=lambda d, t: doh_map.get((d, t), [])),
            mock.patch.object(analyzer_security, "_fetch_rdap_meta", return_value={"available": True, "registrar": "TestReg"}),
        ):
            dns = analyzer_security.inspect_dns_domain("https://example.com/about")
        self.assertEqual(dns["domain"], "example.com")
        self.assertTrue(dns["email_security"]["has_spf"])
        self.assertTrue(dns["email_security"]["has_dmarc"])
        self.assertEqual(dns["email_security"]["dmarc_policy"], "reject")
        self.assertEqual(dns["email_security"]["email_provider"], "Google Workspace")

    def test_ephemeral_server_new_routes_402_and_gateway_200(self) -> None:
        cfg = load_config()
        srv = server.X402Server(("127.0.0.1", 0), cfg)
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            with (
                mock.patch.dict(os.environ, {"ZYLA_PROXY_SECRET": "zyla_sec_ok"}, clear=False),
                mock.patch.dict(server.ROUTE_HANDLERS, {"/v1/dns/domain-intel": lambda b: {"domain": b.get("domain"), "ok": True}}),
                mock.patch.object(gateway_bridge, "append_ledger"),
                mock.patch.object(server, "append_ledger"),
            ):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/dns/domain-intel?domain=example.com", timeout=5)
                self.assertEqual(ctx.exception.code, 402)

                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/v1/dns/domain-intel?domain=example.com",
                    headers={"X-Zyla-Proxy-Secret": "zyla_sec_ok"},
                )
                with urllib.request.urlopen(req, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    self.assertIn(b'"gateway": "zyla"', r.read())
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
