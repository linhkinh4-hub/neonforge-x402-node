"""High-value bundled x402 dossier analyzers and free preview helper."""

from __future__ import annotations

from typing import Any

from analyzer_alpha import audit_solana_whales, get_jupiter_quote
from analyzer_security import (
    _normalize_target,
    audit_ssl_and_headers,
    detect_web_tech_stack,
    inspect_dns_domain,
)
from analyzer_solana import audit_solana_token_risk
from analyzer_web import audit_web_geo
from terminal_ui import get_cached_token_preview


def _safe_call(fn: Any, *args: Any) -> dict[str, Any]:
    """Run a secondary analyzer step without failing the full bundle on upstream hiccups."""
    try:
        return fn(*args)
    except Exception as exc:
        return {"error": str(exc)}


def build_solana_token_dossier(mint: str) -> dict[str, Any]:
    """Build a decision-ready Solana SPL dossier combining rug-check, whales, and Jupiter quote."""
    risk = audit_solana_token_risk(mint)
    whales = _safe_call(audit_solana_whales, mint)
    if mint.strip() == "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v":
        quote: dict[str, Any] = {"skipped": True, "reason": "input_mint is already USDC"}
    else:
        quote = _safe_call(get_jupiter_quote, mint, "USDC", 1_000_000_000, 50)
    return {
        "mint": risk.get("mint", mint.strip()),
        "symbol": risk.get("symbol") or whales.get("symbol"),
        "verdict": risk.get("verdict"),
        "safety_score": risk.get("safety_score"),
        "agent_action_hint": risk.get("agent_action_hint"),
        "risk_audit": risk,
        "whale_concentration": whales,
        "jupiter_exit_quote": quote,
        "bundle_price_usdc": "0.15",
    }


def build_web_security_geo_dossier(url: str) -> dict[str, Any]:
    """Build a full domain security, DNS/SPF/DMARC, tech stack, and AI-GEO audit dossier."""
    safe_url, host = _normalize_target(url)
    ssl_headers = audit_ssl_and_headers(safe_url)
    tech_stack = _safe_call(detect_web_tech_stack, safe_url)
    dns_intel = _safe_call(inspect_dns_domain, host)
    web_geo = _safe_call(audit_web_geo, safe_url)
    return {
        "target_url": safe_url,
        "host": host,
        "security_score": ssl_headers.get("security_score"),
        "security_grade": ssl_headers.get("grade"),
        "geo_seo_score": web_geo.get("geo_seo_score"),
        "ssl_headers": ssl_headers,
        "tech_stack": tech_stack,
        "dns_intel": dns_intel,
        "web_geo": web_geo,
        "bundle_price_usdc": "0.20",
    }


def get_solana_token_dossier_preview(mint: str) -> dict[str, Any]:
    """Return a free top-line Solana token preview with upgrade pointer to the $0.15 paid dossier."""
    preview = dict(get_cached_token_preview(mint))
    preview.update(
        {
            "preview_only": True,
            "full_dossier_x402": "/v1/bundle/solana-token-dossier",
            "price_usdc": "0.15",
            "upgrade_hint": (
                "Call POST /v1/bundle/solana-token-dossier via x402 ($0.15 USDC) or MCP tool "
                "get_solana_token_dossier for full RugCheck flags, top-20 whale breakdown, and Jupiter V6 exit liquidity."
            ),
        }
    )
    return preview
