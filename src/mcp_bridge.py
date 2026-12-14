"""Minimal stdlib JSON-RPC 2.0 stdio MCP bridge for NeonForge x402 tools."""

from __future__ import annotations

import json
import sys
from typing import Any, Callable

from analyzer_alpha import audit_solana_whales, get_jupiter_quote, get_polymarket_edge
from analyzer_brand import check_brand_availability
from analyzer_bundles import build_solana_token_dossier, build_web_security_geo_dossier
from analyzer_chain import audit_solana_wallet, decode_solana_tx, get_solana_trending, solana_ping
from analyzer_defi import get_defi_protocol_tvl, get_evm_gas_oracle
from analyzer_market import compute_crypto_indicators
from analyzer_repo import audit_github_repo
from analyzer_security import audit_ssl_and_headers, detect_web_tech_stack, inspect_dns_domain
from analyzer_solana import audit_solana_token_risk
from analyzer_web import audit_web_geo, extract_clean_doc
from config import load_config

TOOL_SPECS: list[dict[str, Any]] = [
    {"name": "solana_ping", "description": "Connectivity ping returning live Solana mainnet slot & UTC time (0.001 USDC x402).", "inputSchema": {"type": "object", "properties": {"echo": {"type": "string", "description": "Optional echo string"}}}},
    {"name": "get_polymarket_edge", "description": "Live Polymarket CLOB orderbook spread_bps, top-5 USD depth & bid/ask imbalance (0.015 USDC x402).", "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}}}},
    {"name": "get_jupiter_quote", "description": "Live Jupiter V6 swap quote, DEX route hops & price impact verdict (0.005 USDC x402).", "inputSchema": {"type": "object", "properties": {"input_mint": {"type": "string"}, "output_mint": {"type": "string"}, "amount": {"type": "integer"}, "slippage_bps": {"type": "integer"}}, "required": ["input_mint"]}},
    {"name": "audit_solana_whales", "description": "Top-20 Solana SPL holder concentration & insider risk verdict (0.01 USDC x402).", "inputSchema": {"type": "object", "properties": {"mint": {"type": "string"}}, "required": ["mint"]}},
    {"name": "audit_solana_wallet", "description": "Inspect Solana wallet SOL/USDC balances, ATA existence, SPL count & tier (0.005 USDC x402).", "inputSchema": {"type": "object", "properties": {"address": {"type": "string"}}, "required": ["address"]}},
    {"name": "get_solana_trending", "description": "Live DexScreener top boosted Solana tokens with liquidity & 24h volume (0.005 USDC x402).", "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer"}}}},
    {"name": "decode_solana_tx", "description": "Decode a Solana mainnet tx signature into status, programs & balance deltas (0.005 USDC x402).", "inputSchema": {"type": "object", "properties": {"signature": {"type": "string"}}, "required": ["signature"]}},
    {"name": "compute_crypto_indicators", "description": "Live crypto EMA9/21, RSI14 & MACD indicators via Coinbase/Kraken (0.005 USDC x402).", "inputSchema": {"type": "object", "properties": {"symbol": {"type": "string"}, "interval": {"type": "string"}}, "required": ["symbol"]}},
    {"name": "extract_clean_doc", "description": "Convert a public webpage into compact token-efficient Markdown + links (0.005 USDC x402).", "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"name": "audit_solana_token_risk", "description": "Live Solana SPL token RugCheck + DexScreener liquidity/sell-pressure verdict (0.01 USDC x402).", "inputSchema": {"type": "object", "properties": {"mint": {"type": "string"}}, "required": ["mint"]}},
    {"name": "audit_web_geo", "description": "Audit a public URL for SEO, AI-search GEO (llms.txt/JSON-LD) & security headers (0.01 USDC x402).", "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"name": "audit_github_repo", "description": "Inspect a public GitHub repo for star-farming, synthetic mirrors & bounty health (0.015 USDC x402).", "inputSchema": {"type": "object", "properties": {"repo_url": {"type": "string"}}, "required": ["repo_url"]}},
    {"name": "get_defi_protocol_tvl", "description": "Live DeFiLlama protocol TVL, 1d/7d change & top chain breakdown (0.002 USDC x402).", "inputSchema": {"type": "object", "properties": {"protocol": {"type": "string"}, "chain": {"type": "string"}}, "required": ["protocol"]}},
    {"name": "get_evm_gas_oracle", "description": "Live EVM EIP-1559 base fee, slow/standard/fast priority fees & congestion verdict (0.001 USDC x402).", "inputSchema": {"type": "object", "properties": {"chain": {"type": "string"}}}},
    {"name": "check_brand_availability", "description": "Live brand name check across RDAP domains, public social handles, App Store & trademarks (0.005 USDC x402).", "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}, "extensions": {"type": "string"}, "platforms": {"type": "string"}}, "required": ["name"]}},
    {"name": "audit_ssl_and_headers", "description": "Inspect TLS certificate expiry/SANs and 8 HTTP security headers with A+-F grade (0.005 USDC x402).", "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"name": "detect_web_tech_stack", "description": "Fingerprint CDN, hosting, frontend/CMS stack, analytics & crawl files (0.005 USDC x402).", "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"name": "inspect_dns_domain", "description": "Query DNS-over-HTTPS A/AAAA/MX/NS/TXT records, SPF/DMARC posture, and RDAP (0.005 USDC x402).", "inputSchema": {"type": "object", "properties": {"domain": {"type": "string", "description": "Public domain name (e.g. example.com)"}}, "required": ["domain"]}},
    {"name": "get_solana_token_dossier", "description": "Use this BEFORE swapping or sniping any Solana SPL token: runs full RugCheck safety score, DEX liquidity/buy-sell pressure, top-20 whale concentration, and live Jupiter V6 USDC exit quote in one call (0.15 USDC x402).", "inputSchema": {"type": "object", "properties": {"mint": {"type": "string", "description": "Solana SPL token mint address (base58)"}}, "required": ["mint"]}},
    {"name": "get_web_security_geo_dossier", "description": "Use this to run a complete security, infrastructure & AI-readiness audit of any public website/domain: combines TLS cert & HTTP header A+-F grade, CDN/framework stack, DNS/SPF/DMARC/RDAP, and llms.txt/JSON-LD GEO score in one call (0.20 USDC x402).", "inputSchema": {"type": "object", "properties": {"url": {"type": "string", "description": "Public domain or HTTPS URL (e.g. https://x402.org)"}}, "required": ["url"]}},
]

TOOL_DISPATCH: dict[str, tuple[str, Callable[[dict[str, Any]], dict[str, Any]]]] = {
    "solana_ping": ("/v1/ping", lambda a: solana_ping(str(a.get("echo") or ""))),
    "get_polymarket_edge": ("/v1/polymarket/edge", lambda a: get_polymarket_edge(int(a.get("limit") or 6), str(a.get("query") or ""))),
    "get_jupiter_quote": ("/v1/solana/jupiter-quote", lambda a: get_jupiter_quote(str(a.get("input_mint") or ""), str(a.get("output_mint") or "USDC"), int(a.get("amount") or 1_000_000_000), int(a.get("slippage_bps") or 50))),
    "audit_solana_whales": ("/v1/solana/whale-holders", lambda a: audit_solana_whales(str(a.get("mint") or ""))),
    "audit_solana_wallet": ("/v1/solana/wallet-intel", lambda a: audit_solana_wallet(str(a.get("address") or ""))),
    "get_solana_trending": ("/v1/solana/trending", lambda a: get_solana_trending(int(a.get("limit") or 10))),
    "decode_solana_tx": ("/v1/solana/tx-decode", lambda a: decode_solana_tx(str(a.get("signature") or ""))),
    "compute_crypto_indicators": ("/v1/crypto/indicators", lambda a: compute_crypto_indicators(str(a.get("symbol") or ""), str(a.get("interval") or "1h"))),
    "extract_clean_doc": ("/v1/extract/clean-doc", lambda a: extract_clean_doc(str(a.get("url") or ""))),
    "audit_solana_token_risk": ("/v1/solana/token-risk", lambda a: audit_solana_token_risk(str(a.get("mint") or ""))),
    "audit_web_geo": ("/v1/audit/web-geo", lambda a: audit_web_geo(str(a.get("url") or ""))),
    "audit_github_repo": ("/v1/audit/github-repo", lambda a: audit_github_repo(str(a.get("repo_url") or ""))),
    "get_defi_protocol_tvl": ("/v1/defi/protocol-tvl", lambda a: get_defi_protocol_tvl(str(a.get("protocol") or ""), str(a.get("chain") or ""))),
    "get_evm_gas_oracle": ("/v1/evm/gas-oracle", lambda a: get_evm_gas_oracle(str(a.get("chain") or "base"))),
    "check_brand_availability": ("/v1/brand/check", lambda a: check_brand_availability(str(a.get("name") or ""), str(a.get("extensions") or "com,ai,io,dev"), str(a.get("platforms") or "github,npm,pypi,reddit,bluesky,x,instagram,tiktok"))),
    "audit_ssl_and_headers": ("/v1/security/ssl-headers", lambda a: audit_ssl_and_headers(str(a.get("url") or ""))),
    "detect_web_tech_stack": ("/v1/web/tech-stack", lambda a: detect_web_tech_stack(str(a.get("url") or ""))),
    "inspect_dns_domain": ("/v1/dns/domain-intel", lambda a: inspect_dns_domain(str(a.get("domain") or ""))),
    "get_solana_token_dossier": ("/v1/bundle/solana-token-dossier", lambda a: build_solana_token_dossier(str(a.get("mint") or ""))),
    "get_web_security_geo_dossier": ("/v1/bundle/web-security-geo-dossier", lambda a: build_web_security_geo_dossier(str(a.get("url") or ""))),
}


def _run_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Dispatch a local MCP tool call and attach x402 pricing metadata."""
    if name not in TOOL_DISPATCH:
        raise ValueError(f"Unknown tool: {name}")
    cfg = load_config()
    route, fn = TOOL_DISPATCH[name]
    data = fn(args)
    price = cfg["pricing_micro_usdc"][route]
    return {
        "x402_pricing": {"asset": "USDC", "network": cfg["network_v2"], "amount_micro_usdc": price, "pay_to": cfg["pay_to_solana"]},
        "result": data,
    }


def handle_rpc(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 MCP message and return response dict (or None for notifications)."""
    req_id = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "neonforge-x402-mcp", "version": "2.5.0"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOL_SPECS}}
    if method == "tools/call":
        try:
            res = _run_tool(str(params.get("name", "")), dict(params.get("arguments") or {}))
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(res, indent=2)}]}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": req_id, "result": {"isError": True, "content": [{"type": "text", "text": str(exc)}]}}
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    """Run blocking stdio JSON-RPC 2.0 loop for MCP hosts."""
    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        try:
            msg = json.loads(text)
            reply = handle_rpc(msg)
            if reply is not None:
                sys.stdout.write(json.dumps(reply) + "\n")
                sys.stdout.flush()
        except Exception as exc:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
