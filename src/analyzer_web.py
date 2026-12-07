"""Deterministic Web SEO/GEO/Security auditor and token-efficient HTML-to-Markdown extractor."""

from __future__ import annotations

import logging
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse

from ssrf_guard import validate_public_http_url

LOGGER = logging.getLogger("x402-node.web")
USER_AGENT = "NeonForge-x402/1.0"
MAX_BODY_BYTES = 512 * 1024
SEC_HEADERS = (
    "strict-transport-security",
    "content-security-policy",
    "x-frame-options",
    "x-content-type-options",
    "referrer-policy",
)


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Validate every redirect target against the SSRF guard before following."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        validate_public_http_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch_url(url: str, timeout: int = 10) -> tuple[int, dict[str, str], str, str]:
    """Fetch a public URL safely (SSRF-checked, 512KB cap) and return (status, headers, final_url, text)."""
    safe_url = validate_public_http_url(url)
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    req = urllib.request.Request(safe_url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain,*/*"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(MAX_BODY_BYTES)
            headers = {k.lower(): v for k, v in resp.headers.items()}
            text = raw.decode("utf-8", errors="replace")
            return int(resp.status), headers, resp.geturl(), text
    except urllib.error.HTTPError as exc:
        headers = {k.lower(): v for k, v in (exc.headers or {}).items()}
        body = exc.read(65536).decode("utf-8", errors="replace") if exc.fp else ""
        return int(exc.code), headers, safe_url, body
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Failed to fetch {safe_url}: {exc}") from exc


class _HtmlToMarkdownParser(HTMLParser):
    """Compact HTML-to-Markdown parser stripping scripts, styles, nav, and footer."""

    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.skip_depth = 0
        self.chunks: list[str] = []
        self.links: list[str] = []
        self.current_href: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in {"script", "style", "nav", "footer", "noscript", "svg"}:
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            return
        attr_map = dict(attrs)
        if t in {"h1", "h2", "h3"}:
            self.chunks.append(f"\n\n{'#' * int(t[1])} ")
        elif t in {"p", "div", "section", "article", "br"}:
            self.chunks.append("\n")
        elif t == "li":
            self.chunks.append("\n- ")
        elif t == "a" and attr_map.get("href"):
            abs_href = urljoin(self.base_url, attr_map["href"] or "")
            self.current_href = abs_href
            if abs_href.startswith(("http://", "https://")) and abs_href not in self.links:
                self.links.append(abs_href)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"script", "style", "nav", "footer", "noscript", "svg"} and self.skip_depth > 0:
            self.skip_depth -= 1
        elif t == "a" and self.current_href:
            self.chunks.append(f" ({self.current_href})")
            self.current_href = None

    def handle_data(self, data: str) -> None:
        if self.skip_depth == 0:
            cleaned = re.sub(r"\s+", " ", data)
            if cleaned.strip():
                self.chunks.append(cleaned)


def _extract_meta(html: str) -> dict[str, Any]:
    """Extract SEO/GEO metadata signals from raw HTML."""
    title_m = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    desc_m = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)["\']', html, re.I)
    canon_m = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)["\']', html, re.I)
    vp_m = re.search(r'<meta[^>]+name=["\']viewport["\']', html, re.I)
    og_count = len(re.findall(r'<meta[^>]+property=["\']og:', html, re.I))
    h1_count = len(re.findall(r"<h1\b", html, re.I))
    jsonld_count = len(re.findall(r'<script[^>]+type=["\']application/ld\+json["\']', html, re.I))
    return {
        "title": re.sub(r"\s+", " ", title_m.group(1)).strip() if title_m else "",
        "meta_description": desc_m.group(1).strip() if desc_m else "",
        "has_canonical": bool(canon_m),
        "has_viewport": bool(vp_m),
        "og_tag_count": og_count,
        "h1_count": h1_count,
        "jsonld_count": jsonld_count,
    }


def _probe_origin_file(origin: str, filename: str) -> tuple[bool, str]:
    """Check whether robots.txt or llms.txt exists on the target origin."""
    try:
        status, _, _, body = _fetch_url(f"{origin}/{filename}", timeout=5)
        if 200 <= status < 300 and body.strip():
            return True, body[:400]
    except (RuntimeError, ValueError) as exc:
        LOGGER.debug("Origin probe %s/%s failed: %s", origin, filename, exc)
    return False, ""


def audit_web_geo(url: str) -> dict[str, Any]:
    """Run deterministic SEO, AI-search (GEO/llms.txt), and security header audit."""
    status, headers, final_url, html = _fetch_url(url, timeout=10)
    parsed = urlparse(final_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    meta = _extract_meta(html)
    has_robots, robots_txt = _probe_origin_file(origin, "robots.txt")
    has_llms, _ = _probe_origin_file(origin, "llms.txt")

    geo_score = 100
    issues: list[str] = []
    fixes: list[str] = []

    checks = [
        (bool(meta["title"]), 15, "Missing <title> tag", "Add a descriptive 50-60 char <title>."),
        (bool(meta["meta_description"]), 15, "Missing meta description", "Add a concise <meta name='description'>."),
        (meta["h1_count"] == 1, 10, f"Expected 1 <h1>, found {meta['h1_count']}", "Use exactly one <h1> heading."),
        (meta["has_canonical"], 10, "Missing canonical link", "Add <link rel='canonical' href='...'>."),
        (meta["has_viewport"], 10, "Missing viewport meta tag", "Add <meta name='viewport' content='width=device-width, initial-scale=1'>."),
        (meta["og_tag_count"] >= 2, 10, "Sparse OpenGraph tags", "Add og:title, og:description, og:url."),
        (meta["jsonld_count"] >= 1, 15, "No JSON-LD Schema.org structured data", "Embed Schema.org JSON-LD for search & AI engines."),
        (has_robots, 5, "Missing robots.txt", "Publish /robots.txt allowing crawlers & citing sitemap."),
        (has_llms, 10, "Missing /llms.txt for AI agent discovery", f"Publish {origin}/llms.txt describing core endpoints/pages."),
    ]
    for ok, penalty, issue, fix in checks:
        if not ok:
            geo_score -= penalty
            issues.append(issue)
            fixes.append(fix)

    present_sec = {h: (h in headers) for h in SEC_HEADERS}
    sec_score = int(round((sum(1 for ok in present_sec.values() if ok) / len(SEC_HEADERS)) * 100))
    return {
        "target_url": final_url,
        "http_status": status,
        "geo_seo_score": max(0, geo_score),
        "security_header_score": sec_score,
        "metadata": meta,
        "ai_discovery": {"has_robots_txt": has_robots, "has_llms_txt": has_llms, "robots_excerpt": robots_txt[:200]},
        "security_headers": present_sec,
        "issues": issues,
        "recommended_fixes": fixes,
    }


def extract_clean_doc(url: str) -> dict[str, Any]:
    """Convert a public web page into clean token-efficient Markdown for AI agents."""
    status, _, final_url, html = _fetch_url(url, timeout=10)
    meta = _extract_meta(html)
    parser = _HtmlToMarkdownParser(final_url)
    parser.feed(html)
    markdown = re.sub(r"\n{3,}", "\n\n", "".join(parser.chunks)).strip()
    markdown = re.sub(r"[ \t]{2,}", " ", markdown)
    words = len(re.findall(r"\b\w+\b", markdown))
    return {
        "target_url": final_url,
        "http_status": status,
        "title": meta["title"],
        "word_count": words,
        "estimated_tokens": int(round(words * 1.33)),
        "markdown": markdown[:16000],
        "links": parser.links[:40],
    }
