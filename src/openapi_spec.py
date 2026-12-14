"""OpenAPI 3.1 specification builder for NeonForge x402 Node."""

from __future__ import annotations

import os
from typing import Any

from openapi_routes import FAVICON_SVG, ROUTE_SPECS

__all__ = ["FAVICON_SVG", "ROUTE_SPECS", "build_openapi_spec", "format_usdc_str"]


def format_usdc_str(amount_micro: int) -> str:
    """Format micro-USDC integer cleanly without trailing zeros (e.g. 1000 -> '0.001')."""
    text = f"{amount_micro / 1_000_000:.6f}".rstrip("0").rstrip(".")
    return text or "0"


def _paid_path_item(path: str, spec: dict[str, Any], amount_micro: int) -> dict[str, Any]:
    """Build GET and POST OpenAPI operation items for a paid x402 route."""
    field = str(spec["field"])
    is_req = bool(spec.get("required", True))
    field_desc = str(spec["field_desc"])
    sample = str(spec["sample"])
    extra = spec.get("extra_fields") or {}
    slug = path.strip("/").replace("/", "_").replace("-", "_")
    payment_info = {
        "price": {"mode": "fixed", "currency": "USD", "amount": format_usdc_str(amount_micro)},
        "protocols": [{"x402": {}}],
    }
    responses = {
        "200": {"description": "Verified paid response", "content": {"application/json": {"schema": {"type": "object"}}}},
        "402": {"description": "x402 Payment Required"},
    }
    params = [{"name": field, "in": "query", "required": is_req, "description": field_desc, "schema": {"type": "string", "example": sample}}]
    props: dict[str, Any] = {field: {"type": "string", "description": field_desc, "example": sample}}
    for k, desc in extra.items():
        params.append({"name": k, "in": "query", "required": False, "description": desc, "schema": {"type": "string"}})
        props[k] = {"type": "string", "description": desc}

    body_schema: dict[str, Any] = {"type": "object", "properties": props}
    if is_req:
        body_schema["required"] = [field]
    return {
        "get": {
            "operationId": f"get_{slug}",
            "summary": spec["summary"],
            "description": spec["description"],
            "x-payment-info": payment_info,
            "parameters": params,
            "responses": responses,
        },
        "post": {
            "operationId": f"post_{slug}",
            "summary": spec["summary"],
            "description": spec["description"],
            "x-payment-info": payment_info,
            "requestBody": {"required": is_req, "content": {"application/json": {"schema": body_schema}}},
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
        "/v1/preview/solana-token-dossier": {
            "get": {
                "operationId": "get_free_solana_token_preview",
                "summary": "Free preview of Solana SPL Token Dossier",
                "description": "Free top-line Solana rug-check and top-10 whale preview before upgrading to /v1/bundle/solana-token-dossier ($0.15 USDC x402).",
                "security": [],
                "parameters": [{"name": "mint", "in": "query", "required": True, "description": "Solana SPL token mint address", "schema": {"type": "string", "example": "So11111111111111111111111111111111111111112"}}],
                "responses": {"200": {"description": "Free Solana token dossier preview", "content": {"application/json": {"schema": {"type": "object"}}}}},
            }
        },
    }
    for path, spec in ROUTE_SPECS.items():
        paths[path] = _paid_path_item(path, spec, int(pricing.get(path, 5000)))

    contact: dict[str, str] = {"name": "NeonForge", "url": "https://github.com/linhkinh4-hub/neonforge-x402-node"}
    email = (os.environ.get("CONTACT_EMAIL") or str(cfg.get("contact_email") or "")).strip()
    if email:
        contact["email"] = email

    return {
        "openapi": "3.1.0",
        "info": {
            "title": str(cfg.get("service_name", "NeonForge x402 Node")),
            "version": "2.5.0",
            "description": "All-in-one Solana token rug/whale/Jupiter dossiers ($0.15), web security & AI-GEO dossiers ($0.20), Polymarket edge, DeFiLlama TVL, and EVM gas APIs settled in USDC via PayAI x402.",
            "contact": contact,
            "x-guidance": (
                "Call paid endpoints via GET query param or POST JSON body. Unpaid calls return HTTP 402 with "
                "PAYMENT-REQUIRED header (Solana USDC, plus Base USDC when configured). /health and /llms.txt are free."
            ),
        },
        "servers": [{"url": base_url.rstrip("/")}],
        "paths": paths,
    }
