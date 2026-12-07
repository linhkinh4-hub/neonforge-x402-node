"""4-hour GitHub Actions Telegram Channel Alpha Broadcaster with Jupiter referral CTA."""

from __future__ import annotations

import argparse
import json
import logging
import os
import urllib.error
import urllib.request
from typing import Any

from analyzer_alpha import get_polymarket_edge
from analyzer_chain import get_solana_trending
from analyzer_market import compute_crypto_indicators
from config import utc_now_iso
from telegram_bot import _jupiter_swap_url

LOGGER = logging.getLogger("x402-node.broadcast")
LIVE_URL = "https://neonforge-x402-node.onrender.com"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


def build_alpha_digest() -> tuple[str, list[list[dict[str, str]]]]:
    """Collect SOL indicators, Polymarket CLOB edge, and Solana trending into a Telegram digest."""
    lines = [f"NeonForge 4h Alpha Radar ({utc_now_iso()})"]

    try:
        sol = compute_crypto_indicators("SOL", "1h")
        lines.append(
            f"\nSOL (1h): ${sol['price_usd']} | {sol['trend_signal']} | RSI14={sol['rsi_14']} ({sol['rsi_zone']})"
        )
    except Exception as exc:
        LOGGER.warning("SOL indicators unavailable for broadcast: %s", exc)

    try:
        poly = get_polymarket_edge(limit=3)
        markets = poly.get("markets") or []
        if markets:
            lines.append("\nPolymarket CLOB Edge:")
            for idx, m in enumerate(markets, 1):
                q = str(m.get("question") or "")[:60]
                lines.append(f"{idx}. {q} | mid={m.get('midpoint')} spread={m.get('spread_bps')}bps [{m.get('edge_signal')}]")
    except Exception as exc:
        LOGGER.warning("Polymarket edge unavailable for broadcast: %s", exc)

    try:
        tr = get_solana_trending(limit=3)
        tokens = tr.get("tokens") or []
        if tokens:
            lines.append("\nSolana Boosted:")
            for idx, t in enumerate(tokens, 1):
                lines.append(f"{idx}. {t.get('symbol') or '?'} ({t['mint'][:6]}..) liq=${t['liquidity_usd']:,.0f} [{t['risk_hint']}]")
    except Exception as exc:
        LOGGER.warning("Solana trending unavailable for broadcast: %s", exc)

    lines.append(f"\nLive Terminal & x402 API: {LIVE_URL}")
    keyboard = [[
        {"text": "Live Alpha Terminal", "url": LIVE_URL},
        {"text": "Swap SOL on Jupiter", "url": _jupiter_swap_url(USDC_MINT)},
    ]]
    return "\n".join(lines)[:1500], keyboard


def send_channel_digest(
    token: str,
    channel_id: str,
    text: str,
    keyboard: list[list[dict[str, str]]],
) -> dict[str, Any]:
    """Post formatted alpha digest with inline buttons to a public Telegram channel."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": channel_id,
        "text": text,
        "disable_web_page_preview": True,
        "reply_markup": {"inline_keyboard": keyboard},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Telegram channel sendMessage failed: {exc}") from exc


def main() -> None:
    """CLI entrypoint for scheduled GitHub Actions broadcast or --dry-run."""
    parser = argparse.ArgumentParser(description="NeonForge 4h Telegram Alpha Broadcaster")
    parser.add_argument("--dry-run", action="store_true", help="Print digest JSON without sending to Telegram")
    args = parser.parse_args()

    text, keyboard = build_alpha_digest()
    if args.dry_run:
        print(json.dumps({"ok": True, "dry_run": True, "text": text, "buttons": keyboard}, indent=2))
        return

    token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    channel_id = (os.environ.get("TELEGRAM_CHANNEL_ID") or "").strip()
    if not token or not channel_id:
        LOGGER.info("Skipping broadcast: TELEGRAM_BOT_TOKEN or TELEGRAM_CHANNEL_ID not configured.")
        return

    res = send_channel_digest(token, channel_id, text, keyboard)
    LOGGER.info("Broadcast sent successfully: ok=%s", res.get("ok"))


if __name__ == "__main__":
    main()
