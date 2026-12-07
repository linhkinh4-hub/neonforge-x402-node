"""NeonForge x402 HTTP server: Solana USDC M2M API + agent discovery + telemetry UI."""

from __future__ import annotations

import argparse
import html
import json
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

from analyzer_repo import audit_github_repo
from analyzer_solana import audit_solana_token_risk
from analyzer_web import audit_web_geo, extract_clean_doc
from config import append_ledger, load_config, read_recent_ledger
from x402_protocol import PayAIFacilitatorClient

LOGGER = logging.getLogger("x402-node.server")

ROUTES: dict[str, tuple[str, str, Callable[[dict[str, Any]], dict[str, Any]]]] = {
    "/v1/audit/web-geo": (
        "SEO, AI-discovery (llms.txt/JSON-LD), and security header audit for a public URL",
        "url",
        lambda body: audit_web_geo(str(body.get("url") or "")),
    ),
    "/v1/audit/github-repo": (
        "Anti-honeypot, star-farming, and bounty-health inspection for a public GitHub repo",
        "repo_url",
        lambda body: audit_github_repo(str(body.get("repo_url") or "")),
    ),
    "/v1/extract/clean-doc": (
        "Token-efficient HTML-to-Markdown extraction for AI agents",
        "url",
        lambda body: extract_clean_doc(str(body.get("url") or "")),
    ),
    "/v1/solana/token-risk": (
        "Real-time Solana SPL token rug-check + DEX liquidity/volume risk verdict for trading agents",
        "mint",
        lambda body: audit_solana_token_risk(str(body.get("mint") or "")),
    ),
}


def _build_catalog(cfg: dict[str, Any], base_url: str) -> dict[str, Any]:
    """Generate machine-readable x402 service catalog for agent discovery."""
    pricing = cfg.get("pricing_micro_usdc", {})
    services = [
        {
            "endpoint": path,
            "method": "POST",
            "description": desc,
            "input_schema": {"type": "object", "required": [field], "properties": {field: {"type": "string"}}},
            "price_micro_usdc": int(pricing.get(path, 20000)),
            "price_usdc": round(int(pricing.get(path, 20000)) / 1_000_000, 6),
            "network": cfg.get("network_v1", "solana"),
            "asset": cfg.get("asset_mint"),
            "pay_to": cfg.get("pay_to_solana"),
            "facilitator": cfg.get("facilitator_url"),
        }
        for path, (desc, field, _) in ROUTES.items()
    ]
    return {
        "name": cfg.get("service_name", "NeonForge x402 Node"),
        "x402Version": 1,
        "base_url": base_url,
        "solana_pay_to": cfg.get("pay_to_solana"),
        "facilitator_url": cfg.get("facilitator_url"),
        "services": services,
    }


def _render_dashboard_html(cfg: dict[str, Any], base_url: str) -> str:
    """Render minimal dark-theme HTML telemetry & x402 endpoint overview."""
    events = read_recent_ledger(12)
    rows = "".join(
        f"<tr><td>{html.escape(str(e.get('ts','')))}</td>"
        f"<td>{html.escape(str(e.get('event','')))}</td>"
        f"<td>{html.escape(str(e.get('route','')))}</td>"
        f"<td>{html.escape(str(e.get('amount_micro_usdc', e.get('target',''))))}</td></tr>"
        for e in events
    ) or "<tr><td colspan='4'>No x402 events recorded yet.</td></tr>"
    endpoints = "".join(
        f"<li><code>POST {html.escape(p)}</code> — {int(cfg['pricing_micro_usdc'].get(p, 20000))/1e6:.4f} USDC: {html.escape(d)}</li>"
        for p, (d, _, _) in ROUTES.items()
    )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{html.escape(cfg.get('service_name', 'NeonForge x402'))}</title>"
        "<style>body{font-family:system-ui;background:#0f172a;color:#e2e8f0;max-width:860px;margin:2rem auto;padding:0 1rem}"
        "code{background:#1e293b;padding:2px 6px;border-radius:4px}table{width:100%;border-collapse:collapse;margin-top:1rem}"
        "th,td{border:1px solid #334155;padding:6px 10px;text-align:left;font-size:.9rem}</style></head><body>"
        f"<h1>{html.escape(cfg.get('service_name', 'NeonForge x402 Node'))}</h1>"
        f"<p>Solana USDC Receiver: <code>{html.escape(cfg['pay_to_solana'])}</code> | "
        f"Facilitator: <code>{html.escape(cfg['facilitator_url'])}</code></p>"
        f"<p>Discovery: <a href='/.well-known/x402'>/.well-known/x402</a> · <a href='/llms.txt'>/llms.txt</a> · <a href='/health'>/health</a></p>"
        f"<h2>Paid x402 Endpoints</h2><ul>{endpoints}</ul>"
        "<h2>Recent Telemetry</h2><table><tr><th>UTC</th><th>Event</th><th>Route</th><th>Detail</th></tr>"
        f"{rows}</table></body></html>"
    )


