"""High-alpha analyzers: Polymarket CLOB edge, Jupiter V6 quote, and Solana whale concentration."""

from __future__ import annotations

import concurrent.futures
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

LOGGER = logging.getLogger("x402-node.alpha")
GAMMA_MARKETS_URL = "https://gamma-api.polymarket.com/markets?active=true&closed=false&limit=25&order=volume24hr&ascending=false"
CLOB_BOOK_URL = "https://clob.polymarket.com/book?token_id="
JUPITER_QUOTE_URL = "https://lite-api.jup.ag/swap/v1/quote"
RUGCHECK_URL = "https://api.rugcheck.xyz/v1/tokens/{mint}/report"
MINT_ALIASES: dict[str, str] = {
    "SOL": "So11111111111111111111111111111111111111112",
    "USDC": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
    "USDT": "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
    "BONK": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
    "JUP": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
}
BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
USER_AGENT = "Mozilla/5.0 (compatible; NeonForge-x402/2.2)"


def _fetch_json(url: str, timeout: int = 12) -> Any:
    """Execute HTTP GET returning decoded JSON."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Alpha upstream GET failed ({url}): {exc}") from exc


def _resolve_mint(raw: str, label: str) -> str:
    """Resolve ticker alias (SOL/USDC/BONK/JUP) or validate base58 Solana mint."""
    clean = raw.strip()
    upper = clean.upper()
    if upper in MINT_ALIASES:
        return MINT_ALIASES[upper]
    if BASE58_RE.match(clean):
        return clean
    raise ValueError(f"Invalid {label} mint or ticker symbol: '{raw}'.")


def _analyze_clob_book(token_id: str) -> dict[str, Any]:
    """Fetch and compute spread_bps, top-5 USD depth, and orderbook imbalance from CLOB."""
    book = _fetch_json(f"{CLOB_BOOK_URL}{urllib.parse.quote(token_id)}", timeout=10)
    bids_raw = book.get("bids") or []
    asks_raw = book.get("asks") or []
    bids = sorted(((float(b["price"]), float(b["size"])) for b in bids_raw if "price" in b and "size" in b), key=lambda x: x[0], reverse=True)
    asks = sorted(((float(a["price"]), float(a["size"])) for a in asks_raw if "price" in a and "size" in a), key=lambda x: x[0])

    best_bid = bids[0][0] if bids else 0.0
    best_ask = asks[0][0] if asks else 0.0
    midpoint = round((best_bid + best_ask) / 2.0, 4) if (bids and asks) else round(best_bid or best_ask, 4)
    spread_bps = round(((best_ask - best_bid) / midpoint) * 10000.0, 1) if (bids and asks and midpoint > 0) else 0.0
    bid_depth = round(sum(p * s for p, s in bids[:5]), 2)
    ask_depth = round(sum(p * s for p, s in asks[:5]), 2)
    total_depth = bid_depth + ask_depth
    imbalance = round((bid_depth - ask_depth) / total_depth, 3) if total_depth > 0 else 0.0

    if spread_bps >= 200:
        signal = "WIDE_SPREAD_MM"
    elif imbalance > 0.35:
        signal = "BID_HEAVY"
    elif imbalance < -0.35:
        signal = "ASK_HEAVY"
    else:
        signal = "TIGHT_BOOK"

    return {
        "best_bid": best_bid,
        "best_ask": best_ask,
        "midpoint": midpoint,
        "spread_bps": spread_bps,
        "bid_depth_top5_usd": bid_depth,
        "ask_depth_top5_usd": ask_depth,
        "imbalance_ratio": imbalance,
        "edge_signal": signal,
    }


def _enrich_polymarket_row(mkt: dict[str, Any]) -> dict[str, Any]:
    """Attach live CLOB orderbook metrics to one Gamma market summary."""
    raw_ids = mkt.get("clobTokenIds") or []
    if isinstance(raw_ids, str):
        try:
            raw_ids = json.loads(raw_ids)
        except json.JSONDecodeError:
            raw_ids = []
    yes_id = str(raw_ids[0]) if isinstance(raw_ids, list) and raw_ids else ""
    ob: dict[str, Any] = {}
    if yes_id:
        try:
            ob = _analyze_clob_book(yes_id)
        except RuntimeError as exc:
            LOGGER.warning("CLOB book skipped for %s: %s", yes_id[:16], exc)
    return {
        "question": mkt.get("question"),
        "slug": mkt.get("slug"),
        "volume_24h_usd": round(float(mkt.get("volume24hr") or 0.0), 2),
        "liquidity_usd": round(float(mkt.get("liquidityNum") or mkt.get("liquidity") or 0.0), 2),
        "yes_token_id": yes_id or None,
        "best_bid": ob.get("best_bid"),
        "best_ask": ob.get("best_ask"),
        "midpoint": ob.get("midpoint"),
        "spread_bps": ob.get("spread_bps"),
        "bid_depth_top5_usd": ob.get("bid_depth_top5_usd"),
        "ask_depth_top5_usd": ob.get("ask_depth_top5_usd"),
        "imbalance_ratio": ob.get("imbalance_ratio"),
        "edge_signal": ob.get("edge_signal", "UNAVAILABLE"),
    }


def get_polymarket_edge(limit: int = 6, query: str = "") -> dict[str, Any]:
    """Fetch top active Polymarket markets & live CLOB orderbook spreads/imbalance."""
    clamped = max(1, min(int(limit), 10))
    mkts = _fetch_json(GAMMA_MARKETS_URL)
    if not isinstance(mkts, list):
        raise RuntimeError("Unexpected Polymarket Gamma API response.")
    q_low = (query or "").strip().lower()
    if q_low:
        mkts = [m for m in mkts if q_low in str(m.get("question") or "").lower() or q_low in str(m.get("slug") or "").lower()]
    selected = mkts[:clamped]
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        enriched = list(pool.map(_enrich_polymarket_row, selected))
    return {"source": "polymarket_gamma_clob", "count": len(enriched), "query": query.strip(), "markets": enriched}


def get_jupiter_quote(
    input_mint: str,
    output_mint: str = "USDC",
    amount: int = 1_000_000_000,
    slippage_bps: int = 50,
) -> dict[str, Any]:
    """Fetch live Jupiter V6 swap quote, DEX route hops, and price impact verdict."""
    in_m = _resolve_mint(input_mint, "input")
    out_m = _resolve_mint(output_mint or "USDC", "output")
    if int(amount) <= 0:
        raise ValueError("Swap amount must be a positive integer in atomic units.")
    bps = int(slippage_bps)
    if not (1 <= bps <= 5000):
        raise ValueError("slippage_bps must be between 1 and 5000.")

    qs = urllib.parse.urlencode({"inputMint": in_m, "outputMint": out_m, "amount": str(int(amount)), "slippageBps": str(bps)})
    quote = _fetch_json(f"{JUPITER_QUOTE_URL}?{qs}")
    raw_impact = float(quote.get("priceImpactPct") or 0.0)
    abs_impact = abs(raw_impact)
    if abs_impact >= 0.02:
        verdict = "HIGH_SLIPPAGE"
    elif abs_impact >= 0.005:
        verdict = "MODERATE_IMPACT"
    else:
        verdict = "LOW_IMPACT"

    route_plan = quote.get("routePlan") or []
    dexes = [str((step.get("swapInfo") or {}).get("label") or "") for step in route_plan if isinstance(step, dict)]
    return {
        "input_mint": in_m,
        "output_mint": out_m,
        "in_amount": str(int(amount)),
        "out_amount": str(quote.get("outAmount") or ""),
        "other_amount_threshold": str(quote.get("otherAmountThreshold") or ""),
        "slippage_bps": bps,
        "price_impact_pct": round(raw_impact * 100.0, 4),
        "hops": len(route_plan),
        "dexes": [d for d in dexes if d],
        "impact_verdict": verdict,
    }


def audit_solana_whales(mint: str) -> dict[str, Any]:
    """Inspect top-20 holder concentration & insider exposure for a Solana SPL token."""
    clean = mint.strip()
    if not BASE58_RE.match(clean):
        raise ValueError("Invalid Solana SPL token mint address.")
    report = _fetch_json(RUGCHECK_URL.format(mint=urllib.parse.quote(clean)))
    holders_raw = (report.get("topHolders") or [])[:20]

    holders: list[dict[str, Any]] = []
    for h in holders_raw:
        holders.append({
            "address": h.get("address"),
            "owner": h.get("owner"),
            "pct": round(float(h.get("pct") or 0.0), 4),
            "ui_amount": h.get("uiAmount"),
            "insider": bool(h.get("insider")),
        })

    top1_pct = round(holders[0]["pct"], 2) if holders else 0.0
    top5_pct = round(sum(h["pct"] for h in holders[:5]), 2)
    top10_pct = round(sum(h["pct"] for h in holders[:10]), 2)
    insiders = [h for h in holders if h["insider"]]
    insider_pct = round(sum(h["pct"] for h in insiders), 2)

    if top10_pct >= 60.0 or insider_pct >= 15.0:
        verdict = "WHALE_DOMINATED"
    elif top10_pct >= 30.0:
        verdict = "MODERATE_WHALES"
    else:
        verdict = "DISTRIBUTED"

    return {
        "mint": clean,
        "symbol": ((report.get("tokenMeta") or {}).get("symbol")),
        "top1_pct": top1_pct,
        "top5_pct": top5_pct,
        "top10_pct": top10_pct,
        "insider_holders_count": len(insiders),
        "insider_pct": insider_pct,
        "whale_verdict": verdict,
        "top_holders": holders[:10],
    }
