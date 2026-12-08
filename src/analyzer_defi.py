"""Pure-stdlib DeFiLlama protocol TVL and EVM EIP-1559 gas oracle analyzers."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

USER_AGENT = "NeonForge-x402/2.4"
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9\-]{0,63}")
META_TVL_KEYS = {"borrowed", "staking", "pool2", "vesting", "offers", "treasury"}

EVM_CHAIN_RPCS: dict[str, str] = {
    "base": "https://mainnet.base.org",
    "ethereum": "https://ethereum-rpc.publicnode.com",
    "arbitrum": "https://arb1.arbitrum.io/rpc",
    "optimism": "https://mainnet.optimism.io",
}

CHAIN_ALIASES: dict[str, str] = {
    "eth": "ethereum",
    "arb": "arbitrum",
    "op": "optimism",
}


def _fetch_json(url: str, body: dict[str, Any] | None = None, timeout: int = 12) -> dict[str, Any]:
    """Fetch JSON object via GET or POST using pure stdlib urllib."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    raw_data: bytes | None = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        raw_data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=raw_data, headers=headers, method="POST" if body else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object from {url}")
    return payload


def _pct_change(latest: float, earlier: float) -> float | None:
    """Compute rounded percentage change safely when prior baseline is positive."""
    if earlier <= 0:
        return None
    return round(((latest - earlier) / earlier) * 100.0, 2)


def _rank_chains(raw_chains: dict[str, Any], chain_filter: str) -> tuple[list[tuple[str, float]], str | None, float | None]:
    """Filter meta TVL keys, sort pure chains descending, and resolve optional chain filter."""
    pure: dict[str, float] = {}
    for key, val in raw_chains.items():
        if "-" in key or key.lower() in META_TVL_KEYS or not isinstance(val, (int, float)):
            continue
        pure[key] = float(val)
    ranked = sorted(pure.items(), key=lambda item: item[1], reverse=True)
    needle = chain_filter.strip().lower()
    if needle:
        for cname, cval in ranked:
            if cname.lower() == needle:
                return ranked, cname, round(cval, 2)
    return ranked, None, None


def get_defi_protocol_tvl(protocol: str, chain: str = "") -> dict[str, Any]:
    """Fetch live DeFi protocol TVL, 1d/7d deltas, and per-chain breakdown via DeFiLlama."""
    slug = protocol.strip().lower().replace(" ", "-")
    if not SLUG_RE.fullmatch(slug):
        raise ValueError("Invalid protocol slug; use lowercase letters, digits, or hyphens (e.g. aave, uniswap).")
    try:
        data = _fetch_json(f"https://api.llama.fi/protocol/{slug}", timeout=12)
    except urllib.error.HTTPError as exc:
        if exc.code in {400, 404}:
            raise ValueError(f"Protocol '{slug}' not found on DeFiLlama.") from exc
        raise

    raw_chains = data.get("currentChainTvls") or {}
    sorted_chains, selected_chain, selected_tvl = _rank_chains(raw_chains, chain)
    tvl_series = [float(pt["totalLiquidityUSD"]) for pt in (data.get("tvl") or []) if isinstance(pt, dict) and "totalLiquidityUSD" in pt]
    total_tvl = tvl_series[-1] if tvl_series else sum(val for _, val in sorted_chains)
    mcap_val = data.get("mcap")

    return {
        "source": "defillama",
        "slug": slug,
        "name": str(data.get("name") or slug),
        "symbol": str(data.get("symbol") or ""),
        "url": str(data.get("url") or ""),
        "mcap_usd": round(float(mcap_val), 2) if isinstance(mcap_val, (int, float)) else None,
        "total_tvl_usd": round(total_tvl, 2),
        "change_1d_pct": _pct_change(total_tvl, tvl_series[-2]) if len(tvl_series) >= 2 else None,
        "change_7d_pct": _pct_change(total_tvl, tvl_series[-8]) if len(tvl_series) >= 8 else None,
        "borrowed_usd": round(float(raw_chains.get("borrowed") or 0.0), 2),
        "staking_usd": round(float(raw_chains.get("staking") or 0.0), 2),
        "chain_count": len(sorted_chains),
        "top_chains": [{"chain": k, "tvl_usd": round(v, 2)} for k, v in sorted_chains[:10]],
        "selected_chain": selected_chain,
        "selected_chain_tvl_usd": selected_tvl,
    }


def get_evm_gas_oracle(chain: str = "base") -> dict[str, Any]:
    """Query live EIP-1559 base fee and 25/50/75th percentile priority fees via public EVM RPC."""
    raw_chain = (chain or "base").strip().lower()
    norm_chain = CHAIN_ALIASES.get(raw_chain, raw_chain)
    if norm_chain not in EVM_CHAIN_RPCS:
        supported = ", ".join(sorted(EVM_CHAIN_RPCS))
        raise ValueError(f"Unsupported EVM chain '{chain}'. Supported: {supported}.")

    rpc_payload = {"jsonrpc": "2.0", "id": 1, "method": "eth_feeHistory", "params": ["0x4", "latest", [25, 50, 75]]}
    resp = _fetch_json(EVM_CHAIN_RPCS[norm_chain], body=rpc_payload, timeout=10)
    if "error" in resp:
        raise RuntimeError(f"RPC error on {norm_chain}: {resp['error']}")
    result = resp.get("result") or {}
    base_fees, rewards = result.get("baseFeePerGas") or [], result.get("reward") or []
    if not base_fees or not rewards:
        raise RuntimeError(f"Incomplete eth_feeHistory response from {norm_chain} RPC.")

    base_gwei = round(int(base_fees[-1], 16) / 1e9, 6)
    latest_rewards = [round(int(hex_wei, 16) / 1e9, 6) for hex_wei in rewards[-1][:3]]
    while len(latest_rewards) < 3:
        latest_rewards.append(latest_rewards[-1] if latest_rewards else 0.0)
    prio = {"slow": latest_rewards[0], "standard": latest_rewards[1], "fast": latest_rewards[2]}
    max_fee = {tier: round(2.0 * base_gwei + pval, 6) for tier, pval in prio.items()}
    transfer_eth = round(((base_gwei + prio["standard"]) * 21_000) / 1e9, 9)
    congestion = "LOW" if base_gwei < 1.0 else ("NORMAL" if base_gwei < 25.0 else "ELEVATED")
    oldest_block = int(str(result.get("oldestBlock") or "0x0"), 16)

    return {
        "source": "evm_public_rpc",
        "chain": norm_chain,
        "latest_block": oldest_block + max(len(rewards) - 1, 0),
        "base_fee_gwei": base_gwei,
        "priority_fee_gwei": prio,
        "recommended_max_fee_gwei": max_fee,
        "native_transfer_est_eth": transfer_eth,
        "congestion_verdict": congestion,
    }