class X402RequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler enforcing x402 Solana USDC payment on paid routes."""

    server: "X402Server"

    def log_message(self, fmt: str, *args: Any) -> None:
        LOGGER.info("%s - %s", self.address_string(), fmt % args)

    def _send_json(self, code: int, payload: dict[str, Any], extra_headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _send_text(self, code: int, content_type: str, text: str) -> None:
        raw = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _req_base_url(self) -> str:
        host = (self.headers.get("Host") or "").strip()
        if host:
            fwd_proto = (self.headers.get("X-Forwarded-Proto") or "").strip().lower()
            is_https = fwd_proto == "https" or host.endswith((".onrender.com", ".fly.dev", ".trycloudflare.com"))
            return f"{'https' if is_https else 'http'}://{host}"
        return self.server.base_url

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        cfg = self.server.node_config
        base_url = self._req_base_url()
        if path == "/":
            self._send_text(200, "text/html", _render_dashboard_html(cfg, base_url))
        elif path == "/health":
            self._send_json(200, {"status": "ok", "solana_pay_to": cfg["pay_to_solana"], "facilitator_url": cfg["facilitator_url"]})
        elif path in {"/.well-known/x402", "/v1/catalog"}:
            self._send_json(200, _build_catalog(cfg, base_url))
        elif path == "/llms.txt":
            lines = [f"# {cfg.get('service_name')}", f"PayTo (Solana USDC): {cfg['pay_to_solana']}", f"Catalog: {base_url}/.well-known/x402"]
            lines += [f"- POST {p}: {int(cfg['pricing_micro_usdc'].get(p, 20000))/1e6:.4f} USDC — {d}" for p, (d, _, _) in ROUTES.items()]
            self._send_text(200, "text/plain", "\n".join(lines) + "\n")
        else:
            self._send_json(404, {"error": f"Unknown GET route: {path}"})

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        if path not in ROUTES:
            self._send_json(404, {"error": f"Unknown POST route: {path}"})
            return

        desc, field, handler_fn = ROUTES[path]
        cfg = self.server.node_config
        base_url = self._req_base_url()
        amount_micro = int(cfg["pricing_micro_usdc"].get(path, 20000))
        payment_hdr = self.headers.get("PAYMENT-SIGNATURE") or self.headers.get("X-PAYMENT")
        if not payment_hdr:
            body_402, b64_hdr = self.server.x402.build_402_response(path, desc, amount_micro, base_url, input_field=field)
            append_ledger({"event": "402_challenge", "route": path, "amount_micro_usdc": amount_micro})
            self._send_json(402, body_402, {"PAYMENT-REQUIRED": b64_hdr})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(min(length, 65536)).decode("utf-8") if length > 0 else "{}"
            req_json = json.loads(raw_body)
            if not req_json.get(field):
                self._send_json(400, {"error": f"Missing required field '{field}'"})
                return
            reqs = self.server.x402.build_payment_requirements(path, desc, amount_micro, base_url)
            verify_res = self.server.x402.verify_payment(payment_hdr, reqs[0])
            if not verify_res.get("isValid"):
                self._send_json(402, {"error": "Payment verification failed", "detail": verify_res})
                return
            result = handler_fn(req_json)
            settle_res = self.server.x402.settle_payment(payment_hdr, reqs[0])
            append_ledger({"event": "usdc_settled", "route": path, "amount_micro_usdc": amount_micro, "tx": settle_res.get("transaction")})
            self._send_json(200, {"ok": True, "route": path, "data": result, "settlement": settle_res}, {"PAYMENT-RESPONSE": json.dumps(settle_res)})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            LOGGER.exception("POST %s failed", path)
            self._send_json(502, {"error": str(exc)})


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
    parser = argparse.ArgumentParser(description="NeonForge x402 Solana USDC Server")
    parser.add_argument("--host", default=default_host)
    parser.add_argument("--port", type=int, default=default_port)
    args = parser.parse_args()

    cfg = load_config()
    srv = X402Server((args.host, args.port), cfg)
    LOGGER.info("Listening on %s (Solana payTo=%s)", srv.base_url, cfg["pay_to_solana"])
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("Shutting down x402 server.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
