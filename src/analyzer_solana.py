"""Deterministic Solana SPL token rug-check and liquidity risk analyzer (0 LLM tokens)."""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from typing import Any

LOGGER = logging.getLogger("x402-node.solana")
USER_AGENT = "NeonForge-x402/1.0"
SOLANA_MINT_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def _fetch_json(url: str, timeout: int = 8) -> Any:
    """Fetch JSON from a public Solana market/security API."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Upstream fetch failed for {url}: {exc}") from exc


def _aggregate_dexscreener(raw: dict[str, Any]) -> dict[str, Any]:
    """Aggregate Solana DEX pair liquidity, volume, and buy/sell pressure."""
    pairs = [p for p in (raw.get("pairs") or []) if p.get("chainId") == "solana"]
    if not pairs:
        return {"pair_count": 0, "total_liquidity_usd": 0.0, "volume_24h_usd": 0.0, "buys_24h": 0, "sells_24h": 0}

    total_liq = sum(float((p.get("liquidity") or {}).get("usd") or 0) for p in pairs)
    total_vol = sum(float((p.get("volume") or {}).get("h24") or 0) for p in pairs)
    buys = sum(int(((p.get("txns") or {}).get("h24") or {}).get("buys") or 0) for p in pairs)
    sells = sum(int(((p.get("txns") or {}).get("h24") or {}).get("sells") or 0) for p in pairs)

    top_pair = max(pairs, key=lambda p: float((p.get("liquidity") or {}).get("usd") or 0))
    created_ms = top_pair.get("pairCreatedAt")
    age_hours = round((time.time() * 1000.0 - float(created_ms)) / 3_600_000.0, 2) if created_ms else None
    base_tok = top_pair.get("baseToken") or {}
    return {
        "pair_count": len(pairs),
        "symbol": base_tok.get("symbol"),
        "name": base_tok.get("name"),
        "price_usd": top_pair.get("priceUsd"),
        "fdv_usd": top_pair.get("fdv"),
        "price_change_24h_pct": (top_pair.get("priceChange") or {}).get("h24"),
        "top_dex": top_pair.get("dexId"),
        "pair_age_hours": age_hours,
        "total_liquidity_usd": round(total_liq, 2),
        "volume_24h_usd": round(total_vol, 2),
        "buys_24h": buys,
        "sells_24h": sells,
        "buy_sell_ratio": round(buys / max(1, sells), 3),
    }


def _score_token_risk(dex: dict[str, Any], rug: dict[str, Any] | None) -> tuple[int, list[str]]:
    """Compute deterministic safety score (0..100) and risk flags."""
    score = 100
    flags: list[str] = []

    liq = float(dex.get("total_liquidity_usd") or 0.0)
    if liq < 10_000:
        score -= 40
        flags.append(f"critical_low_liquidity_<10k (${liq:,.0f})")
    elif liq < 50_000:
        score -= 15
        flags.append(f"moderate_liquidity_<50k (${liq:,.0f})")

    age_h = dex.get("pair_age_hours")
    if age_h is not None and float(age_h) < 6.0:
        score -= 15
        flags.append(f"newly_launched_<6h ({age_h}h)")

    buys = int(dex.get("buys_24h") or 0)
    sells = int(dex.get("sells_24h") or 0)
    if sells > max(50, int(buys * 2.5)):
        score -= 15
        flags.append(f"heavy_sell_pressure ({sells} sells vs {buys} buys)")

    if rug:
        norm = int(rug.get("score_normalised") or 0)
        if norm >= 50:
            score -= 35
            flags.append(f"high_rugcheck_score ({norm})")
        elif norm >= 25:
            score -= 15
            flags.append(f"elevated_rugcheck_score ({norm})")

        risks = rug.get("risks") or []
        danger_risks = [str(r.get("name")) for r in risks if str(r.get("level")).lower() == "danger"]
        if danger_risks:
            score -= 30
            flags.append(f"rugcheck_danger_flag ({', '.join(danger_risks[:3])})")

        lp_locked = rug.get("lpLockedPct")
        if lp_locked is not None and float(lp_locked) < 50.0:
            score -= 15
            flags.append(f"low_lp_locked_<50pct ({round(float(lp_locked), 2)}%)")
    return max(0, min(100, score)), flags


def audit_solana_token_risk(mint: str) -> dict[str, Any]:
    """Audit a Solana SPL mint address via live RugCheck + DexScreener telemetry."""
    cleaned = mint.strip()
    if not SOLANA_MINT_RE.match(cleaned):
        raise ValueError("Invalid Solana SPL mint address (expected 32-44 Base58 chars).")

    warnings: list[str] = []
    rug_data: dict[str, Any] | None = None
    dex_raw: dict[str, Any] | None = None

    try:
        rug_data = _fetch_json(f"https://api.rugcheck.xyz/v1/tokens/{cleaned}/report/summary")
    except RuntimeError as exc:
        LOGGER.warning("RugCheck unavailable: %s", exc)
        warnings.append(str(exc))

    try:
        dex_raw = _fetch_json(f"https://api.dexscreener.com/latest/dex/tokens/{cleaned}")
    except RuntimeError as exc:
        LOGGER.warning("DexScreener unavailable: %s", exc)
        warnings.append(str(exc))

    if rug_data is None and dex_raw is None:
        raise RuntimeError(f"Both RugCheck and DexScreener failed for mint {cleaned}: {warnings}")

    dex_summary = _aggregate_dexscreener(dex_raw or {})
    safety_score, risk_flags = _score_token_risk(dex_summary, rug_data)
    verdict = "SAFE" if safety_score >= 75 else ("CAUTION" if safety_score >= 45 else "RUG_RISK")
    action_hint = "ALLOW_SWAP" if verdict == "SAFE" else ("REDUCE_SIZE" if verdict == "CAUTION" else "BLOCK_SWAP")

    top_risks = [
        {
            "name": r.get("name"),
            "level": r.get("level"),
            "value": r.get("value"),
            "description": str(r.get("description") or "")[:160],
        }
        for r in ((rug_data or {}).get("risks") or [])[:6]
    ]
    return {
        "mint": cleaned,
        "safety_score": safety_score,
        "verdict": verdict,
        "agent_action_hint": action_hint,
        "risk_flags": risk_flags,
        "market": dex_summary,
        "rugcheck": {
            "score": (rug_data or {}).get("score"),
            "score_normalised": (rug_data or {}).get("score_normalised"),
            "lp_locked_pct": (rug_data or {}).get("lpLockedPct"),
            "token_program": (rug_data or {}).get("tokenProgram"),
            "top_risks": top_risks,
        },
        "warnings": warnings,
    }
