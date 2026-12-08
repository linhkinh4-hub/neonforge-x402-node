"""NeonForge x402 HTTP server: 15 Solana/DeFi/EVM, brand & web audit endpoints (x402 v2 + RapidAPI/Zyla)."""

from __future__ import annotations

import argparse
import base64
import json
import logging
import os
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

from a2a_mcp_http import build_a2a_agent_card, handle_http_mcp_request
from analyzer_alpha import audit_solana_whales, get_jupiter_quote, get_polymarket_edge
from analyzer_brand import check_brand_availability
from analyzer_chain import audit_solana_wallet, decode_solana_tx, get_solana_trending, solana_ping
from analyzer_defi import get_defi_protocol_tvl, get_evm_gas_oracle
from analyzer_market import compute_crypto_indicators
from analyzer_repo import audit_github_repo
from analyzer_solana import audit_solana_token_risk
from analyzer_web import audit_web_geo, extract_clean_doc
from config import append_ledger, load_config, read_recent_ledger
from gateway_bridge import build_gateway_openapi_30, execute_gateway_route
from near_ai_worker import handle_near_ai_webhook, start_near_ai_poller_if_configured
from openapi_spec import FAVICON_SVG, ROUTE_SPECS, build_openapi_spec, format_usdc_str
from telegram_bot import handle_telegram_webhook, register_telegram_webhook_if_configured
from terminal_ui import get_cached_radar, get_cached_token_preview, render_alpha_terminal_html
from ui_catalog import build_catalog
from x402_protocol import PayAIFacilitatorClient

LOGGER = logging.getLogger("x402-node.server")
CORS_EXPOSE = "PAYMENT-REQUIRED, PAYMENT-RESPONSE, X-PAYMENT-RESPONSE"

ROUTE_HANDLERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "/v1/ping": lambda body: solana_ping(str(body.get("echo") or "")),
    "/v1/polymarket/edge": lambda body: get_polymarket_edge(int(body.get("limit") or 6), str(body.get("query") or "")),
    "/v1/solana/jupiter-quote": lambda body: get_jupiter_quote(
        str(body.get("input_mint") or ""),
        str(body.get("output_mint") or "USDC"),
        int(body.get("amount") or 1_000_000_000),
        int(body.get("slippage_bps") or 50),
    ),
    "/v1/solana/whale-holders": lambda body: audit_solana_whales(str(body.get("mint") or "")),
    "/v1/solana/wallet-intel": lambda body: audit_solana_wallet(str(body.get("address") or "")),
    "/v1/solana/trending": lambda body: get_solana_trending(int(body.get("limit") or 10)),
    "/v1/solana/tx-decode": lambda body: decode_solana_tx(str(body.get("signature") or "")),
    "/v1/crypto/indicators": lambda body: compute_crypto_indicators(str(body.get("symbol") or ""), str(body.get("interval") or "1h")),
    "/v1/solana/token-risk": lambda body: audit_solana_token_risk(str(body.get("mint") or "")),
    "/v1/extract/clean-doc": lambda body: extract_clean_doc(str(body.get("url") or "")),
    "/v1/audit/web-geo": lambda body: audit_web_geo(str(body.get("url") or "")),
    "/v1/audit/github-repo": lambda body: audit_github_repo(str(body.get("repo_url") or "")),
    "/v1/defi/protocol-tvl": lambda body: get_defi_protocol_tvl(str(body.get("protocol") or ""), str(body.get("chain") or "")),
    "/v1/evm/gas-oracle": lambda body: get_evm_gas_oracle(str(body.get("chain") or "base")),
    "/v1/brand/check": lambda body: check_brand_availability(str(body.get("name") or ""), str(body.get("extensions") or "com,ai,io,dev"), str(body.get("platforms") or "github,npm,pypi,reddit,bluesky,x,instagram,tiktok")),
}


