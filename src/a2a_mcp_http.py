"""Google A2A v1.0 Agent Card & Streamable HTTP MCP endpoint gated by x402 v2."""

from __future__ import annotations

import base64
import json
from typing import Any

from config import append_ledger
from mcp_bridge import TOOL_DISPATCH, TOOL_SPECS, handle_rpc
from openapi_spec import ROUTE_SPECS, format_usdc_str


def build_a2a_agent_card(cfg: dict[str, Any], base_url: str) -> dict[str, Any]:
    """Generate Google A2A v1.0 Agent Card JSON with 12 x402/MCP skills."""
    clean_base = base_url.rstrip("/")
    pricing = cfg.get("pricing_micro_usdc", {})
    route_by_name = {
        "solana_ping": "/v1/ping",
        "get_polymarket_edge": "/v1/polymarket/edge",
        "get_jupiter_quote": "/v1/solana/jupiter-quote",
        "audit_solana_whales": "/v1/solana/whale-holders",
        "audit_solana_wallet": "/v1/solana/wallet-intel",
        "get_solana_trending": "/v1/solana/trending",
        "decode_solana_tx": "/v1/solana/tx-decode",
        "compute_crypto_indicators": "/v1/crypto/indicators",
        "extract_clean_doc": "/v1/extract/clean-doc",
        "audit_solana_token_risk": "/v1/solana/token-risk",
        "audit_web_geo": "/v1/audit/web-geo",
        "audit_github_repo": "/v1/audit/github-repo",
    }
    skills: list[dict[str, Any]] = []
    for spec in TOOL_SPECS:
        name = str(spec["name"])
        route = route_by_name[name]
        amount_micro = int(pricing.get(route, 5000))
        skills.append(
            {
                "id": name,
                "name": str(ROUTE_SPECS[route]["summary"]),
                "description": spec["description"],
                "tags": ["solana", "x402", "usdc", "polymarket", "agent-intel"],
                "endpoint": f"{clean_base}{route}",
                "price_usdc": format_usdc_str(amount_micro),
                "inputSchema": spec["inputSchema"],
            }
        )
    return {
        "schemaVersion": "1.0",
        "humanReadableId": "neonforge/x402-alpha-agent",
        "agentVersion": "2.3.0",
        "name": str(cfg.get("service_name", "NeonForge x402 Node")),
        "description": "Pay-per-call Solana intelligence, Polymarket CLOB orderbook edge, Jupiter V6 quotes & web audits via x402 v2, HTTP MCP, and A2A.",
        "provider": {"name": "NeonForge", "url": "https://github.com/linhkinh4-hub/neonforge-x402-node"},
        "supportedInterfaces": [
            {"transport": "http", "protocol": "mcp-jsonrpc", "url": f"{clean_base}/mcp", "preferred": True},
            {"transport": "http", "protocol": "openapi-x402", "url": f"{clean_base}/openapi.json"},
        ],
        "capabilities": {
            "a2aVersion": "1.0",
            "mcpVersion": "2024-11-05",
            "x402Version": 2,
            "supportedMessageParts": ["text", "json"],
            "streamingSupported": False,
            "pushNotifications": False,
        },
        "skills": skills,
    }


def _execute_paid_mcp_call(
    req_id: Any,
    tool_name: str,
    args: dict[str, Any],
    headers: Any,
    x402_client: Any,
    cfg: dict[str, Any],
    base_url: str,
) -> tuple[int, dict[str, Any], dict[str, str]]:
    """Verify x402 payment header, execute MCP tool, settle USDC, and format JSON-RPC reply."""
    route, fn = TOOL_DISPATCH[tool_name]
    spec = ROUTE_SPECS[route]
    amount_micro = int(cfg["pricing_micro_usdc"].get(route, 5000))
    desc = str(spec["description"])
    payment_hdr = headers.get("PAYMENT-SIGNATURE") or headers.get("X-PAYMENT")
    if not payment_hdr:
        body_402, b64_hdr = x402_client.build_402_response(
            route,
            desc,
            amount_micro,
            base_url,
            method="POST",
            input_field=str(spec["field"]),
            field_desc=str(spec["field_desc"]),
            sample=str(spec["sample"]),
            example_output=spec["example_output"],
            required_field=bool(spec.get("required", True)),
        )
        append_ledger({"event": "402_mcp_challenge", "route": route, "tool": tool_name, "amount_micro_usdc": amount_micro})
        return 402, {"jsonrpc": "2.0", "id": req_id, "error": {"code": 402, "message": "Payment Required (x402 USDC)", "data": body_402}}, {"PAYMENT-REQUIRED": b64_hdr}

    reqs = x402_client.build_payment_requirements(route, desc, amount_micro, base_url)
    matched = x402_client.select_matching_requirement(payment_hdr, reqs)
    verify_res = x402_client.verify_payment(payment_hdr, matched)
    if not verify_res.get("isValid"):
        return 402, {"jsonrpc": "2.0", "id": req_id, "error": {"code": 402, "message": "Payment verification failed", "data": verify_res}}, {}
    result = fn(args)
    settle_res = x402_client.settle_payment(payment_hdr, matched)
    append_ledger({"event": "usdc_settled_mcp", "route": route, "tool": tool_name, "amount_micro_usdc": amount_micro, "tx": settle_res.get("transaction")})
    pay_resp_b64 = base64.b64encode(json.dumps(settle_res, separators=(",", ":")).encode("utf-8")).decode("ascii")
    rpc_ok = {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps({"ok": True, "data": result, "settlement": settle_res})}]}}
    return 200, rpc_ok, {"PAYMENT-RESPONSE": pay_resp_b64}


def handle_http_mcp_request(
    raw_body: str,
    headers: Any,
    x402_client: Any,
    cfg: dict[str, Any],
    base_url: str,
) -> tuple[int, dict[str, Any], dict[str, str]]:
    """Process one HTTP JSON-RPC 2.0 MCP call with x402 payment enforcement on tools/call."""
    try:
        msg = json.loads(raw_body or "{}")
    except json.JSONDecodeError as exc:
        return 400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Invalid JSON: {exc}"}}, {}
    if not isinstance(msg, dict):
        return 400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "JSON-RPC payload must be an object."}}, {}

    method = str(msg.get("method") or "")
    req_id = msg.get("id")
    if method == "notifications/initialized":
        return 202, {"ok": True}, {}
    if method in {"initialize", "tools/list"}:
        reply = handle_rpc(msg) or {}
        return 200, reply, {}
    if method != "tools/call":
        return 200, {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}, {}

    params = msg.get("params") or {}
    tool_name = str(params.get("name") or "")
    if tool_name not in TOOL_DISPATCH:
        return 200, {"jsonrpc": "2.0", "id": req_id, "result": {"isError": True, "content": [{"type": "text", "text": f"Unknown tool: {tool_name}"}]}}, {}
    try:
        return _execute_paid_mcp_call(req_id, tool_name, dict(params.get("arguments") or {}), headers, x402_client, cfg, base_url)
    except ValueError as exc:
        return 400, {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc)}}, {}
    except Exception as exc:
        return 502, {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}, {}
