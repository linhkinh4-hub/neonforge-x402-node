"""Interactive NeonForge Alpha Terminal UI with 60s TTL cached live previews."""

from __future__ import annotations

import html
import os
import threading
import time
import urllib.parse
from typing import Any

from analyzer_alpha import audit_solana_whales, get_polymarket_edge
from analyzer_chain import get_solana_trending
from analyzer_solana import audit_solana_token_risk
from openapi_spec import ROUTE_SPECS, format_usdc_str

CACHE_TTL_SEC = 60.0
_LOCK = threading.Lock()
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _cache_get(key: str) -> dict[str, Any] | None:
    with _LOCK:
        item = _CACHE.get(key)
        if item and (time.monotonic() - item[0]) < CACHE_TTL_SEC:
            return item[1]
    return None


def _cache_set(key: str, val: dict[str, Any]) -> None:
    with _LOCK:
        if len(_CACHE) >= 64:
            oldest = min(_CACHE, key=lambda k: _CACHE[k][0])
            _CACHE.pop(oldest, None)
        _CACHE[key] = (time.monotonic(), val)


def _jupiter_swap_url(mint: str) -> str:
    url = f"https://jup.ag/swap/SOL-{urllib.parse.quote(mint)}"
    ref = (os.environ.get("JUPITER_REFERRAL_ACCOUNT") or "").strip()
    if ref:
        bps = (os.environ.get("JUPITER_FEE_BPS") or "50").strip()
        url = f"{url}?{urllib.parse.urlencode({'referrer': ref, 'feeBps': bps})}"
    return url


def get_cached_radar() -> dict[str, Any]:
    """Return 60s-cached live Polymarket CLOB spreads and trending Solana tokens."""
    cached = _cache_get("radar")
    if cached is not None:
        return cached

    poly: dict[str, Any]
    trending: dict[str, Any]
    try:
        poly = get_polymarket_edge(limit=3)
    except Exception as exc:
        poly = {"markets": [], "error": str(exc)}
    try:
        trending = get_solana_trending(limit=4)
    except Exception as exc:
        trending = {"tokens": [], "error": str(exc)}

    data = {"polymarket": poly, "trending": trending, "cached_ttl_sec": int(CACHE_TTL_SEC)}
    _cache_set("radar", data)
    return data


def get_cached_token_preview(mint: str) -> dict[str, Any]:
    """Return 60s-cached rug + whale preview for a Solana SPL token mint."""
    clean = mint.strip()
    if not clean:
        raise ValueError("Missing required query parameter 'mint'.")
    cached = _cache_get(f"tok:{clean}")
    if cached is not None:
        return cached

    risk = audit_solana_token_risk(clean)
    try:
        whales = audit_solana_whales(clean)
    except Exception:
        whales = {"top10_pct": None, "whale_verdict": "UNAVAILABLE"}

    preview = {
        "mint": clean,
        "symbol": risk.get("symbol") or whales.get("symbol"),
        "verdict": risk.get("verdict"),
        "safety_score": risk.get("safety_score"),
        "agent_action_hint": risk.get("agent_action_hint"),
        "liquidity_usd": (risk.get("market") or {}).get("total_liquidity_usd"),
        "top10_pct": whales.get("top10_pct"),
        "whale_verdict": whales.get("whale_verdict"),
        "jupiter_swap_url": _jupiter_swap_url(clean),
    }
    _cache_set(f"tok:{clean}", preview)
    return preview


def _terminal_script() -> str:
    return (
        "<script>"
        "async function scanToken(m){"
        "if(m)document.getElementById('mintIn').value=m;"
        "const val=document.getElementById('mintIn').value.trim();"
        "const out=document.getElementById('tokOut');"
        "if(!val){out.textContent='Enter a Solana SPL mint address.';return;}"
        "out.textContent='Scanning RugCheck + DexScreener + Top20 whales...';"
        "try{const r=await fetch('/api/preview/token?mint='+encodeURIComponent(val));const d=await r.json();"
        "if(!r.ok){out.textContent='Error: '+(d.error||r.status);return;}"
        "out.innerHTML='';const s=document.createElement('div');"
        "s.textContent=(d.symbol||d.mint.slice(0,8))+' · '+d.verdict+' ('+d.safety_score+'/100) · '+d.agent_action_hint+' · Liq $'+Number(d.liquidity_usd||0).toLocaleString()+' · Top10 '+d.top10_pct+'% ('+d.whale_verdict+')';"
        "const a=document.createElement('a');a.href=d.jupiter_swap_url;a.target='_blank';a.rel='noopener';a.className='btn';a.textContent='Swap on Jupiter';"
        "out.appendChild(s);out.appendChild(a);}catch(e){out.textContent='Fetch error: '+e;}}"
        "async function loadRadar(){"
        "const box=document.getElementById('radarBox');"
        "try{const r=await fetch('/api/preview/radar');const d=await r.json();"
        "box.innerHTML='';"
        "(d.polymarket.markets||[]).forEach(m=>{const p=document.createElement('div');p.className='row';"
        "p.textContent='[Poly] '+m.question+' — mid '+m.midpoint+' | spread '+m.spread_bps+'bps | '+m.edge_signal;box.appendChild(p);});"
        "(d.trending.tokens||[]).forEach(t=>{const p=document.createElement('div');p.className='row';"
        "p.textContent='[SOL] '+(t.symbol||'?')+' ('+t.mint.slice(0,6)+'..) — Liq $'+Number(t.liquidity_usd||0).toLocaleString()+' | 24h '+t.price_change_24h_pct+'% | '+t.risk_hint;box.appendChild(p);});"
        "}catch(e){box.textContent='Radar unavailable: '+e;}}"
        "loadRadar();"
        "</script>"
    )


