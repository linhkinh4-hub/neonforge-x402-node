"""Dual-gateway proxy-secret auth (RapidAPI / Zyla) and OpenAPI 3.0.3 spec export."""

from __future__ import annotations

import hmac
import logging
import os
from typing import Any, Callable

from config import append_ledger
from openapi_spec import ROUTE_SPECS

LOGGER = logging.getLogger("x402-node.gateway")

GATEWAY_BUNDLES: dict[str, dict[str, Any]] = {
    "solana-defi": {
        "title": "Solana Token Risk, Whale & Polymarket Edge API",
        "description": (
            "Real-time Solana SPL rug-risk checks, top-20 whale concentration, Jupiter V6 swap quotes, "
            "Polymarket CLOB spreads, DeFiLlama TVL, EVM gas oracle, and crypto OHLCV indicators."
        ),
        "tag": "Solana & DeFi Intelligence",
        "routes": [
            "/v1/polymarket/edge",
            "/v1/solana/jupiter-quote",
            "/v1/solana/whale-holders",
            "/v1/solana/wallet-intel",
            "/v1/solana/trending",
            "/v1/solana/tx-decode",
            "/v1/crypto/indicators",
            "/v1/solana/token-risk",
            "/v1/defi/protocol-tvl",
            "/v1/evm/gas-oracle",
        ],
    },
    "brand-web": {
        "title": "Brand Availability, Web GEO Audit & Repo Health API",
        "description": (
            "Live RDAP domain & social handle brand checker, HTML-to-Markdown clean extraction, "
            "GEO/SEO security header audit, and GitHub repository health inspection."
        ),
        "tag": "Brand, Web & GitHub Audits",
        "routes": [
            "/v1/brand/check",
            "/v1/audit/web-geo",
            "/v1/audit/github-repo",
            "/v1/extract/clean-doc",
        ],
    },
    "domain-security": {
        "title": "Domain DNS SSL and Security Audit API",
        "description": (
            "Inspect TLS certificates and security headers with A-to-F grades, fingerprint website CDN and tech stacks, "
            "and query DNS records, SPF/DMARC email posture, and domain registration details."
        ),
        "tag": "Tools",
        "routes": [
            "/v1/security/ssl-headers",
            "/v1/web/tech-stack",
            "/v1/dns/domain-intel",
        ],
    },
    "all": {
        "title": "NeonForge All-in-One Crypto, Web & Brand Intelligence API",
        "description": (
            "Unified 18-endpoint intelligence API covering Solana/Polymarket/DeFi analytics, "
            "brand availability, web GEO/tech-stack audits, SSL/DNS security, clean extraction, and repo health."
        ),
        "tag": "NeonForge Intelligence",
        "routes": list(ROUTE_SPECS.keys()),
    },
}


def _get_header(headers: Any, name: str) -> str:
    """Case-insensitive header lookup supporting HTTPMessage and plain dicts."""
    if headers is None:
        return ""
    if hasattr(headers, "get"):
        direct = headers.get(name)
        if direct is not None:
            return str(direct).strip()
    target = name.lower()
    if hasattr(headers, "items"):
        for k, v in headers.items():
            if str(k).lower() == target:
                return str(v).strip()
    return ""


def _matches_secret(provided: str, env_var: str) -> bool:
    """Constant-time comparison against comma-separated secrets in env_var."""
    token = provided.strip()
    if not token:
        return False
    raw_env = os.environ.get(env_var, "")
    candidates = [item.strip() for item in raw_env.split(",") if item.strip()]
    return any(hmac.compare_digest(token, secret) for secret in candidates)


def authorize_gateway(headers: Any) -> str | None:
    """Return gateway name ('rapidapi' or 'zyla') if proxy secret matches env config."""
    if _matches_secret(_get_header(headers, "X-RapidAPI-Proxy-Secret"), "RAPIDAPI_PROXY_SECRET"):
        return "rapidapi"
    zyla_secret = _get_header(headers, "X-Zyla-Proxy-Secret") or _get_header(headers, "X-NeonForge-Gateway-Secret")
    if _matches_secret(zyla_secret, "ZYLA_PROXY_SECRET"):
        return "zyla"
    return None


