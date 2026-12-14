"""HTTP route handler registry mapping all 20 NeonForge endpoints."""

from __future__ import annotations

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
    "/v1/bundle/solana-token-dossier": lambda body: build_solana_token_dossier(str(body.get("mint") or "")),
    "/v1/extract/clean-doc": lambda body: extract_clean_doc(str(body.get("url") or "")),
    "/v1/audit/web-geo": lambda body: audit_web_geo(str(body.get("url") or "")),
    "/v1/audit/github-repo": lambda body: audit_github_repo(str(body.get("repo_url") or "")),
    "/v1/defi/protocol-tvl": lambda body: get_defi_protocol_tvl(str(body.get("protocol") or ""), str(body.get("chain") or "")),
    "/v1/evm/gas-oracle": lambda body: get_evm_gas_oracle(str(body.get("chain") or "base")),
    "/v1/brand/check": lambda body: check_brand_availability(
        str(body.get("name") or ""),
        str(body.get("extensions") or "com,ai,io,dev"),
        str(body.get("platforms") or "github,npm,pypi,reddit,bluesky,x,instagram,tiktok"),
    ),
    "/v1/security/ssl-headers": lambda body: audit_ssl_and_headers(str(body.get("url") or "")),
    "/v1/web/tech-stack": lambda body: detect_web_tech_stack(str(body.get("url") or "")),
    "/v1/dns/domain-intel": lambda body: inspect_dns_domain(str(body.get("domain") or "")),
    "/v1/bundle/web-security-geo-dossier": lambda body: build_web_security_geo_dossier(str(body.get("url") or "")),
}
