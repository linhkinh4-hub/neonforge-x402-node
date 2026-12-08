"""Brand name availability checker across domains (RDAP), public handles, App Store & trademarks."""

from __future__ import annotations

import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from config import utc_now_iso

USER_AGENT = "NeonForge-BrandChecker/2.5"
BRAND_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,48}[a-z0-9]$|^[a-z0-9]{1,2}$")
DEFAULT_EXTENSIONS = ("com", "ai", "io", "dev")
DEFAULT_PLATFORMS = ("github", "npm", "pypi", "reddit", "bluesky", "x", "instagram", "tiktok")
GATED_PLATFORMS = {
    "x": "https://x.com/{handle}",
    "instagram": "https://www.instagram.com/{handle}/",
    "tiktok": "https://www.tiktok.com/@{handle}",
}


def _http_status(url: str, timeout: float = 6.0) -> tuple[int, str]:
    """Fetch URL status code and truncated text without raising on HTTP error codes."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json,text/html"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(2048).decode("utf-8", "ignore")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except (OSError, urllib.error.URLError, ValueError):
        return 0, ""


def _check_domain(slug: str, ext: str) -> dict[str, str]:
    """Check single domain registration via RDAP with DNS fallback."""
    clean_ext = ext.strip().lstrip(".").lower()
    domain = f"{slug}.{clean_ext}"
    checked_at = utc_now_iso()
    code, _ = _http_status(f"https://rdap.org/domain/{urllib.parse.quote(domain)}")
    if code == 404:
        try:
            socket.getaddrinfo(domain, None)
            status = "taken"
        except socket.gaierror:
            status = "available"
    elif code == 200:
        status = "taken"
    else:
        status = "unknown"
    return {"domain": domain, "status": status, "source": "rdap.org+dns", "checked_at": checked_at}


def _check_platform(handle: str, platform: str) -> dict[str, str]:
    """Check public handle availability or honestly report login-gated platforms."""
    key = platform.strip().lower()
    checked_at = utc_now_iso()
    if key in GATED_PLATFORMS:
        return {
            "platform": key,
            "handle": handle,
            "url": GATED_PLATFORMS[key].format(handle=handle),
            "status": "couldn't confirm (login/anti-bot wall — manual check required)",
            "checked_at": checked_at,
        }

    endpoints = {
        "github": (f"https://api.github.com/users/{urllib.parse.quote(handle)}", f"https://github.com/{handle}"),
        "npm": (f"https://registry.npmjs.org/-/user/org.couchdb.user:{urllib.parse.quote(handle)}", f"https://www.npmjs.com/~{handle}"),
        "pypi": (f"https://pypi.org/user/{urllib.parse.quote(handle)}/", f"https://pypi.org/user/{handle}/"),
        "reddit": (f"https://www.reddit.com/user/{urllib.parse.quote(handle)}/about.json", f"https://www.reddit.com/user/{handle}"),
        "bluesky": (f"https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor={urllib.parse.quote(handle)}.bsky.social", f"https://bsky.app/profile/{handle}.bsky.social"),
    }
    if key not in endpoints:
        return {"platform": key, "handle": handle, "status": "unsupported", "checked_at": checked_at}

    api_url, pub_url = endpoints[key]
    code, _ = _http_status(api_url)
    if code == 404:
        status = "available"
    elif code == 200:
        status = "taken"
    elif key == "reddit" and code == 403:
        status = "couldn't confirm (rate-limited/blocked)"
    else:
        status = "couldn't confirm"
    return {"platform": key, "handle": handle, "url": pub_url, "status": status, "checked_at": checked_at}


def _check_app_store(brand_name: str) -> dict[str, Any]:
    """Search Apple App Store iTunes public API for software matching brand_name."""
    checked_at = utc_now_iso()
    url = f"https://itunes.apple.com/search?term={urllib.parse.quote(brand_name)}&entity=software&limit=5"
    code, body = _http_status(url)
    matches: list[dict[str, str]] = []
    if code == 200 and body:
        try:
            for item in (json.loads(body).get("results") or [])[:5]:
                matches.append({"trackName": str(item.get("trackName") or ""), "sellerName": str(item.get("sellerName") or ""), "url": str(item.get("trackViewUrl") or "")})
        except json.JSONDecodeError:
            matches = []
    return {"store": "apple_app_store", "matches": matches, "checked_at": checked_at}


def check_brand_availability(
    name: str,
    extensions: str = "com,ai,io,dev",
    platforms: str = "github,npm,pypi,reddit,bluesky,x,instagram,tiktok",
) -> dict[str, Any]:
    """Check domain RDAP, public social handles, Apple App Store, and trademark lookup links."""
    raw = name.strip()
    if not raw:
        raise ValueError("Missing required parameter 'name'.")
    slug = re.sub(r"[^a-z0-9-]+", "", raw.lower().replace(" ", "-")).strip("-")
    if not slug or not BRAND_RE.match(slug):
        raise ValueError("Brand name must yield a valid alphanumeric/hyphen handle (2-50 chars).")

    ext_list = [e.strip().lower() for e in (extensions or "").split(",") if e.strip()][:8] or list(DEFAULT_EXTENSIONS)
    plat_list = [p.strip().lower() for p in (platforms or "").split(",") if p.strip()][:10] or list(DEFAULT_PLATFORMS)

    with ThreadPoolExecutor(max_workers=8) as pool:
        dom_futs = [pool.submit(_check_domain, slug, ext) for ext in ext_list]
        plat_futs = [pool.submit(_check_platform, slug, plat) for plat in plat_list]
        app_fut = pool.submit(_check_app_store, raw)
        domains = [f.result() for f in dom_futs]
        handles = [f.result() for f in plat_futs]
        app_store = app_fut.result()

    q = urllib.parse.quote(raw)
    return {
        "brand_name": raw,
        "normalized_slug": slug,
        "checked_at": utc_now_iso(),
        "domains": domains,
        "social_handles": handles,
        "app_stores": [app_store],
        "trademarks": {
            "uspto_search_url": f"https://tmsearch.uspto.gov/search/search-results?query={q}",
            "wipo_global_brand_url": f"https://branddb.wipo.int/en/quicksearch?q={q}",
            "disclaimer": "Trademark results are a starting point, not legal advice.",
        },
        "disclaimer": "Trademark results are a starting point, not legal advice. Never reserves searched names.",
    }
