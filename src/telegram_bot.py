"""Telegram Signal Bot webhook handler with Jupiter Referral Fee inline links."""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from analyzer_alpha import audit_solana_whales, get_jupiter_quote, get_polymarket_edge
from analyzer_chain import get_solana_trending
from analyzer_market import compute_crypto_indicators
from analyzer_solana import audit_solana_token_risk

LOGGER = logging.getLogger("x402-node.telegram")


def _jupiter_swap_url(mint: str) -> str:
    """Build Jupiter swap URL with optional JUPITER_REFERRAL_ACCOUNT fee attribution."""
    clean = mint.strip()
    url = f"https://jup.ag/swap/SOL-{urllib.parse.quote(clean)}"
    ref = (os.environ.get("JUPITER_REFERRAL_ACCOUNT") or "").strip()
    if ref:
        bps = (os.environ.get("JUPITER_FEE_BPS") or "50").strip()
        url = f"{url}?{urllib.parse.urlencode({'referrer': ref, 'feeBps': bps})}"
    return url


def _cmd_rug(arg: str) -> tuple[str, list[list[dict[str, str]]]]:
    res = audit_solana_token_risk(arg)
    liq = res.get("market", {}).get("total_liquidity_usd", 0)
    text = (
        f"Solana Token Risk: {res.get('symbol') or res['mint'][:8]}\n"
        f"Verdict: {res['verdict']} (Score {res['safety_score']}/100)\n"
        f"Liquidity: ${liq:,.0f} | Hint: {res['agent_action_hint']}"
    )
    buttons = [[
        {"text": "Swap on Jupiter", "url": _jupiter_swap_url(res["mint"])},
        {"text": "NeonForge API", "url": "https://neonforge-x402-node.onrender.com"},
    ]]
    return text, buttons


def _cmd_whales(arg: str) -> tuple[str, list[list[dict[str, str]]]]:
    res = audit_solana_whales(arg)
    text = (
        f"Whale Check ({res.get('symbol') or res['mint'][:8]}): {res['whale_verdict']}\n"
        f"Top1: {res['top1_pct']}% | Top5: {res['top5_pct']}% | Top10: {res['top10_pct']}%\n"
        f"Insiders: {res['insider_holders_count']} ({res['insider_pct']}%)"
    )
    return text, [[{"text": "Swap on Jupiter", "url": _jupiter_swap_url(res["mint"])}]]


def _cmd_poly(arg: str) -> tuple[str, list[list[dict[str, str]]]]:
    res = get_polymarket_edge(limit=4, query=arg)
    lines = ["Polymarket CLOB Edge Radar:"]
    for idx, m in enumerate(res.get("markets", []), 1):
        q = str(m.get("question") or "")[:65]
        lines.append(f"{idx}. {q}\n   mid={m.get('midpoint')} | spread={m.get('spread_bps')}bps | {m.get('edge_signal')}")
    if len(lines) == 1:
        lines.append("No matching active markets found.")
    return "\n".join(lines), [[{"text": "Live Terminal", "url": "https://neonforge-x402-node.onrender.com"}]]


def _cmd_quote(args: list[str]) -> tuple[str, list[list[dict[str, str]]]]:
    if not args:
        raise ValueError("Usage: /quote <in_mint_or_SOL> [out_or_USDC] [atomic_amount]")
    in_m = args[0]
    out_m = args[1] if len(args) >= 2 else "USDC"
    amt = int(args[2]) if len(args) >= 3 else 1_000_000_000
    res = get_jupiter_quote(in_m, out_m, amt, 50)
    text = (
        f"Jupiter V6 Quote: {res['in_amount']} -> {res['out_amount']}\n"
        f"Impact: {res['price_impact_pct']}% ({res['impact_verdict']}) | Hops: {res['hops']}"
    )
    return text, [[{"text": "Open Jupiter Swap", "url": _jupiter_swap_url(res["output_mint"])}]]


def _cmd_ta(args: list[str]) -> tuple[str, list[list[dict[str, str]]]]:
    if not args:
        raise ValueError("Usage: /ta <SYMBOL> [15m|1h|6h|1d]")
    sym = args[0]
    interval = args[1] if len(args) >= 2 else "1h"
    res = compute_crypto_indicators(sym, interval)
    text = (
        f"{res['symbol']} ({res['interval']}) @ ${res['price_usd']}\n"
        f"Trend: {res['trend_signal']} | RSI14: {res['rsi_14']} ({res['rsi_zone']})\n"
        f"EMA9/21: {res['ema_9']} / {res['ema_21']}"
    )
    return text, []


