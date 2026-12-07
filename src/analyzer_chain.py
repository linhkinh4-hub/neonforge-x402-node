"""Solana mainnet RPC & DexScreener trending analyzers (0 LLM token cost)."""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from typing import Any

from config import utc_now_iso

LOGGER = logging.getLogger("x402-node.chain")
SOLANA_RPC_URL = "https://api.mainnet-beta.solana.com"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
SIG_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{64,100}$")
USER_AGENT = "NeonForge-x402/2.0"


def _solana_rpc(method: str, params: list[Any], timeout: int = 12) -> Any:
    """Execute a JSON-RPC 2.0 request against Solana mainnet public RPC."""
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode("utf-8")
    req = urllib.request.Request(
        SOLANA_RPC_URL,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            parsed = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Solana RPC {method} failed: {exc}") from exc
    if parsed.get("error"):
        raise RuntimeError(f"Solana RPC {method} error: {parsed['error']}")
    return parsed.get("result")


def _fetch_json(url: str, timeout: int = 12) -> Any:
    """Fetch JSON from a public HTTPS API endpoint."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Upstream GET {url} failed: {exc}") from exc


def solana_ping(echo: str = "") -> dict[str, Any]:
    """Return node health, UTC timestamp, and live Solana mainnet slot."""
    slot: int | None = None
    try:
        res = _solana_rpc("getSlot", [], timeout=8)
        slot = int(res) if res is not None else None
    except RuntimeError as exc:
        LOGGER.warning("getSlot unavailable during ping: %s", exc)
    return {
        "pong": True,
        "utc": utc_now_iso(),
        "solana_slot": slot,
        "echo": echo[:120],
        "node": "neonforge-x402",
    }


def audit_solana_wallet(address: str) -> dict[str, Any]:
    """Inspect a Solana wallet's SOL balance, USDC ATA/balance, SPL count, and recent tx tier."""
    clean = address.strip()
    if not BASE58_RE.match(clean):
        raise ValueError("Invalid Solana wallet address (expected base58 public key).")

    bal_res = _solana_rpc("getBalance", [clean]) or {}
    lamports = int(bal_res.get("value") or 0)
    usdc_res = _solana_rpc("getTokenAccountsByOwner", [clean, {"mint": USDC_MINT}, {"encoding": "jsonParsed"}]) or {}
    usdc_accts = usdc_res.get("value") or []
    usdc_balance = sum(
        float((((a.get("account") or {}).get("data") or {}).get("parsed") or {}).get("info", {}).get("tokenAmount", {}).get("uiAmount") or 0.0)
        for a in usdc_accts
    )
    spl_res = _solana_rpc("getTokenAccountsByOwner", [clean, {"programId": SPL_TOKEN_PROGRAM}, {"encoding": "jsonParsed"}]) or {}
    sigs = _solana_rpc("getSignaturesForAddress", [clean, {"limit": 10}]) or []

    sol_balance = round(lamports / 1_000_000_000, 6)
    recent_tx_count = len(sigs)
    last_bt = sigs[0].get("blockTime") if sigs else None
    if recent_tx_count == 0:
        tier = "DORMANT"
    elif recent_tx_count >= 10 and sol_balance >= 0.1:
        tier = "POWER_USER"
    else:
        tier = "ACTIVE"

    return {
        "address": clean,
        "sol_balance": sol_balance,
        "usdc_balance": round(usdc_balance, 6),
        "usdc_ata_exists": len(usdc_accts) > 0,
        "spl_token_accounts_count": len(spl_res.get("value") or []),
        "recent_tx_count": recent_tx_count,
        "last_tx_block_time": last_bt,
        "activity_tier": tier,
    }


def _best_pair_by_mint(pairs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Select the highest-liquidity Solana DexScreener pair per base token address."""
    best: dict[str, dict[str, Any]] = {}
    for pair in pairs:
        if pair.get("chainId") != "solana":
            continue
        mint = str((pair.get("baseToken") or {}).get("address") or "")
        if not mint:
            continue
        liq = float((pair.get("liquidity") or {}).get("usd") or 0.0)
        prev_liq = float(((best.get(mint) or {}).get("liquidity") or {}).get("usd") or -1.0)
        if liq > prev_liq:
            best[mint] = pair
    return best


def get_solana_trending(limit: int = 10) -> dict[str, Any]:
    """Fetch top boosted Solana tokens from DexScreener and batch-enrich liquidity/volume."""
    clamped = max(1, min(int(limit), 15))
    boosts = _fetch_json("https://api.dexscreener.com/token-boosts/top/v1")
    seen: list[dict[str, Any]] = []
    seen_mints: set[str] = set()
    for item in boosts if isinstance(boosts, list) else []:
        if item.get("chainId") != "solana":
            continue
        mint = str(item.get("tokenAddress") or "").strip()
        if not mint or mint in seen_mints:
            continue
        seen_mints.add(mint)
        seen.append(item)
        if len(seen) >= clamped:
            break

    if not seen:
        return {"chain": "solana", "count": 0, "tokens": []}

    mints_csv = ",".join(str(x["tokenAddress"]) for x in seen)
    dex_data = _fetch_json(f"https://api.dexscreener.com/latest/dex/tokens/{mints_csv}")
    best_pairs = _best_pair_by_mint(dex_data.get("pairs") or [])

    tokens: list[dict[str, Any]] = []
    for item in seen:
        mint = str(item["tokenAddress"])
        pair = best_pairs.get(mint, {})
        base = pair.get("baseToken") or {}
        liq = float((pair.get("liquidity") or {}).get("usd") or 0.0)
        vol24 = float((pair.get("volume") or {}).get("h24") or 0.0)
        chg24 = float((pair.get("priceChange") or {}).get("h24") or 0.0)
        risk_hint = "LOW_LIQUIDITY" if liq < 25_000 else ("HIGH_VOLATILITY" if abs(chg24) > 50 else "NORMAL")
        tokens.append(
            {
                "mint": mint,
                "symbol": base.get("symbol"),
                "name": base.get("name"),
                "price_usd": pair.get("priceUsd"),
                "liquidity_usd": round(liq, 2),
                "volume_24h_usd": round(vol24, 2),
                "price_change_24h_pct": round(chg24, 2),
                "boost_amount": item.get("totalAmount") or item.get("amount"),
                "dex_url": pair.get("url") or item.get("url"),
                "risk_hint": risk_hint,
            }
        )
    return {"chain": "solana", "count": len(tokens), "tokens": tokens}


def _extract_tx_deltas(tx: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute top non-zero SOL and SPL token balance deltas for a parsed Solana tx."""
    meta = tx.get("meta") or {}
    msg = (tx.get("transaction") or {}).get("message") or {}
    keys = [k.get("pubkey") if isinstance(k, dict) else str(k) for k in (msg.get("accountKeys") or [])]

    sol_changes: list[dict[str, Any]] = []
    for idx, (pre_l, post_l) in enumerate(zip(meta.get("preBalances") or [], meta.get("postBalances") or [])):
        diff = int(post_l) - int(pre_l)
        if diff != 0 and idx < len(keys):
            sol_changes.append({"account": keys[idx], "delta_sol": round(diff / 1_000_000_000, 9)})

    pre_map = {
        (int(b.get("accountIndex", -1)), str(b.get("mint", ""))): float((b.get("uiTokenAmount") or {}).get("uiAmount") or 0.0)
        for b in (meta.get("preTokenBalances") or [])
    }
    tok_changes: list[dict[str, Any]] = []
    for post in meta.get("postTokenBalances") or []:
        key = (int(post.get("accountIndex", -1)), str(post.get("mint", "")))
        post_amt = float((post.get("uiTokenAmount") or {}).get("uiAmount") or 0.0)
        delta = round(post_amt - pre_map.get(key, 0.0), 6)
        if delta != 0.0:
            tok_changes.append({"owner": post.get("owner"), "mint": key[1], "delta": delta})
    return sol_changes[:8], tok_changes[:8]


def decode_solana_tx(signature: str) -> dict[str, Any]:
    """Fetch and summarize a Solana mainnet transaction's status, programs, and balance deltas."""
    clean = signature.strip()
    if not SIG_RE.match(clean):
        raise ValueError("Invalid Solana transaction signature (expected base58 string).")
    tx = _solana_rpc("getTransaction", [clean, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}])
    if tx is None:
        raise ValueError("Transaction not found on Solana mainnet.")

    meta = tx.get("meta") or {}
    ixs = ((tx.get("transaction") or {}).get("message") or {}).get("instructions") or []
    programs: list[str] = []
    for ix in ixs:
        pid = str(ix.get("programId") or "")
        if pid and pid not in programs:
            programs.append(pid)

    sol_changes, tok_changes = _extract_tx_deltas(tx)
    return {
        "signature": clean,
        "status": "FAILED" if meta.get("err") is not None else "SUCCESS",
        "slot": tx.get("slot"),
        "block_time": tx.get("blockTime"),
        "fee_sol": round(int(meta.get("fee") or 0) / 1_000_000_000, 9),
        "programs": programs[:10],
        "sol_balance_changes": sol_changes,
        "token_balance_changes": tok_changes,
    }
