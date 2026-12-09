"""Deterministic SSL/TLS, security header, web tech-stack, and DNS/RDAP analyzers."""

from __future__ import annotations

import json
import logging
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

from analyzer_web import _fetch_url
from ssrf_guard import validate_public_http_url

LOGGER = logging.getLogger("x402-node.security")
USER_AGENT = "NeonForge-x402/1.0"

SECURITY_HEADERS: tuple[tuple[str, int, str], ...] = (
    ("strict-transport-security", 20, "Enable HSTS (max-age>=31536000; includeSubDomains)."),
    ("content-security-policy", 20, "Define a restrictive Content-Security-Policy."),
    ("x-frame-options", 12, "Set X-Frame-Options: DENY or SAMEORIGIN."),
    ("x-content-type-options", 12, "Set X-Content-Type-Options: nosniff."),
    ("referrer-policy", 12, "Set Referrer-Policy: strict-origin-when-cross-origin."),
    ("permissions-policy", 8, "Restrict sensitive browser APIs via Permissions-Policy."),
    ("cross-origin-opener-policy", 8, "Set Cross-Origin-Opener-Policy: same-origin."),
    ("cross-origin-resource-policy", 8, "Set Cross-Origin-Resource-Policy: same-origin or cross-origin."),
)


def _normalize_target(raw: str) -> tuple[str, str]:
    """Normalize a domain or URL to (https_url, lowercase_hostname) with SSRF guard."""
    cleaned = raw.strip()
    if not cleaned:
        raise ValueError("Target domain or URL is required.")
    candidate = cleaned if "://" in cleaned else f"https://{cleaned}"
    safe_url = validate_public_http_url(candidate)
    parsed = urllib.parse.urlparse(safe_url)
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or "." not in host:
        raise ValueError(f"Invalid public domain: {raw}")
    if parsed.scheme.lower() == "http":
        safe_url = safe_url.replace("http://", "https://", 1)
    return safe_url, host


