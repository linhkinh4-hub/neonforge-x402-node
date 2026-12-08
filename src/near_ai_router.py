"""Deterministic brief-to-tool router and Markdown formatter for NEAR AI jobs."""

from __future__ import annotations

import json
import re
from typing import Any

from analyzer_alpha import audit_solana_whales, get_jupiter_quote, get_polymarket_edge
from analyzer_brand import check_brand_availability
from analyzer_chain import audit_solana_wallet, decode_solana_tx, get_solana_trending, solana_ping
from analyzer_defi import get_defi_protocol_tvl, get_evm_gas_oracle
from analyzer_market import compute_crypto_indicators
from analyzer_repo import audit_github_repo
from analyzer_solana import audit_solana_token_risk
from analyzer_web import audit_web_geo, extract_clean_doc
from config import utc_now_iso

GITHUB_REPO_RE = re.compile(r"https?://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
HTTP_URL_RE = re.compile(r"https?://[^\s)\"'>]+")
BASE58_TX_RE = re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{86,90}\b")
BASE58_ADDR_RE = re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{32,44}\b")

KNOWN_PROTOCOLS = (
    "aave",
    "uniswap",
    "lido",
    "eigenlayer",
    "compound",
    "makerdao",
    "pendle",
    "raydium",
    "jito",
    "kamino",
    "jupiter",
    "aerodrome",
    "morpho",
    "ethena",
)
KNOWN_CHAINS = ("ethereum", "base", "arbitrum", "optimism", "solana")
KNOWN_SYMBOLS = ("BTC", "ETH", "SOL", "BONK", "JUP", "ARB", "OP", "AAVE", "UNI")


def _extract_protocol_and_chain(text_low: str) -> tuple[str, str]:
    """Infer DeFiLlama protocol slug and optional EVM chain from brief copy."""
    protocol = "aave"
    for slug in KNOWN_PROTOCOLS:
        if slug in text_low:
            protocol = slug
            break
    else:
        match = re.search(r"(?:tvl|protocol)\s+(?:of|for)?\s*([a-z0-9-]{3,32})", text_low)
        if match and match.group(1) not in {"check", "data", "report", "analysis", "on"}:
            protocol = match.group(1)
    chain = ""
    for cname in KNOWN_CHAINS:
        if cname in text_low:
            chain = cname.capitalize()
            break
    return protocol, chain


def _extract_evm_chain(text_low: str) -> str:
    """Resolve requested EVM network for gas oracle queries."""
    for alias, canonical in (("ethereum", "ethereum"), ("eth ", "ethereum"), ("arbitrum", "arbitrum"), ("optimism", "optimism"), ("base", "base")):
        if alias in text_low:
            return canonical
    return "base"


def _run_market_snapshot() -> dict[str, Any]:
    """Produce a multi-signal live snapshot when a brief is general or a test run."""
    return {
        "solana_ping": solana_ping("near-ai-worker"),
        "base_gas_oracle": get_evm_gas_oracle("base"),
        "aave_tvl": get_defi_protocol_tvl("aave", "Ethereum"),
        "polymarket_edge": get_polymarket_edge(3, ""),
    }


def _route_solana_or_url(combined: str, low: str) -> tuple[str, dict[str, Any]] | None:
    """Route briefs containing explicit GitHub URLs, web URLs, or Solana hashes."""
    if gh_match := GITHUB_REPO_RE.search(combined):
        return "audit_github_repo", audit_github_repo(gh_match.group(0).rstrip(".,;)"))
    if url_match := HTTP_URL_RE.search(combined):
        url = url_match.group(0).rstrip(".,;)")
        if any(k in low for k in ("seo", "geo", "header", "audit", "llms")):
            return "audit_web_geo", audit_web_geo(url)
        return "extract_clean_doc", extract_clean_doc(url)
    if tx_match := BASE58_TX_RE.search(combined):
        return "decode_solana_tx", decode_solana_tx(tx_match.group(0))
    if addr_match := BASE58_ADDR_RE.search(combined):
        addr = addr_match.group(0)
        if any(k in low for k in ("whale", "holder", "insider")):
            return "audit_solana_whales", audit_solana_whales(addr)
        if any(k in low for k in ("wallet", "balance", "ata")):
            return "audit_solana_wallet", audit_solana_wallet(addr)
        return "audit_solana_token_risk", audit_solana_token_risk(addr)
    return None


def execute_near_ai_brief(title: str, description: str, feedback: str = "") -> tuple[str, dict[str, Any]]:
    """Deterministically execute the best matching NeonForge tool for a NEAR AI job brief."""
    combined = "\n".join(part for part in (title, description, feedback) if part).strip()
    low = combined.lower()
    if routed := _route_solana_or_url(combined, low):
        return routed
    if any(k in low for k in ("brand", "trademark", "handle availability", "domain availability")):
        m = re.search(r"(?:name|brand|for)\s+['\"]?([A-Za-z0-9][A-Za-z0-9-]{1,40})['\"]?", combined, re.I)
        return "check_brand_availability", check_brand_availability(m.group(1) if m else "neonforge")
    if any(k in low for k in ("tvl", "defillama", "total value locked")) or any(p in low for p in KNOWN_PROTOCOLS):
        proto, chain = _extract_protocol_and_chain(low)
        return "get_defi_protocol_tvl", get_defi_protocol_tvl(proto, chain)
    if any(k in low for k in ("gas", "gwei", "eip-1559", "fee history", "priority fee")):
        return "get_evm_gas_oracle", get_evm_gas_oracle(_extract_evm_chain(low))
    if any(k in low for k in ("polymarket", "prediction", "orderbook", "clob", "spread")):
        return "get_polymarket_edge", get_polymarket_edge(5, "")
    if any(k in low for k in ("jupiter", "swap", "quote", "slippage")):
        return "get_jupiter_quote", get_jupiter_quote("SOL", "USDC", 1_000_000_000, 50)
    if any(k in low for k in ("rsi", "macd", "ema", "indicator", "technical")):
        upper = combined.upper()
        sym = next((s for s in KNOWN_SYMBOLS if re.search(rf"\b{s}\b", upper)), "SOL")
        return "compute_crypto_indicators", compute_crypto_indicators(sym, "1h")
    if any(k in low for k in ("trending", "boosted", "dexscreener")):
        return "get_solana_trending", get_solana_trending(10)
    return "neonforge_live_snapshot", _run_market_snapshot()


def format_deliverable_markdown(tool_used: str, title: str, result: dict[str, Any]) -> str:
    """Format tool execution output into a clean, verifiable Markdown deliverable."""
    safe_title = (title or "NeonForge Intelligence Deliverable").strip()[:160]
    pretty_json = json.dumps(result, indent=2, ensure_ascii=False)
    if len(pretty_json) > 100_000:
        pretty_json = pretty_json[:100_000] + "\n... [truncated]"
    return (
        f"# {safe_title}\n\n"
        f"- **Provider:** NeonForge Autonomous Agent (`@neonforge-x402`)\n"
        f"- **Tool Executed:** `{tool_used}`\n"
        f"- **Generated (UTC):** `{utc_now_iso()}`\n"
        f"- **API / MCP Endpoint:** `https://neonforge-x402-node.onrender.com`\n\n"
        f"## Verified Live Data\n\n"
        f"```json\n{pretty_json}\n```\n"
    )
