"""Minimal stdlib JSON-RPC 2.0 stdio MCP bridge for NeonForge x402 tools."""

from __future__ import annotations

import json
import sys
from typing import Any, Callable

from analyzer_chain import audit_solana_wallet, decode_solana_tx, get_solana_trending, solana_ping
from analyzer_market import compute_crypto_indicators
from analyzer_repo import audit_github_repo
from analyzer_solana import audit_solana_token_risk
from analyzer_web import audit_web_geo, extract_clean_doc
from config import load_config

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "solana_ping",
        "description": "Connectivity ping returning live Solana mainnet slot & UTC time (0.001 USDC x402).",
        "inputSchema": {"type": "object", "properties": {"echo": {"type": "string", "description": "Optional echo string"}}},
    },
    {
        "name": "audit_solana_wallet",
        "description": "Inspect Solana wallet SOL/USDC balances, ATA existence, SPL count & activity tier (0.005 USDC x402).",
        "inputSchema": {"type": "object", "properties": {"address": {"type": "string", "description": "Solana wallet public key"}}, "required": ["address"]},
    },
    {
        "name": "get_solana_trending",
        "description": "Live DexScreener top boosted Solana tokens with liquidity & 24h volume (0.005 USDC x402).",
        "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "description": "Number of tokens (1-15)"}}},
    },
    {
        "name": "decode_solana_tx",
        "description": "Decode a Solana mainnet tx signature into status, programs & balance deltas (0.005 USDC x402).",
        "inputSchema": {"type": "object", "properties": {"signature": {"type": "string", "description": "Solana tx signature"}}, "required": ["signature"]},
    },
    {
        "name": "compute_crypto_indicators",
        "description": "Live crypto EMA9/21, RSI14 & MACD indicators via Coinbase/Kraken (0.005 USDC x402).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "description": "Ticker symbol e.g. SOL, BTC, ETH"},
                "interval": {"type": "string", "description": "Candle interval: 15m, 1h, 6h, 1d"},
            },
            "required": ["symbol"],
        },
    },
    {
        "name": "extract_clean_doc",
        "description": "Convert a public webpage into compact token-efficient Markdown + links (0.005 USDC x402).",
        "inputSchema": {"type": "object", "properties": {"url": {"type": "string", "description": "Public http/https URL"}}, "required": ["url"]},
    },
    {
        "name": "audit_solana_token_risk",
        "description": "Live Solana SPL token RugCheck + DexScreener liquidity/sell-pressure risk verdict (0.01 USDC x402).",
        "inputSchema": {"type": "object", "properties": {"mint": {"type": "string", "description": "Solana SPL token mint address"}}, "required": ["mint"]},
    },
    {
        "name": "audit_web_geo",
        "description": "Audit a public URL for SEO, AI-search GEO (llms.txt/JSON-LD), and security headers (0.01 USDC x402).",
        "inputSchema": {"type": "object", "properties": {"url": {"type": "string", "description": "Public http/https URL"}}, "required": ["url"]},
    },
    {
        "name": "audit_github_repo",
        "description": "Inspect a public GitHub repo for star-farming, synthetic mirrors, and bounty health (0.015 USDC x402).",
        "inputSchema": {"type": "object", "properties": {"repo_url": {"type": "string", "description": "GitHub URL https://github.com/owner/repo"}}, "required": ["repo_url"]},
    },
]

TOOL_DISPATCH: dict[str, tuple[str, Callable[[dict[str, Any]], dict[str, Any]]]] = {
    "solana_ping": ("/v1/ping", lambda a: solana_ping(str(a.get("echo") or ""))),
    "audit_solana_wallet": ("/v1/solana/wallet-intel", lambda a: audit_solana_wallet(str(a.get("address") or ""))),
    "get_solana_trending": ("/v1/solana/trending", lambda a: get_solana_trending(int(a.get("limit") or 10))),
    "decode_solana_tx": ("/v1/solana/tx-decode", lambda a: decode_solana_tx(str(a.get("signature") or ""))),
    "compute_crypto_indicators": ("/v1/crypto/indicators", lambda a: compute_crypto_indicators(str(a.get("symbol") or ""), str(a.get("interval") or "1h"))),
    "extract_clean_doc": ("/v1/extract/clean-doc", lambda a: extract_clean_doc(str(a.get("url") or ""))),
    "audit_solana_token_risk": ("/v1/solana/token-risk", lambda a: audit_solana_token_risk(str(a.get("mint") or ""))),
    "audit_web_geo": ("/v1/audit/web-geo", lambda a: audit_web_geo(str(a.get("url") or ""))),
    "audit_github_repo": ("/v1/audit/github-repo", lambda a: audit_github_repo(str(a.get("repo_url") or ""))),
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
                "serverInfo": {"name": "neonforge-x402-mcp", "version": "2.1.0"},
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