def _cmd_trending() -> tuple[str, list[list[dict[str, str]]]]:
    res = get_solana_trending(5)
    lines = ["Top Boosted Solana Tokens:"]
    for idx, t in enumerate(res.get("tokens", []), 1):
        lines.append(f"{idx}. {t.get('symbol') or '?'} ({t['mint'][:6]}..) liq=${t['liquidity_usd']:,.0f} [{t['risk_hint']}]")
    return "\n".join(lines), [[{"text": "Live Terminal", "url": "https://neonforge-x402-node.onrender.com"}]]


def format_command_reply(text: str) -> tuple[str, list[list[dict[str, str]]]]:
    """Parse one Telegram bot command and run the matching NeonForge alpha analyzer."""
    clean = (text or "").strip()
    parts = clean.split()
    cmd = parts[0].split("@", 1)[0].lower() if parts else "/help"
    args = parts[1:]

    if cmd in {"/start", "/help"}:
        return (
            "NeonForge Alpha Bot (0-key Solana + Polymarket Intel)\n"
            "/rug <mint> - RugCheck & DEX liquidity verdict\n"
            "/whales <mint> - Top-20 holder & insider check\n"
            "/poly [keyword] - Polymarket CLOB spread edge\n"
            "/quote <SOL|mint> [USDC] [amount] - Jupiter V6 quote\n"
            "/ta <SOL|BTC> [15m|1h|6h|1d] - EMA/RSI/MACD signal\n"
            "/trending - Top boosted Solana tokens",
            [[{"text": "Open Alpha Terminal", "url": "https://neonforge-x402-node.onrender.com"}]],
        )
    try:
        if cmd == "/rug":
            if not args:
                raise ValueError("Usage: /rug <solana_mint>")
            return _cmd_rug(args[0])
        if cmd == "/whales":
            if not args:
                raise ValueError("Usage: /whales <solana_mint>")
            return _cmd_whales(args[0])
        if cmd == "/poly":
            return _cmd_poly(" ".join(args))
        if cmd == "/quote":
            return _cmd_quote(args)
        if cmd == "/ta":
            return _cmd_ta(args)
        if cmd == "/trending":
            return _cmd_trending()
        return "Unknown command. Send /help for available NeonForge Alpha commands.", []
    except (ValueError, RuntimeError) as exc:
        LOGGER.warning("Telegram command %s error: %s", cmd, exc)
        return f"Check failed: {exc}", []


def _send_telegram_message(token: str, chat_id: int | str, text: str, keyboard: list[list[dict[str, str]]]) -> None:
    """Send formatted reply + inline buttons back to Telegram chat."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body: dict[str, Any] = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if keyboard:
        body["reply_markup"] = {"inline_keyboard": keyboard}
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
    except urllib.error.URLError as exc:
        LOGGER.warning("Telegram sendMessage failed: %s", exc)


def handle_telegram_webhook(raw_body: str, headers: Any) -> tuple[int, dict[str, Any]]:
    """Validate optional webhook secret, execute bot command, and reply via Bot API if configured."""
    expected_secret = (os.environ.get("TELEGRAM_WEBHOOK_SECRET") or "").strip()
    if expected_secret and (headers.get("X-Telegram-Bot-Api-Secret-Token") or "").strip() != expected_secret:
        return 403, {"error": "Invalid webhook secret"}

    try:
        update = json.loads(raw_body or "{}")
    except json.JSONDecodeError as exc:
        return 400, {"error": f"Invalid JSON update: {exc}"}

    msg = update.get("message") or update.get("edited_message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    text = str(msg.get("text") or "")
    if not text:
        return 200, {"ok": True, "ignored": True}

    reply, keyboard = format_command_reply(text)
    token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if token and chat_id is not None:
        _send_telegram_message(token, chat_id, reply, keyboard)
    return 200, {"ok": True, "configured": bool(token), "reply_preview": reply[:400], "buttons": keyboard}


def register_telegram_webhook_if_configured(base_url: str) -> bool:
    """Register Telegram bot webhook on HTTPS Render startup when TELEGRAM_BOT_TOKEN is configured."""
    token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    clean_base = (base_url or "").strip().rstrip("/")
    if not token or not clean_base.startswith("https://"):
        return False

    body: dict[str, Any] = {"url": f"{clean_base}/webhook/telegram", "drop_pending_updates": False}
    secret = (os.environ.get("TELEGRAM_WEBHOOK_SECRET") or "").strip()
    if secret:
        body["secret_token"] = secret
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/setWebhook",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        ok = bool(res.get("ok"))
        LOGGER.info("Telegram webhook registered: ok=%s", ok)
        return ok
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
        LOGGER.warning("Telegram webhook registration failed: %s", type(exc).__name__)
        return False
