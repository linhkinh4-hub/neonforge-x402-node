"""Minimal stdlib JSON-RPC 2.0 stdio MCP bridge for NeonForge x402 tools."""

from __future__ import annotations

import json
import sys
from typing import Any

from analyzer_repo import audit_github_repo
from analyzer_solana import audit_solana_token_risk
from analyzer_web import audit_web_geo, extract_clean_doc
from config import load_config

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "audit_web_geo",
        "description": "Audit a public URL for SEO, AI-search GEO (llms.txt/JSON-LD), and security headers (0.02 USDC x402).",
        "inputSchema": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "Public http/https URL"}},
            "required": ["url"],
        },
    },
    {
        "name": "audit_github_repo",
        "description": "Inspect a public GitHub repo for star-farming, synthetic mirrors, and bounty health (0.03 USDC x402).",
        "inputSchema": {
            "type": "object",
            "properties": {"repo_url": {"type": "string", "description": "GitHub URL https://github.com/owner/repo"}},
            "required": ["repo_url"],
        },
    },
    {
        "name": "extract_clean_doc",
        "description": "Convert a public webpage into compact token-efficient Markdown + links (0.02 USDC x402).",
        "inputSchema": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "Public http/https URL"}},
            "required": ["url"],
        },
    },
    {
        "name": "audit_solana_token_risk",
        "description": "Live Solana SPL token RugCheck + DexScreener liquidity/sell-pressure risk verdict (0.02 USDC x402).",
        "inputSchema": {
            "type": "object",
            "properties": {"mint": {"type": "string", "description": "Solana SPL token mint address"}},
            "required": ["mint"],
        },
    },
]


def _run_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Dispatch a local MCP tool call and attach x402 pricing metadata."""
    cfg = load_config()
    if name == "audit_web_geo":
        data = audit_web_geo(str(args.get("url") or ""))
        price = cfg["pricing_micro_usdc"]["/v1/audit/web-geo"]
    elif name == "audit_github_repo":
        data = audit_github_repo(str(args.get("repo_url") or ""))
        price = cfg["pricing_micro_usdc"]["/v1/audit/github-repo"]
    elif name == "extract_clean_doc":
        data = extract_clean_doc(str(args.get("url") or ""))
        price = cfg["pricing_micro_usdc"]["/v1/extract/clean-doc"]
    elif name == "audit_solana_token_risk":
        data = audit_solana_token_risk(str(args.get("mint") or ""))
        price = cfg["pricing_micro_usdc"]["/v1/solana/token-risk"]
    else:
        raise ValueError(f"Unknown tool: {name}")
    return {
        "x402_pricing": {"asset": "USDC", "network": "solana", "amount_micro_usdc": price, "pay_to": cfg["pay_to_solana"]},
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
                "serverInfo": {"name": "neonforge-x402-mcp", "version": "1.0.0"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOL_SPECS}}
    if method == "tools/call":
        name = str(params.get("name") or "")
        args = params.get("arguments") or {}
        try:
            payload = _run_tool(name, args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"isError": True, "content": [{"type": "text", "text": str(exc)}]},
            }
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    """Read newline-delimited JSON-RPC messages from stdin and write responses to stdout."""
    for line in sys.stdin:
        stripped = line.strip()
        if not stripped:
            continue
        try:
            msg = json.loads(stripped)
            resp = handle_rpc(msg)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
