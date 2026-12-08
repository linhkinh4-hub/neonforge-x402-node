"""OpenAPI 3.1 specification and SVG favicon for NeonForge x402 Node."""

from __future__ import annotations

import os
from typing import Any

FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#0f172a"/>'
    '<path d="M18 46V18h7l14 17V18h7v28h-7L25 29v17h-7z" fill="#38bdf8"/>'
    "</svg>"
)

ROUTE_SPECS: dict[str, dict[str, Any]] = {
    "/v1/ping": {
        "field": "echo",
        "required": False,
        "field_desc": "Optional echo string for x402 payment smoke-test",
        "sample": "hello",
        "summary": "x402 micro-payment connectivity ping",
        "description": "Paid x402 smoke-test endpoint returning live Solana slot & UTC timestamp",
        "example_output": {"ok": True, "route": "/v1/ping", "data": {"pong": True, "solana_slot": 478617000, "echo": "hello"}},
    },
    "/v1/polymarket/edge": {
        "field": "query",
        "required": False,
        "extra_fields": {"limit": "Number of top active markets to inspect (1-10, default 6)"},
        "field_desc": "Optional keyword filter for active Polymarket markets (e.g. fed, btc, solana)",
        "sample": "fed",
        "summary": "Live Polymarket CLOB orderbook edge & spreads",
        "description": "Live Polymarket active markets + CLOB orderbook spread_bps, top-5 depth, and bid/ask imbalance",
        "example_output": {"ok": True, "route": "/v1/polymarket/edge", "data": {"count": 5, "markets": [{"spread_bps": 120.0, "edge_signal": "TIGHT_BOOK"}]}},
    },
    "/v1/solana/jupiter-quote": {
        "field": "input_mint",
        "required": True,
        "extra_fields": {
            "output_mint": "Output mint or symbol (default USDC)",
            "amount": "Input amount in atomic units (default 1000000000)",
            "slippage_bps": "Max slippage bps (default 50)",
        },
        "field_desc": "Input Solana SPL mint or ticker symbol (e.g. SOL, USDC, BONK, JUP)",
        "sample": "SOL",
        "summary": "Live Jupiter V6 swap quote & slippage impact",
        "description": "Real-time Jupiter V6 swap quote, DEX route plan hops, price impact pct, and slippage verdict",
        "example_output": {"ok": True, "route": "/v1/solana/jupiter-quote", "data": {"out_amount": "60791180", "impact_verdict": "LOW_IMPACT"}},
    },
    "/v1/solana/whale-holders": {
        "field": "mint",
        "required": True,
        "field_desc": "Solana SPL token mint address (base58)",
        "sample": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
        "summary": "Solana SPL top whale concentration & insider risk",
        "description": "Top-20 holder concentration (top1/top5/top10 pct) & insider holder exposure for a Solana SPL token",
        "example_output": {"ok": True, "route": "/v1/solana/whale-holders", "data": {"top10_pct": 48.2, "whale_verdict": "MODERATE_WHALES"}},
    },
    "/v1/solana/wallet-intel": {
        "field": "address",
        "required": True,
        "field_desc": "Solana wallet public address (base58)",
        "sample": "HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz",
        "summary": "Inspect Solana wallet balances & activity tier",
        "description": "Live Solana wallet SOL/USDC balances, ATA check, SPL count, and recent tx tier",
        "example_output": {"ok": True, "route": "/v1/solana/wallet-intel", "data": {"sol_balance": 0.5, "usdc_ata_exists": True, "activity_tier": "ACTIVE"}},
    },
    "/v1/solana/trending": {
        "field": "limit",
        "required": False,
        "field_desc": "Number of trending Solana tokens to return (1-15)",
        "sample": "10",
        "summary": "Live trending & boosted Solana tokens",
        "description": "Real-time DexScreener top boosted Solana tokens enriched with liquidity & 24h volume",
        "example_output": {"ok": True, "route": "/v1/solana/trending", "data": {"chain": "solana", "count": 10, "tokens": []}},
    },
    "/v1/solana/tx-decode": {
        "field": "signature",
        "required": True,
        "field_desc": "Solana mainnet transaction signature (base58)",
        "sample": "3H9TkYaRD3KtwJngpqRiC4rs9M6EBm7jmSAesS7oZ1H4dzhe5uinBSJr3wN4M2hX7mZ1vL9yP8kR2wJ5qN6tB1m",
        "summary": "Decode Solana mainnet transaction",
        "description": "Decode a Solana mainnet tx signature into status, programs invoked, and SOL/SPL balance deltas",
        "example_output": {"ok": True, "route": "/v1/solana/tx-decode", "data": {"status": "SUCCESS", "fee_sol": 0.000005, "programs": []}},
    },
    "/v1/crypto/indicators": {
        "field": "symbol",
        "required": True,
        "extra_fields": {"interval": "Candle interval: 15m, 1h, 6h, 1d (default 1h)"},
        "field_desc": "Crypto ticker symbol (e.g. SOL, BTC, ETH, BONK)",
        "sample": "SOL",
        "summary": "Compute EMA9/21, RSI14 & MACD indicators",
        "description": "Live crypto OHLCV technical indicators (EMA9/21, RSI14, MACD, trend signal) via Coinbase/Kraken",
        "example_output": {"ok": True, "route": "/v1/crypto/indicators", "data": {"symbol": "SOL", "rsi_14": 54.2, "trend_signal": "BULLISH"}},
    },
    "/v1/solana/token-risk": {
        "field": "mint",
        "required": True,
        "field_desc": "Solana SPL token mint address (base58)",
        "sample": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
        "summary": "Check Solana SPL token rug & DEX liquidity risk",
        "description": "Real-time Solana SPL token rug-check + DEX liquidity/volume risk verdict for trading agents",
        "example_output": {"ok": True, "route": "/v1/solana/token-risk", "data": {"verdict": "SAFE", "safety_score": 88, "agent_action_hint": "ALLOW_SWAP"}},
    },
    "/v1/extract/clean-doc": {
        "field": "url",
        "required": True,
        "field_desc": "Public web page URL to extract as Markdown",
        "sample": "https://x402.org",
        "summary": "Extract clean Markdown from web URL",
        "description": "Token-efficient HTML-to-Markdown extraction for AI agents",
        "example_output": {"ok": True, "route": "/v1/extract/clean-doc", "data": {"word_count": 320, "markdown": "# Example"}},
    },
    "/v1/audit/web-geo": {
        "field": "url",
        "required": True,
        "field_desc": "Public HTTP/HTTPS URL to audit",
        "sample": "https://x402.org",
        "summary": "Audit web GEO/SEO & security headers",
        "description": "SEO, AI-discovery (llms.txt/JSON-LD), and security header audit for a public URL",
        "example_output": {"ok": True, "route": "/v1/audit/web-geo", "data": {"http_status": 200, "geo_seo_score": 85}},
    },
    "/v1/audit/github-repo": {
        "field": "repo_url",
        "required": True,
        "field_desc": "Public GitHub repository URL",
        "sample": "https://github.com/Merit-Systems/x402scan",
        "summary": "Inspect GitHub repo bounty health",
        "description": "Anti-honeypot, star-farming, and bounty-health inspection for a public GitHub repo",
        "example_output": {"ok": True, "route": "/v1/audit/github-repo", "data": {"repo": "owner/name", "verdict": "HEALTHY", "risk_flags": []}},
    },
    "/v1/defi/protocol-tvl": {
        "field": "protocol",
        "required": True,
        "extra_fields": {"chain": "Optional chain filter (e.g. Ethereum, Base, Arbitrum)"},
        "field_desc": "DeFiLlama protocol slug (e.g. aave, uniswap, eigenlayer, lido)",
        "sample": "aave",
        "summary": "Live DeFi protocol TVL & chain breakdown",
        "description": "Live DeFiLlama protocol TVL, 1d/7d deltas, borrowed/staking metrics, and top chain breakdown",
        "example_output": {"ok": True, "route": "/v1/defi/protocol-tvl", "data": {"slug": "aave", "total_tvl_usd": 13800000000}},
    },
    "/v1/evm/gas-oracle": {
        "field": "chain",
        "required": False,
        "field_desc": "EVM network: base, ethereum, arbitrum, optimism (default base)",
        "sample": "base",
        "summary": "Live EVM EIP-1559 gas & priority fee oracle",
        "description": "Real-time EVM base fee, 25/50/75th priority fees, recommended max fees, and congestion verdict",
        "example_output": {"ok": True, "route": "/v1/evm/gas-oracle", "data": {"chain": "base", "base_fee_gwei": 0.005, "congestion_verdict": "LOW"}},
    },
    "/v1/brand/check": {
        "field": "name",
        "required": True,
        "extra_fields": {
            "extensions": "Comma-separated domain TLDs (default com,ai,io,dev)",
            "platforms": "Comma-separated handles (default github,npm,pypi,reddit,bluesky,x,instagram,tiktok)",
        },
        "field_desc": "Candidate brand or product name to check across domains, handles, App Store, and trademarks",
        "sample": "neonforge",
        "summary": "Live brand name availability (RDAP, handles, App Store, trademarks)",
        "description": "Checks RDAP domain availability, public social handles, Apple App Store, and USPTO/WIPO trademark lookup links",
        "example_output": {"ok": True, "route": "/v1/brand/check", "data": {"normalized_slug": "neonforge", "domains": []}},
    },
}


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
            "version": "2.4.0",
            "description": "Pay-per-call Polymarket edge, Jupiter V6 quotes, DeFiLlama TVL, EVM gas oracle, Solana intelligence, and web audit APIs settled in USDC via PayAI x402.",
            "contact": contact,
            "x-guidance": (
                "Call paid endpoints via GET query param or POST JSON body. Unpaid calls return HTTP 402 with "
                "PAYMENT-REQUIRED header (Solana USDC, plus Base USDC when configured). /health and /llms.txt are free."
            ),
        },
        "servers": [{"url": base_url.rstrip("/")}],
        "paths": paths,
    }
