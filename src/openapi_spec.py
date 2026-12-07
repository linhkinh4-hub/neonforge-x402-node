"""OpenAPI 3.1 specification and SVG favicon for NeonForge x402 Node."""

from __future__ import annotations

from typing import Any

FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#0f172a"/>'
    '<path d="M18 46V18h7l14 17V18h7v28h-7L25 29v17h-7z" fill="#38bdf8"/>'
    "</svg>"
)

ROUTE_SPECS: dict[str, dict[str, Any]] = {
    "/v1/audit/web-geo": {
        "field": "url",
        "field_desc": "Public HTTP/HTTPS URL to audit",
        "sample": "https://x402.org",
        "summary": "Audit web GEO/SEO & security headers",
        "description": "SEO, AI-discovery (llms.txt/JSON-LD), and security header audit for a public URL",
        "example_output": {"ok": True, "route": "/v1/audit/web-geo", "data": {"http_status": 200, "geo_seo_score": 85}},
    },
    "/v1/audit/github-repo": {
        "field": "repo_url",
        "field_desc": "Public GitHub repository URL",
        "sample": "https://github.com/Merit-Systems/x402scan",
        "summary": "Inspect GitHub repo bounty health",
        "description": "Anti-honeypot, star-farming, and bounty-health inspection for a public GitHub repo",
        "example_output": {"ok": True, "route": "/v1/audit/github-repo", "data": {"repo": "owner/name", "verdict": "HEALTHY", "risk_flags": []}},
    },
    "/v1/extract/clean-doc": {
        "field": "url",
        "field_desc": "Public web page URL to extract as Markdown",
        "sample": "https://x402.org",
        "summary": "Extract clean Markdown from web URL",
        "description": "Token-efficient HTML-to-Markdown extraction for AI agents",
        "example_output": {"ok": True, "route": "/v1/extract/clean-doc", "data": {"word_count": 320, "markdown": "# Example"}},
    },
    "/v1/solana/token-risk": {
        "field": "mint",
        "field_desc": "Solana SPL token mint address (base58)",
        "sample": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
        "summary": "Check Solana SPL token rug & DEX liquidity risk",
        "description": "Real-time Solana SPL token rug-check + DEX liquidity/volume risk verdict for trading agents",
        "example_output": {"ok": True, "route": "/v1/solana/token-risk", "data": {"verdict": "SAFE", "safety_score": 88, "agent_action_hint": "ALLOW_SWAP"}},
    },
}


def _paid_path_item(path: str, spec: dict[str, Any], amount_micro: int) -> dict[str, Any]:
    """Build GET and POST OpenAPI operation items for a paid x402 route."""
    field = str(spec["field"])
    field_desc = str(spec["field_desc"])
    sample = str(spec["sample"])
    slug = path.strip("/").replace("/", "_").replace("-", "_")
    payment_info = {
        "price": {"mode": "fixed", "currency": "USD", "amount": f"{amount_micro / 1_000_000:.2f}"},
        "protocols": [{"x402": {}}],
    }
    responses = {
        "200": {"description": "Verified paid response", "content": {"application/json": {"schema": {"type": "object"}}}},
        "402": {"description": "x402 Payment Required"},
    }
    return {
        "get": {
            "operationId": f"get_{slug}",
            "summary": spec["summary"],
            "description": spec["description"],
            "x-payment-info": payment_info,
            "parameters": [
                {"name": field, "in": "query", "required": True, "description": field_desc, "schema": {"type": "string", "example": sample}}
            ],
            "responses": responses,
        },
        "post": {
            "operationId": f"post_{slug}",
            "summary": spec["summary"],
            "description": spec["description"],
            "x-payment-info": payment_info,
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "required": [field],
                            "properties": {field: {"type": "string", "description": field_desc, "example": sample}},
                        }
                    }
                },
            },
            "responses": responses,
        },
    }


def build_openapi_spec(cfg: dict[str, Any], base_url: str) -> dict[str, Any]:
    """Generate OpenAPI 3.1.0 document compatible with x402scan / @agentcash/discovery."""
    pricing = cfg.get("pricing_micro_usdc", {})
    paths: dict[str, Any] = {
        "/health": {
            "get": {
                "operationId": "get_health",
                "summary": "Node health status",
                "description": "Free health check returning Solana/EVM pay-to addresses and facilitator URL.",
                "security": [],
                "responses": {"200": {"description": "Service health", "content": {"application/json": {"schema": {"type": "object"}}}}},
            }
        },
        "/llms.txt": {
            "get": {
                "operationId": "get_llms_txt",
                "summary": "LLM discovery guide",
                "description": "Plain-text summary of available x402 endpoints and pricing.",
                "security": [],
                "responses": {"200": {"description": "Plain-text catalog", "content": {"text/plain": {"schema": {"type": "string"}}}}},
            }
        },
    }
    for path, spec in ROUTE_SPECS.items():
        amount_micro = int(pricing.get(path, 20000))
        paths[path] = _paid_path_item(path, spec, amount_micro)

    return {
        "openapi": "3.1.0",
        "info": {
            "title": str(cfg.get("service_name", "NeonForge x402 Node")),
            "version": "2.0.0",
            "description": "Pay-per-call AI agent intelligence APIs settled in USDC via PayAI x402.",
            "contact": {
                "name": "NeonForge",
                "url": "https://github.com/linhkinh4-hub/neonforge-x402-node",
            },
            "x-guidance": (
                "Call paid endpoints via GET query param or POST JSON body. Unpaid calls return HTTP 402 with "
                "PAYMENT-REQUIRED header (Solana USDC, plus Base USDC when configured). /health and /llms.txt are free."
            ),
        },
        "servers": [{"url": base_url.rstrip("/")}],
        "paths": paths,
    }