def render_alpha_terminal_html(cfg: dict[str, Any], evm_pay_to: str | None, events: list[dict[str, Any]]) -> str:
    """Render interactive NeonForge Alpha Terminal HTML with live radar, scanner, & protocol links."""
    pricing = cfg.get("pricing_micro_usdc", {})
    rows = "".join(
        f"<tr><td>{html.escape(str(e.get('ts', '')))}</td><td>{html.escape(str(e.get('event', '')))}</td>"
        f"<td>{html.escape(str(e.get('route', '')))}</td><td>{html.escape(str(e.get('amount_micro_usdc', '')))}</td></tr>"
        for e in events
    ) or "<tr><td colspan='4'>No x402 settlements yet (awaiting first paid call).</td></tr>"
    endpoints = "".join(
        f"<li><code>GET|POST {html.escape(p)}</code> — <b>{format_usdc_str(int(pricing.get(p, 5000)))} USDC</b>: {html.escape(str(s['description']))}</li>"
        for p, s in ROUTE_SPECS.items()
    )
    evm_part = f" | Base EVM: <code>{html.escape(evm_pay_to)}</code>" if evm_pay_to else ""
    count = len(ROUTE_SPECS)
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<link rel='icon' type='image/svg+xml' href='/favicon.svg'>"
        "<title>NeonForge Alpha Terminal · x402 / MCP / A2A</title>"
        "<style>body{font-family:system-ui,-apple-system,sans-serif;background:#0b1120;color:#e2e8f0;max-width:920px;margin:1.5rem auto;padding:0 1rem;line-height:1.45}"
        ".card{background:#111c33;border:1px solid #1e293b;border-radius:10px;padding:1rem;margin:1rem 0}"
        "code{background:#1e293b;padding:2px 6px;border-radius:4px;font-size:.86rem}a{color:#38bdf8}"
        "input{background:#0f172a;color:#f8fafc;border:1px solid #334155;border-radius:6px;padding:8px 10px;width:360px;max-width:100%}"
        "button,.btn{display:inline-block;margin:.35rem .35rem 0 0;padding:7px 12px;border-radius:6px;border:0;background:#0284c7;color:#fff;font-weight:600;cursor:pointer;text-decoration:none;font-size:.88rem}"
        ".row{padding:.35rem 0;border-bottom:1px solid #1e293b;font-size:.9rem}table{width:100%;border-collapse:collapse}th,td{border:1px solid #1e293b;padding:6px 8px;text-align:left;font-size:.84rem}</style></head><body>"
        "<h1>NeonForge Alpha Terminal</h1>"
        f"<p>Solana USDC: <code>{html.escape(cfg['pay_to_solana'])}</code>{evm_part} | PayAI: <code>{html.escape(cfg['facilitator_url'])}</code></p>"
        "<p>Protocols: <a href='/openapi.json'>OpenAPI 3.1</a> · <a href='/.well-known/agent.json'>A2A Agent Card</a> · "
        "<code>POST /mcp</code> (Streamable MCP) · <a href='/.well-known/x402'>x402 Catalog</a> · <a href='/llms.txt'>/llms.txt</a> · "
        "<a href='https://www.x402scan.com/server/3ae136cf-fa74-4333-a12d-290a40ceb535'>x402scan (26/26)</a> · "
        "<a href='https://glama.ai/mcp/servers/linhkinh4-hub/neonforge-x402-node'>Glama MCP</a> · "
        "<a href='https://glama.ai/mcp/connectors/com.onrender.neonforge-x402-node/neon-forge-x402-node'>Glama Connector</a> · "
        "<a href='https://t.me/neonforge_alpha_live'>Telegram 4h Signal</a> · "
        "<a href='https://apify.com/rational_folder/neonforge-solana-polymarket-intel'>Apify Actor</a> · "
        "<a href='https://github.com/linhkinh4-hub/neonforge-x402-node'>GitHub</a></p>"
        "<div class='card'><h2>Live Solana Rug + Whale Quick-Check</h2>"
        "<input id='mintIn' value='DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263' placeholder='Solana SPL mint address'/> "
        "<button onclick='scanToken()'>Scan Token</button>"
        "<button onclick=\"scanToken('DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263')\">BONK</button>"
        "<button onclick=\"scanToken('JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN')\">JUP</button>"
        "<div id='tokOut' style='margin-top:.7rem;font-size:.92rem'></div></div>"
        "<div class='card'><h2>Live Polymarket CLOB Spreads & Trending Solana</h2><div id='radarBox'>Loading live feeds...</div></div>"
        f"<div class='card'><h2>Paid x402 v2 & HTTP MCP Endpoints ({count} Tools / {count * 2} Routes)</h2><ul>{endpoints}</ul></div>"
        "<div class='card'><h2>Connect Any MCP Client</h2><pre><code>{\"mcpServers\":{\"neonforge\":{\"url\":\"https://neonforge-x402-node.onrender.com/mcp\"}}}</code></pre></div>"
        f"<div class='card'><h2>Recent Telemetry</h2><table><tr><th>UTC</th><th>Event</th><th>Route</th><th>MicroUSDC</th></tr>{rows}</table></div>"
        f"{_terminal_script()}</body></html>"
    )
