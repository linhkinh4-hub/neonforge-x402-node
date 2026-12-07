"""NeonForge x402 HTTP server: x402 v2 Solana/Base USDC API + OpenAPI 3.1 + telemetry UI."""

from __future__ import annotations

import argparse
import base64
import html
import json
import logging
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

from analyzer_repo import audit_github_repo
from analyzer_solana import audit_solana_token_risk
from analyzer_web import audit_web_geo, extract_clean_doc
from config import append_ledger, load_config, read_recent_ledger
from openapi_spec import FAVICON_SVG, ROUTE_SPECS, build_openapi_spec
from x402_protocol import PayAIFacilitatorClient

LOGGER = logging.getLogger("x402-node.server")
CORS_EXPOSE = "PAYMENT-REQUIRED, PAYMENT-RESPONSE, X-PAYMENT-RESPONSE"

ROUTE_HANDLERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "/v1/audit/web-geo": lambda body: audit_web_geo(str(body.get("url") or "")),
    "/v1/audit/github-repo": lambda body: audit_github_repo(str(body.get("repo_url") or "")),
    "/v1/extract/clean-doc": lambda body: extract_clean_doc(str(body.get("url") or "")),
    "/v1/solana/token-risk": lambda body: audit_solana_token_risk(str(body.get("mint") or "")),
}


def _build_catalog(cfg: dict[str, Any], base_url: str, evm_pay_to: str | None) -> dict[str, Any]:
    """Generate machine-readable x402 v2 service catalog for agent discovery."""
    pricing = cfg.get("pricing_micro_usdc", {})
    clean_base = base_url.rstrip("/")
    services = []
    for path, spec in ROUTE_SPECS.items():
        amount = int(pricing.get(path, 20000))
        field = str(spec["field"])
        services.append(
            {
                "endpoint": path,
                "methods": ["GET", "POST"],
                "description": spec["description"],
                "input_schema": {"type": "object", "required": [field], "properties": {field: {"type": "string"}}},
                "price_micro_usdc": amount,
                "price_usdc": round(amount / 1_000_000, 6),
                "network": cfg.get("network_v2", "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp"),
                "asset": cfg.get("asset_mint"),
                "pay_to": cfg.get("pay_to_solana"),
                "facilitator": cfg.get("facilitator_url"),
            }
        )
    return {
        "name": cfg.get("service_name", "NeonForge x402 Node"),
        "version": 1,
        "x402Version": 2,
        "base_url": clean_base,
        "openapi": f"{clean_base}/openapi.json",
        "solana_pay_to": cfg.get("pay_to_solana"),
        "evm_pay_to": evm_pay_to,
        "facilitator_url": cfg.get("facilitator_url"),
        "resources": [f"{clean_base}{path}" for path in ROUTE_SPECS],
        "services": services,
    }