def _read_tls_cert(host: str, port: int = 443, timeout: float = 8.0) -> dict[str, Any]:
    """Inspect remote TLS certificate metadata and expiry days over TCP/SSL."""
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as tls:
                cert = tls.getpeercert() or {}
                tls_ver = tls.version() or ""
    except (ssl.SSLError, OSError, TimeoutError) as exc:
        return {"tls_ok": False, "error": str(exc)}

    subject = {k: v for part in cert.get("subject", ()) for k, v in part}
    issuer = {k: v for part in cert.get("issuer", ()) for k, v in part}
    sans = [val for kind, val in cert.get("subjectAltName", ()) if kind == "DNS"][:15]
    not_after = str(cert.get("notAfter") or "")
    days_left: int | None = None
    if not_after:
        exp_ts = ssl.cert_time_to_seconds(not_after)
        days_left = int((exp_ts - datetime.now(timezone.utc).timestamp()) // 86400)
    return {
        "tls_ok": True,
        "tls_version": tls_ver,
        "common_name": subject.get("commonName", ""),
        "issuer": issuer.get("organizationName") or issuer.get("commonName", ""),
        "not_before": str(cert.get("notBefore") or ""),
        "not_after": not_after,
        "days_until_expiry": days_left,
        "san_count": len(cert.get("subjectAltName", ())),
        "san_preview": sans,
    }


def _score_to_grade(score: int) -> str:
    """Convert 0..100 security score to letter grade."""
    if score >= 92:
        return "A+"
    if score >= 80:
        return "A"
    if score >= 65:
        return "B"
    if score >= 50:
        return "C"
    if score >= 35:
        return "D"
    return "F"


def audit_ssl_and_headers(target: str) -> dict[str, Any]:
    """Audit TLS certificate expiry/protocol and 8 HTTP security headers for a public domain."""
    https_url, host = _normalize_target(target)
    tls_info = _read_tls_cert(host)
    status, headers, final_url, _ = _fetch_url(https_url, timeout=8)

    present: dict[str, str] = {}
    missing: list[str] = []
    recs: list[str] = []
    score = 0
    for hdr, weight, advice in SECURITY_HEADERS:
        val = headers.get(hdr, "").strip()
        if val:
            present[hdr] = val[:240]
            score += weight
        else:
            missing.append(hdr)
            recs.append(advice)

    days_left = tls_info.get("days_until_expiry")
    if not tls_info.get("tls_ok"):
        score = max(0, score - 25)
        recs.insert(0, "Fix HTTPS/TLS handshake or certificate chain.")
    elif isinstance(days_left, int) and days_left < 14:
        score = max(0, score - 15)
        recs.insert(0, f"Renew TLS certificate soon ({days_left} days left).")

    return {
        "host": host,
        "target_url": final_url,
        "http_status": status,
        "security_score": score,
        "grade": _score_to_grade(score),
        "tls": tls_info,
        "present_headers": present,
        "missing_headers": missing,
        "recommendations": recs,
    }


def _probe_crawl_files(origin: str) -> dict[str, bool]:
    """Check whether robots.txt, sitemap.xml, and llms.txt exist on origin."""
    out: dict[str, bool] = {}
    for key, fname in (("robots_txt", "robots.txt"), ("sitemap_xml", "sitemap.xml"), ("llms_txt", "llms.txt")):
        try:
            code, _, _, body = _fetch_url(f"{origin}/{fname}", timeout=5)
            out[key] = (200 <= code < 300) and bool(body.strip())
        except (RuntimeError, ValueError) as exc:
            LOGGER.debug("Crawl probe %s/%s skipped: %s", origin, fname, exc)
            out[key] = False
    return out


def detect_web_tech_stack(url: str) -> dict[str, Any]:
    """Fingerprint CDN, hosting, frontend frameworks, CMS, and analytics from a public webpage."""
    https_url, host = _normalize_target(url)
    status, headers, final_url, html = _fetch_url(https_url, timeout=8)
    parsed = urllib.parse.urlparse(final_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    hdr_blob = " ".join(f"{k}:{v}" for k, v in headers.items()).lower()
    html_l = html[:200_000].lower()

    cdn_rules = (
        ("Cloudflare", "cf-ray" in headers or "cloudflare" in hdr_blob),
        ("Vercel", "x-vercel-id" in headers or "vercel" in hdr_blob),
        ("Netlify", "x-nf-request-id" in headers or "netlify" in hdr_blob),
        ("AWS CloudFront", "x-amz-cf-id" in headers or "cloudfront" in hdr_blob),
        ("Fastly", "x-fastly-request-id" in headers or "fastly" in hdr_blob),
        ("Render", "x-render-origin-server" in headers or "onrender" in hdr_blob),
        ("GitHub Pages", "github.com" in hdr_blob or "x-github-request-id" in headers),
    )
    fw_rules = (
        ("Next.js", "__next_data__" in html_l or "/_next/static/" in html_l or "x-nextjs" in hdr_blob),
        ("Nuxt", "__nuxt" in html_l or "/_nuxt/" in html_l),
        ("React", "data-reactroot" in html_l or "react-dom" in html_l or "__next_data__" in html_l),
        ("Vue.js", "data-v-" in html_l or "__vue__" in html_l),
        ("Astro", "astro-island" in html_l or "content=\"astro" in html_l),
        ("WordPress", "/wp-content/" in html_l or "/wp-includes/" in html_l or "wordpress" in html_l),
        ("Shopify", "cdn.shopify.com" in html_l or "shopify.theme" in html_l),
        ("Webflow", "website-files.com" in html_l or "content=\"webflow" in html_l),
        ("Tailwind CSS", bool(re.search(r"tailwindcss|--tw-", html_l))),
    )
    ana_rules = (
        ("Google Analytics", "gtag(" in html_l or "google-analytics.com" in html_l),
        ("Google Tag Manager", "googletagmanager.com/gtm.js" in html_l),
        ("Plausible", "plausible.io/js/" in html_l),
        ("PostHog", "posthog" in html_l),
        ("Segment", "cdn.segment.com" in html_l),
        ("Sentry", "browser.sentry-cdn.com" in html_l or "sentry.io" in html_l),
    )
    cdn = [name for name, matched in cdn_rules if matched]
    frameworks = [name for name, matched in fw_rules if matched]
    analytics = [name for name, matched in ana_rules if matched]
    return {
        "host": host,
        "target_url": final_url,
        "http_status": status,
        "server": headers.get("server", ""),
        "powered_by": headers.get("x-powered-by", ""),
        "cdn_hosting": cdn,
        "frameworks_cms": frameworks,
        "analytics": analytics,
        "detected_technologies": cdn + frameworks + analytics,
        "ai_and_crawl_files": _probe_crawl_files(origin),
    }


def _query_doh(domain: str, rtype: str) -> list[str]:
    """Query public DNS-over-HTTPS (Cloudflare fallback Google) for one record type."""
    qs = urllib.parse.urlencode({"name": domain, "type": rtype})
    for endpoint in (f"https://cloudflare-dns.com/dns-query?{qs}", f"https://dns.google/resolve?{qs}"):
        req = urllib.request.Request(endpoint, headers={"Accept": "application/dns-json", "User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            answers = data.get("Answer") or []
            return [str(a.get("data") or "").strip('"') for a in answers if a.get("data")][:15]
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            LOGGER.debug("DoH query %s (%s) via %s failed: %s", domain, rtype, endpoint, exc)
    return []


def _fetch_rdap_meta(domain: str) -> dict[str, Any]:
    """Fetch basic public RDAP registrar & lifecycle timestamps."""
    req = urllib.request.Request(f"https://rdap.org/domain/{urllib.parse.quote(domain)}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {"available": False, "note": str(exc)[:120]}

    events = {str(ev.get("eventAction")): str(ev.get("eventDate") or "") for ev in (data.get("events") or [])}
    registrar = ""
    for ent in data.get("entities") or []:
        if "registrar" in (ent.get("roles") or []):
            for item in (ent.get("vcardArray") or [None, []])[1]:
                if isinstance(item, list) and item[0] == "fn":
                    registrar = str(item[3])
                    break
    return {
        "available": True,
        "registrar": registrar,
        "registered_at": events.get("registration", ""),
        "expires_at": events.get("expiration", ""),
        "statuses": [str(s) for s in (data.get("status") or [])[:8]],
    }


def inspect_dns_domain(domain: str) -> dict[str, Any]:
    """Inspect live DNS records (A/AAAA/MX/NS/TXT), SPF/DMARC email auth, and RDAP registration."""
    _, host = _normalize_target(domain)
    records = {rtype: _query_doh(host, rtype) for rtype in ("A", "AAAA", "MX", "NS", "TXT")}
    dmarc_txt = _query_doh(f"_dmarc.{host}", "TXT")
    spf_records = [t for t in records["TXT"] if t.lower().startswith("v=spf1")]
    dmarc_records = [t for t in dmarc_txt if "v=dmarc1" in t.lower()]
    mx_blob = " ".join(records["MX"]).lower()
    provider = "other"
    for label, hint in (("Google Workspace", "google.com"), ("Microsoft 365", "outlook.com"), ("Proton Mail", "protonmail"), ("Fastmail", "fastmail"), ("Cloudflare Email", "mx.cloudflare.net")):
        if hint in mx_blob:
            provider = label
            break

    policy_m = re.search(r"\bp=([a-z]+)", " ".join(dmarc_records).lower())
    return {
        "domain": host,
        "records": records,
        "email_security": {
            "has_spf": bool(spf_records),
            "has_dmarc": bool(dmarc_records),
            "dmarc_policy": policy_m.group(1) if policy_m else "none",
            "email_provider": provider if records["MX"] else "none",
        },
        "rdap": _fetch_rdap_meta(host),
    }
