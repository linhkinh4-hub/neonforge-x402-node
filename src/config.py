"""Configuration, revenue ledger, and secure token loader for NeonForge x402 Node."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
LOGGER = logging.getLogger("x402-node.config")

LAB_ROOT: Path = Path(__file__).resolve().parent.parent
STATE_DIR: Path = LAB_ROOT / "state"
CONFIG_PATH: Path = STATE_DIR / "node_config.json"
LEDGER_PATH: Path = STATE_DIR / "revenue_ledger.jsonl"

_GH_TOKEN_LOADED = False
_GH_TOKEN_CACHE: str | None = None


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_config() -> dict[str, Any]:
    """Load node configuration from state/node_config.json."""
    with CONFIG_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def append_ledger(record: dict[str, Any]) -> None:
    """Append a structured event record to state/revenue_ledger.jsonl."""
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {"ts": utc_now_iso(), **record}
    with LEDGER_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_recent_ledger(limit: int = 20) -> list[dict[str, Any]]:
    """Read the most recent JSONL entries from state/revenue_ledger.jsonl."""
    if not LEDGER_PATH.exists():
        return []
    lines = LEDGER_PATH.read_text(encoding="utf-8").splitlines()
    entries: list[dict[str, Any]] = []
    for line in lines[-limit:]:
        if not line.strip():
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError as exc:
            LOGGER.warning("Skipping malformed ledger line: %s", exc)
    return list(reversed(entries))


def _normalize_token(raw: str) -> str | None:
    """Strip quotes/whitespace and fix accidental doubled github_pat_ prefix."""
    val = raw.strip().strip('"').strip("'")
    if val.startswith("github_pat_github_pat_"):
        val = "github_pat_" + val[len("github_pat_github_pat_"):]
    return val or None


def load_github_token() -> str | None:
    """Read read-only GitHub token from env or ~/.config/auto-bounty/github.env."""
    global _GH_TOKEN_LOADED, _GH_TOKEN_CACHE
    if _GH_TOKEN_LOADED:
        return _GH_TOKEN_CACHE
    _GH_TOKEN_LOADED = True

    for env_key in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(env_key):
            _GH_TOKEN_CACHE = _normalize_token(os.environ[env_key])
            return _GH_TOKEN_CACHE

    env_file = Path.home() / ".config/auto-bounty/github.env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("GITHUB_TOKEN="):
                _GH_TOKEN_CACHE = _normalize_token(line.split("=", 1)[1])
                return _GH_TOKEN_CACHE
    return None