def _render_dashboard_html(cfg: dict[str, Any], evm_pay_to: str | None) -> str:
    """Render minimal dark-theme HTML telemetry & x402 endpoint overview."""
    events = read_recent_ledger(12)
    rows = "".join(
        f"<tr><td>{html.escape(str(e.get('ts', '')))}</td>"
        f"<td>{html.escape(str(e.get('event', '')))}</td>"
        f"<td>{html.escape(str(e.get('route', '')))}</td>"
        f"<td>{html.escape(str(e.get('amount_micro_usdc', e.get('target', ''))))}</td></tr>"
        for e in events
    ) or "<tr><td colspan='4'>No x402 events recorded yet.</td></tr>"
    endpoints = "".join(
        f"<li><code>GET|POST {html.escape(p)}</code> — {int(cfg['pricing_micro_usdc'].get(p, 20000))/1e6:.4f} USDC: {html.escape(str(s['description']))}</li>"
        for p, s in ROUTE_SPECS.items()
    )
    evm_part = f" | Base EVM: <code>{html.escape(evm_pay_to)}</code>" if evm_pay_to else ""
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<link rel='icon' type='image/svg+xml' href='/favicon.svg'>"
        f"<title>{html.escape(str(cfg.get('service_name', 'NeonForge x402')))}</title>"
        "<style>body{font-family:system-ui;background:#0f172a;color:#e2e8f0;max-width:860px;margin:2rem auto;padding:0 1rem}"
        "code{background:#1e293b;padding:2px 6px;border-radius:4px}table{width:100%;border-collapse:collapse;margin-top:1rem}"
        "th,td{border:1px solid #334155;padding:6px 10px;text-align:left;font-size:.9rem}a{color:#38bdf8}</style></head><body>"
        f"<h1>{html.escape(str(cfg.get('service_name', 'NeonForge x402 Node')))}</h1>"
        f"<p>Solana USDC: <code>{html.escape(cfg['pay_to_solana'])}</code>{evm_part} | Facilitator: <code>{html.escape(cfg['facilitator_url'])}</code></p>"
        "<p>Discovery: <a href='/openapi.json'>/openapi.json</a> · <a href='/.well-known/x402'>/.well-known/x402</a> · "
        "<a href='/llms.txt'>/llms.txt</a> · <a href='/health'>/health</a></p>"
        f"<h2>Paid x402 v2 Endpoints</h2><ul>{endpoints}</ul>"
        f"<h2>Recent Telemetry</h2><table><tr><th>UTC</th><th>Event</th><th>Route</th><th>Detail</th></tr>{rows}</table></body></html>"
    )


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
        spec = ROUTE_SPECS[path]
        field = str(spec["field"])
        desc = str(spec["description"])
        cfg = self.server.node_config
        base_url = self._req_base_url()
        amount_micro = int(cfg["pricing_micro_usdc"].get(path, 20000))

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
            )
            append_ledger({"event": "402_challenge", "method": method, "route": path, "amount_micro_usdc": amount_micro})
            self._send_json(402, body_402, {"PAYMENT-REQUIRED": b64_hdr})
            return

        try:
            req_json = self._extract_input(method)
            if not req_json.get(field):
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
        elif path in {"/", "/health", "/openapi.json", "/.well-known/x402", "/v1/catalog", "/llms.txt"}:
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
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, PAYMENT-SIGNATURE, X-PAYMENT")
        self.end_headers()

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in ROUTE_HANDLERS:
            self._handle_paid_route(path, "GET")
            return
        cfg = self.server.node_config
        base_url = self._req_base_url()
        evm_pay_to = self.server.x402.pay_to_evm
        if path == "/":
            self._send_text(200, "text/html", _render_dashboard_html(cfg, evm_pay_to))
        elif path == "/health":
            self._send_json(200, {"status": "ok", "solana_pay_to": cfg["pay_to_solana"], "evm_pay_to": evm_pay_to, "facilitator_url": cfg["facilitator_url"]})
        elif path == "/openapi.json":
            self._send_json(200, build_openapi_spec(cfg, base_url))
        elif path in {"/favicon.svg", "/favicon.ico"}:
            self._send_bytes(200, "image/svg+xml", FAVICON_SVG.encode("utf-8"))
        elif path in {"/.well-known/x402", "/v1/catalog"}:
            self._send_json(200, _build_catalog(cfg, base_url, evm_pay_to))
        elif path == "/llms.txt":
            lines = [f"# {cfg.get('service_name')}", f"OpenAPI: {base_url}/openapi.json", f"PayTo (Solana USDC): {cfg['pay_to_solana']}"]
            if evm_pay_to:
                lines.append(f"PayTo (Base USDC): {evm_pay_to}")
            lines += [f"- GET|POST {p}: {int(cfg['pricing_micro_usdc'].get(p, 20000))/1e6:.4f} USDC — {s['description']}" for p, s in ROUTE_SPECS.items()]
            self._send_text(200, "text/plain", "\n".join(lines) + "\n")
        else:
            self._send_json(404, {"error": f"Unknown GET route: {path}"})

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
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
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("Shutting down x402 server.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
