"""Unit tests for NeonForge /v1/brand/check brand availability analyzer."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "src"))

import analyzer_brand  # noqa: E402


class TestBrandChecker(unittest.TestCase):
    """Verify domain RDAP mapping, honest gated-platform status, and App Store parsing."""

    def test_brand_availability_domains_handles_and_disclaimer(self) -> None:
        def fake_status(url: str, timeout: float = 6.0) -> tuple[int, str]:
            if "rdap.org/domain/neonforge.ai" in url:
                return 404, ""
            if "rdap.org/domain/neonforge.com" in url:
                return 200, "{}"
            if "api.github.com/users/" in url:
                return 200, "{}"
            if "pypi.org/user/" in url:
                return 404, ""
            if "itunes.apple.com" in url:
                return 200, '{"results":[{"trackName":"NeonForge App","sellerName":"Test","trackViewUrl":"https://apps.apple.com/1"}]}'
            return 404, ""

        with (
            mock.patch.object(analyzer_brand, "_http_status", side_effect=fake_status),
            mock.patch.object(analyzer_brand.socket, "getaddrinfo", side_effect=analyzer_brand.socket.gaierror("NXDOMAIN")),
        ):
            res = analyzer_brand.check_brand_availability("NeonForge", "com,ai", "github,pypi,instagram")

        self.assertEqual(res["normalized_slug"], "neonforge")
        domains = {d["domain"]: d["status"] for d in res["domains"]}
        self.assertEqual(domains["neonforge.ai"], "available")
        self.assertEqual(domains["neonforge.com"], "taken")
        handles = {h["platform"]: h["status"] for h in res["social_handles"]}
        self.assertEqual(handles["github"], "taken")
        self.assertEqual(handles["pypi"], "available")
        self.assertIn("couldn't confirm", handles["instagram"])
        self.assertEqual(res["app_stores"][0]["matches"][0]["trackName"], "NeonForge App")
        self.assertIn("not legal advice", res["trademarks"]["disclaimer"])


if __name__ == "__main__":
    unittest.main()