class X402RequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler enforcing x402 v2 Solana/Base USDC payment on paid routes."""

    server: "X402Server"

    def log_message(self, fmt: str, *args: Any) -> None:
        LOGGER.info("%s - %s", self.address_string(), fmt % args)

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Expose-Headers", CORS_EXPOSE)

    def _send_bytes(self, code: int, content_type: str, raw: bytes, extra_headers: dict[str, str] | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self._send_cors_headers()
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _send_json(self, code: int, payload: dict[str, Any], extra_headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        self._send_bytes(code, "application/json; charset=utf-8", raw, extra_headers)

    def _send_text(self, code: int, content_type: str, text: str) -> None:
        self._send_bytes(code, f"{content_type}; charset=utf-8", text.encode("utf-8"))

    def _req_base_url(self) -> str:
        host = (self.headers.get("Host") or "").strip()
        if host:
            fwd_proto = (self.headers.get("X-Forwarded-Proto") or "").strip().lower()
            is_https = fwd_proto == "https" or host.endswith((".onrender.com", ".fly.dev", ".trycloudflare.com"))
            return f"{'https' if is_https else 'http'}://{host}"
        return self.server.base_url

    def _extract_input(self, method: str) -> dict[str, Any]:
        if method == "GET":
            query = urllib.parse.urlsplit(self.path).query
            parsed = urllib.parse.parse_qs(query, keep_blank_values=False)
            return {k: v[0] for k, v in parsed.items() if v}
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(min(length, 65536)).decode("utf-8") if length > 0 else "{}"
        parsed_json = json.loads(raw_body or "{}")
        if not isinstance(parsed_json, dict):
            raise ValueError("JSON request body must be an object.")
        return parsed_json

    def _handle_paid_route(self, path: str, method: str) -> None:
        gw_res = execute_gateway_route(self.headers, path, method, self._extract_input, ROUTE_HANDLERS)
        if gw_res is not None:
            self._send_json(gw_res[0], gw_res[1])
            return
        spec = ROUTE_SPECS[path]
        field = str(spec["field"])
        is_required = bool(spec.get("required", True))
        desc = str(spec["description"])
        cfg = self.server.node_config
        base_url = self._req_base_url()
        amount_micro = int(cfg["pricing_micro_usdc"].get(path, 5000))

        payment_hdr = self.headers.get("PAYMENT-SIGNATURE") or self.headers.get("X-PAYMENT")
        if not payment_hdr:
            body_402, b64_hdr = self.server.x402.build_402_response(
                path,
                desc,
                amount_micro,
                base_url,
                method=method,
                input_field=field,
                field_desc=str(spec["field_desc"]),
                sample=str(spec["sample"]),
                example_output=spec["example_output"],
                required_field=is_required,
            )
            append_ledger({"event": "402_challenge", "method": method, "route": path, "amount_micro_usdc": amount_micro})
            self._send_json(402, body_402, {"PAYMENT-REQUIRED": b64_hdr})
            return

        try:
            req_json = self._extract_input(method)
            if is_required and not req_json.get(field):
                self._send_json(400, {"error": f"Missing required field '{field}'"})
                return
            reqs = self.server.x402.build_payment_requirements(path, desc, amount_micro, base_url)
            matched = self.server.x402.select_matching_requirement(payment_hdr, reqs)
            verify_res = self.server.x402.verify_payment(payment_hdr, matched)
            if not verify_res.get("isValid"):
                self._send_json(402, {"error": "Payment verification failed", "detail": verify_res})
                return
            result = ROUTE_HANDLERS[path](req_json)
            settle_res = self.server.x402.settle_payment(payment_hdr, matched)
            append_ledger({"event": "usdc_settled", "method": method, "route": path, "amount_micro_usdc": amount_micro, "tx": settle_res.get("transaction")})
            pay_resp_b64 = base64.b64encode(json.dumps(settle_res, separators=(",", ":")).encode("utf-8")).decode("ascii")
            self._send_json(200, {"ok": True, "route": path, "data": result, "settlement": settle_res}, {"PAYMENT-RESPONSE": pay_resp_b64})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            LOGGER.exception("%s %s failed", method, path)
            self._send_json(502, {"error": str(exc)})

    def do_HEAD(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in {"/favicon.svg", "/favicon.ico"}:
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml")
            self.send_header("Content-Length", str(len(FAVICON_SVG.encode("utf-8"))))
            self._send_cors_headers()
            self.end_headers()
        elif path in {"/", "/health", "/openapi.json", "/rapidapi-openapi.json", "/.well-known/x402", "/.well-known/agent.json", "/.well-known/agent-card.json", "/v1/catalog", "/llms.txt"}:
            self.send_response(200)
            self._send_cors_headers()
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._send_cors_headers()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, PAYMENT-SIGNATURE, X-PAYMENT, X-Telegram-Bot-Api-Secret-Token, X-RapidAPI-Proxy-Secret, X-Zyla-Proxy-Secret, X-NeonForge-Gateway-Secret")
        self.end_headers()

    def _serve_preview_api(self, path: str) -> None:
        if path == "/api/preview/radar":
            self._send_json(200, get_cached_radar())
            return
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        mint = (query.get("mint") or [""])[0]
        try:
            self._send_json(200, get_cached_token_preview(mint))
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            self._send_json(502, {"error": str(exc)})

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in ROUTE_HANDLERS:
            self._handle_paid_route(path, "GET")
            return
        if path in {"/api/preview/radar", "/api/preview/token"}:
            self._serve_preview_api(path)
            return
        cfg = self.server.node_config
        base_url = self._req_base_url()
        evm_pay_to = self.server.x402.pay_to_evm
        if path == "/":
            self._send_text(200, "text/html", render_alpha_terminal_html(cfg, evm_pay_to, read_recent_ledger(8)))
        elif path == "/health":
            self._send_json(200, {"status": "ok", "solana_pay_to": cfg["pay_to_solana"], "evm_pay_to": evm_pay_to, "facilitator_url": cfg["facilitator_url"], "endpoints": len(ROUTE_HANDLERS)})
        elif path == "/openapi.json":
            self._send_json(200, build_openapi_spec(cfg, base_url))
        elif path == "/rapidapi-openapi.json":
            bundle = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("bundle") or ["all"])[0]
            self._send_json(200, build_gateway_openapi_30(cfg, base_url, bundle))
        elif path in {"/favicon.svg", "/favicon.ico"}:
            self._send_bytes(200, "image/svg+xml", FAVICON_SVG.encode("utf-8"))
        elif path in {"/.well-known/x402", "/v1/catalog"}:
            self._send_json(200, build_catalog(cfg, base_url, evm_pay_to))
        elif path in {"/.well-known/agent.json", "/.well-known/agent-card.json"}:
            self._send_json(200, build_a2a_agent_card(cfg, base_url))
        elif path == "/llms.txt":
            lines = [f"# {cfg.get('service_name')}", f"OpenAPI: {base_url}/openapi.json", f"A2A: {base_url}/.well-known/agent.json", f"MCP: {base_url}/mcp", f"PayTo (Solana USDC): {cfg['pay_to_solana']}"]
            if evm_pay_to:
                lines.append(f"PayTo (Base USDC): {evm_pay_to}")
            lines += [f"- GET|POST {p}: {format_usdc_str(int(cfg['pricing_micro_usdc'].get(p, 5000)))} USDC — {s['description']}" for p, s in ROUTE_SPECS.items()]
            self._send_text(200, "text/plain", "\n".join(lines) + "\n")
        else:
            self._send_json(404, {"error": f"Unknown GET route: {path}"})

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/mcp":
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(min(length, 65536)).decode("utf-8") if length > 0 else "{}"
            code, body, hdrs = handle_http_mcp_request(raw_body, self.headers, self.server.x402, self.server.node_config, self._req_base_url())
            self._send_json(code, body, hdrs)
            return
        if path == "/webhook/telegram":
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(min(length, 65536)).decode("utf-8") if length > 0 else "{}"
            code, body = handle_telegram_webhook(raw_body, self.headers)
            self._send_json(code, body)
            return
        if path == "/webhook/near-ai":
            length = int(self.headers.get("Content-Length", "0"))
            raw_bytes = self.rfile.read(min(length, 262144)) if length > 0 else b"{}"
            code, body = handle_near_ai_webhook(raw_bytes, self.headers)
            self._send_json(code, body)
            return
        if path not in ROUTE_HANDLERS:
            self._send_json(404, {"error": f"Unknown POST route: {path}"})
            return
        self._handle_paid_route(path, "POST")


class X402Server(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying node configuration and PayAI facilitator client."""

    def __init__(self, server_address: tuple[str, int], node_config: dict[str, Any]) -> None:
        self.node_config = node_config
        self.x402 = PayAIFacilitatorClient(node_config)
        super().__init__(server_address, X402RequestHandler)
        host, port = self.server_address[:2]
        self.base_url = f"http://{host}:{port}"


def main() -> None:
    """CLI entrypoint to run the x402 HTTP server."""
    default_port = int(os.environ.get("PORT", "8787"))
    default_host = os.environ.get("HOST", "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
    parser = argparse.ArgumentParser(description="NeonForge x402 Solana/Base USDC Server")
    parser.add_argument("--host", default=default_host)
    parser.add_argument("--port", type=int, default=default_port)
    args = parser.parse_args()

    cfg = load_config()
    srv = X402Server((args.host, args.port), cfg)
    LOGGER.info("Listening on %s (Solana payTo=%s, EVM=%s)", srv.base_url, cfg["pay_to_solana"], srv.x402.pay_to_evm)
    ext_url = (os.environ.get("RENDER_EXTERNAL_URL") or "").strip()
    if not ext_url and os.environ.get("RENDER"):
        ext_url = "https://neonforge-x402-node.onrender.com"
    if ext_url:
        threading.Thread(target=register_telegram_webhook_if_configured, args=(ext_url,), daemon=True).start()
    start_near_ai_poller_if_configured()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("Shutting down x402 server.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
