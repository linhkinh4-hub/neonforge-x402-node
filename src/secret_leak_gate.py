#!/usr/bin/env python3
"""Deterministic pre-commit & runtime secret-leak scanner for Web3/Solana AI agents.

Blocks accidental exposure of Solana 64-byte JSON keypair arrays, 32-byte hex
EVM private keys, GitHub PATs, LLM API keys, and live Bearer tokens before an
autonomous agent commits code or posts public artifacts.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class SecretFinding:
    file: str
    line: int
    rule: str
    snippet: str


SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("solana_keypair_json", re.compile(r"\[\s*(?:\d{1,3}\s*,\s*){63}\d{1,3}\s*\]")),
    ("evm_hex_private_key", re.compile(r"(?i)(?:private[_-]?key|privkey|secret)\s*[:=]\s*['\"]?0x[a-f0-9]{64}['\"]?")),
    ("github_pat", re.compile(r"\b(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("openai_or_anthropic_key", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("bearer_literal", re.compile(r"(?i)Authorization['\"]?\s*[:=]\s*['\"]Bearer\s+[A-Za-z0-9._-]{24,}['\"]")),
    ("env_secret_assignment", re.compile(r"(?i)^[A-Z0-9_]*(?:API_KEY|SECRET|PRIVATE_KEY|ACCESS_TOKEN)\s*=\s*['\"]?[A-Za-z0-9._/+=-]{20,}['\"]?$")),
)

SAFE_MARKERS = (
    "example",
    "placeholder",
    "your_key",
    "your_token",
    "dummy",
    "fake_",
    "redacted",
    "xxxx",
    "<token>",
    "<secret>",
)

SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules", ".mypy_cache", ".pytest_cache"}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".zip", ".gz", ".ico", ".woff2"}


def shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    counts: dict[str, int] = {}
    for ch in text:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(text)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def _is_safe_placeholder(line: str) -> bool:
    low = line.lower()
    return any(marker in low for marker in SAFE_MARKERS)


def scan_text(content: str, *, filename: str = "<memory>") -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    for idx, line in enumerate(content.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or _is_safe_placeholder(stripped):
            continue
        for rule_name, pattern in SECRET_PATTERNS:
            m = pattern.search(stripped)
            if not m:
                continue
            token = m.group(0)
            # Reduce false positives on repeated-character test strings
            if rule_name != "solana_keypair_json" and shannon_entropy(token) < 2.8:
                continue
            redacted = token[:6] + "...[REDACTED]..." + token[-4:] if len(token) > 16 else "[REDACTED]"
            findings.append(SecretFinding(file=filename, line=idx, rule=rule_name, snippet=redacted))
            break
    return findings


def iter_scannable_files(root: Path) -> Iterable[Path]:
    if root.is_file():
        yield root
        return
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if not p.is_file() or p.suffix.lower() in BINARY_SUFFIXES:
            continue
        yield p


def scan_path(root: Path) -> list[SecretFinding]:
    all_findings: list[SecretFinding] = []
    for path in iter_scannable_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = str(path.relative_to(root)) if root.is_dir() else path.name
        all_findings.extend(scan_text(text, filename=rel))
    return all_findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan repository for leaked Web3/API secrets.")
    parser.add_argument("--path", type=Path, default=Path("."), help="Directory or file to scan.")
    args = parser.parse_args(argv)

    findings = scan_path(args.path)
    payload = {
        "scanned": str(args.path),
        "clean": len(findings) == 0,
        "finding_count": len(findings),
        "findings": [asdict(f) for f in findings],
    }
    print(json.dumps(payload, indent=2))
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
