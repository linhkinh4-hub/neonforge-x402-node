"""Catalog builder and HTML telemetry dashboard helpers for NeonForge x402 Node."""

from __future__ import annotations

import html
from typing import Any

from openapi_spec import ROUTE_SPECS, format_usdc_str


def build_catalog(cfg: dict[str, Any], base_url: str, evm_pay_to: str | None) -> dict[str, Any]:
    """Generate machine-readable x402 v2 service catalog for agent discovery."""
    pricing = cfg.get("pricing_micro_usdc", {})
    clean_base = base_url.rstrip("/")
    services = []
    for path, spec in ROUTE_SPECS.items():
        amount = int(pricing.get(path, 5000))
        field = str(spec["field"])
        schema: dict[str, Any] = {"type": "object", "properties": {field: {"type": "string"}}}
        if spec.get("required", True):
            schema["required"] = [field]
        services.append(
            {
                "endpoint": path,
                "methods": ["GET", "POST"],
                "description": spec["description"],
                "input_schema": schema,
                "price_micro_usdc": amount,
                "price_usdc": float(format_usdc_str(amount)),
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


def render_dashboard_html(cfg: dict[str, Any], evm_pay_to: str | None, events: list[dict[str, Any]]) -> str:
    """Render minimal dark-theme HTML telemetry & x402 endpoint overview."""
    pricing = cfg.get("pricing_micro_usdc", {})
    rows = "".join(
        f"<tr><td>{html.escape(str(e.get('ts', '')))}</td>"
        f"<td>{html.escape(str(e.get('event', '')))}</td>"
        f"<td>{html.escape(str(e.get('route', '')))}</td>"
        f"<td>{html.escape(str(e.get('amount_micro_usdc', e.get('target', ''))))}</td></tr>"
        for e in events
    ) or "<tr><td colspan='4'>No x402 events recorded yet.</td></tr>"
    endpoints = "".join(
        f"<li><code>GET|POST {html.escape(p)}</code> — {format_usdc_str(int(pricing.get(p, 5000)))} USDC: {html.escape(str(s['description']))}</li>"
        for p, s in ROUTE_SPECS.items()
    )
    evm_part = f" | Base EVM: <code>{html.escape(evm_pay_to)}</code>" if evm_pay_to else ""
    count = len(ROUTE_SPECS)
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
        f"<h2>Paid x402 v2 Endpoints ({count} Tools / {count * 2} Paid Routes)</h2><ul>{endpoints}</ul>"
        f"<h2>Recent Telemetry</h2><table><tr><th>UTC</th><th>Event</th><th>Route</th><th>Detail</th></tr>{rows}</table></body></html>"
    )