def execute_gateway_route(
    headers: Any,
    path: str,
    method: str,
    extract_input_fn: Callable[[str], dict[str, Any]],
    route_handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]],
) -> tuple[int, dict[str, Any]] | None:
    """Execute paid route for an authenticated RapidAPI/Zyla gateway call, else return None."""
    gateway = authorize_gateway(headers)
    if gateway is None:
        return None
    spec = ROUTE_SPECS[path]
    field = str(spec["field"])
    is_required = bool(spec.get("required", True))
    try:
        req_json = extract_input_fn(method)
        if is_required and not req_json.get(field):
            return 400, {"error": f"Missing required field '{field}'"}
        result = route_handlers[path](req_json)
        user = (_get_header(headers, "X-RapidAPI-User") or _get_header(headers, "X-Zyla-User"))[:64]
        append_ledger({"event": "gateway_served", "gateway": gateway, "method": method, "route": path, "user": user})
        return 200, {"ok": True, "route": path, "gateway": gateway, "data": result}
    except ValueError as exc:
        return 400, {"error": str(exc)}
    except Exception as exc:
        LOGGER.exception("%s %s via %s failed", method, path, gateway)
        return 502, {"error": str(exc)}


def _build_operation(path: str, spec: dict[str, Any], tag: str, include_examples: bool = False) -> dict[str, Any]:
    """Build clean OpenAPI 3.0.3 GET operation item without x402/402 headers."""
    field = str(spec["field"])
    is_req = bool(spec.get("required", True))
    slug = path.strip("/").replace("/", "_").replace("-", "_")
    params = [
        {
            "name": field,
            "in": "query",
            "required": is_req,
            "description": str(spec["field_desc"]),
            "schema": {"type": "string", "example": str(spec["sample"])},
        }
    ]
    for key, desc in (spec.get("extra_fields") or {}).items():
        params.append({"name": str(key), "in": "query", "required": False, "description": str(desc), "schema": {"type": "string"}})
    ok_content: dict[str, Any] = {"schema": {"type": "object"}}
    if include_examples and spec.get("example_output"):
        ok_content["example"] = spec["example_output"]
    return {
        "get": {
            "tags": [tag],
            "operationId": f"get_{slug}",
            "summary": str(spec["summary"]),
            "description": str(spec["description"]),
            "parameters": params,
            "responses": {
                "200": {"description": "Successful JSON response", "content": {"application/json": ok_content}},
                "400": {"description": "Invalid or missing query parameter", "content": {"application/json": {"schema": {"type": "object"}}}},
            },
        }
    }


def build_gateway_openapi_30(cfg: dict[str, Any], base_url: str, bundle: str = "all", zyla_clean: bool = False) -> dict[str, Any]:
    """Generate clean OpenAPI 3.0.3 JSON document for RapidAPI Studio and Zyla API Hub."""
    key = bundle if bundle in GATEWAY_BUNDLES else "all"
    meta = GATEWAY_BUNDLES[key]
    tag = "Tools" if zyla_clean else str(meta["tag"])
    paths = {
        route: _build_operation(route, ROUTE_SPECS[route], tag, include_examples=zyla_clean)
        for route in meta["routes"]
        if route in ROUTE_SPECS
    }
    info: dict[str, Any] = {
        "title": str(meta["title"]),
        "version": "2.4.0",
        "description": str(meta["description"]),
    }
    if not zyla_clean:
        contact: dict[str, str] = {"name": "NeonForge", "url": "https://github.com/linhkinh4-hub/neonforge-x402-node"}
        email = (os.environ.get("CONTACT_EMAIL") or str(cfg.get("contact_email") or "")).strip()
        if email:
            contact["email"] = email
        info["contact"] = contact
    return {
        "openapi": "3.0.3",
        "info": info,
        "servers": [{"url": base_url.rstrip("/")}],
        "tags": [{"name": tag, "description": str(meta["description"])}],
        "paths": paths,
    }
