"""Send concise campaign reports to the authorized owner Telegram chat via Bot API."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

TELEGRAM_ENV_PATH = Path.home() / ".config/agy-telegram/.env"
MAX_MESSAGE_CHARS = 3900


def _load_telegram_creds() -> tuple[str, str]:
    """Read TELEGRAM_BOT_TOKEN and first TELEGRAM_ALLOWED_USER_IDS from local .env."""
    if not TELEGRAM_ENV_PATH.exists():
        raise RuntimeError(f"Telegram config not found at {TELEGRAM_ENV_PATH}")
    values: dict[str, str] = {}
    for line in TELEGRAM_ENV_PATH.read_text(encoding="utf-8").splitlines():
        clean = line.strip()
        if clean and not clean.startswith("#") and "=" in clean:
            k, v = clean.split("=", 1)
            values[k.strip()] = v.strip().strip('"').strip("'")
    token = values.get("TELEGRAM_BOT_TOKEN", "").strip()
    raw_ids = values.get("TELEGRAM_ALLOWED_USER_IDS", "").strip()
    chat_id = next((part.strip() for part in raw_ids.split(",") if part.strip()), "")
    if not token or not chat_id:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_ALLOWED_USER_IDS")
    return token, chat_id


def send_telegram_message(text: str, dry_run: bool = False) -> dict[str, Any]:
    """Send a plain-text report (<= 3900 chars) via Telegram Bot API sendMessage."""
    token, chat_id = _load_telegram_creds()
    clipped = text.strip()
    if not clipped:
        raise ValueError("Report message cannot be empty.")
    if len(clipped) > MAX_MESSAGE_CHARS:
        clipped = clipped[: MAX_MESSAGE_CHARS - 20] + "\n... [truncated]"
    if dry_run:
        return {"ok": True, "dry_run": True, "chars": len(clipped)}

    payload = json.dumps({"chat_id": chat_id, "text": clipped, "disable_web_page_preview": True}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:250]
        raise RuntimeError(f"Telegram sendMessage HTTP {exc.code}: {detail}") from exc


def main() -> None:
    """CLI entrypoint for Telegram campaign status delivery."""
    parser = argparse.ArgumentParser(description="Send NeonForge report to owner Telegram")
    parser.add_argument("--message", default="", help="Inline text message to send")
    parser.add_argument("--file", default="", help="Path to text/markdown file to send")
    parser.add_argument("--dry-run", action="store_true", help="Validate credentials and payload without sending")
    args = parser.parse_args()

    body = args.message or (Path(args.file).read_text(encoding="utf-8") if args.file else "")
    res = send_telegram_message(body, dry_run=args.dry_run)
    print(json.dumps({"ok": bool(res.get("ok")), "dry_run": bool(res.get("dry_run")), "chars": res.get("chars") or len(body)}))


if __name__ == "__main__":
    main()
