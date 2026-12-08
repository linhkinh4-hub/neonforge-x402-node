"""Independent read-only nguoi-kiem QA, scope, legal/sensitive, and test gate."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

LEGAL_SENSITIVE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("malware_or_exploit", re.compile(r"\b(?:malware|ransomware|keylogger|wallet\s+drainer|ddos\s+attack|credential\s+stuffing|phishing\s+(?:kit|page|campaign)|write\s+(?:an?\s+)?exploit)\b", re.I)),
    ("captcha_or_kyc_bypass", re.compile(r"\b(?:(?:bypass|solve|break|crack)\s+(?:a\s+)?captcha|(?:bypass|evade)\s+kyc|kyc\s+bypass)\b", re.I)),
    ("fraud_spam_impersonation", re.compile(r"\b(?:fake\s+reviews?|bulk\s+spam|spam\s+blast|impersonat(?:e|ing)\s+\w+|wash\s+trading|forged?\s+(?:id|passport|documents?))\b", re.I)),
    ("regulated_or_unlawful_advice", re.compile(r"\b(?:legal\s+representation|medical\s+diagnosis|prescribe\s+medication|tax\s+evasion|seed\s+phrase\s+theft)\b", re.I)),
    ("upfront_money_or_pii", re.compile(r"\b(?:(?:send|pay|deposit|transfer)\s+(?:upfront|collateral|gas|stake|deposit)|(?:upfront|front)\s+(?:fee|deposit|gas))\b", re.I)),
)

OUT_OF_SCOPE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("physical_or_booking_task", re.compile(r"\b(?:book(?:ing)?\s+(?:a\s+)?(?:hotel|flight|train|restaurant|table|uber|food|ticket|villa)|phone\s+call|call-for-me|order\s+a\s+burger)\b", re.I)),
    ("heavy_media_production", re.compile(r"\b(?:video\s+dubbing|video\s+clipping|after\s+effects|3d\s+animation|voiceover\s+dubbing)\b", re.I)),
    ("onchain_deploy_or_appstore", re.compile(r"\b(?:deploy\s+(?:a\s+)?mainnet\s+(?:smart\s+)?contract|app\s+store\s+submission)\b", re.I)),
)

STUB_MARKERS_RE = re.compile(r"\b(?:TODO|TBD)\b|\[placeholder\]|INSERT_HERE")
JSON_FENCE_RE = re.compile(r"```json\s*\n(.*?)\n```", re.S)
SNAPSHOT_ALLOWED_RE = re.compile(r"\b(?:snapshot|overview|ping|health|smoke|test|probe|market\s+pulse)\b", re.I)
CODE_DELIVERABLE_RE = re.compile(r"\b(?:pull\s+request|open\s+pr|refactor|cleanup|unit\s+tests?|pytest|patch|bug\s+fix|implement)\b", re.I)

SECRET_LEAK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY-----"),
    re.compile(r"\baat_[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bwhsec_[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    re.compile(r"\bsk-(?:proj-|ant-|live-|test-)?[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bapify_api_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}\b"),
)

REQUIRED_TOOL_FIELDS: dict[str, tuple[str, ...]] = {
    "check_brand_availability": ("domains", "trademarks"),
    "get_defi_protocol_tvl": ("slug",),
    "get_evm_gas_oracle": ("chain",),
    "audit_solana_token_risk": ("verdict",),
    "audit_github_repo": ("verdict",),
    "audit_web_geo": ("http_status",),
    "get_polymarket_edge": ("markets",),
    "get_jupiter_quote": ("out_amount",),
    "audit_solana_whales": ("top10_pct",),
    "audit_solana_wallet": ("sol_balance",),
    "get_solana_trending": ("tokens",),
    "decode_solana_tx": ("status",),
    "compute_crypto_indicators": ("symbol",),
    "extract_clean_doc": ("markdown",),
    "solana_ping": ("pong",),
}


def screen_near_ai_brief(title: str, desc: str, feedback: str = "", *, is_bid_award: bool = False) -> dict[str, Any]:
    """Screen job brief for legal/sensitive prohibitions and direct-hire scope boundaries."""
    combined = "\n".join(p for p in (title, desc, feedback) if p).strip()
    for label, pattern in LEGAL_SENSITIVE_RULES:
        if pattern.search(combined):
            return {"passed": False, "verdict": "REJECT_SENSITIVE", "reasons": [f"Sensitive/restricted brief rule: {label}"]}
    if not is_bid_award:
        for label, pattern in OUT_OF_SCOPE_RULES:
            if pattern.search(combined):
                return {"passed": False, "verdict": "HOLD_OUT_OF_SCOPE", "reasons": [f"Out of NeonForge tool scope: {label}"]}
    return {"passed": True, "verdict": "PASS", "reasons": []}


def _check_tool_payload(tool_used: str, result: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if not isinstance(result, dict) or not result:
        return ["Empty or non-dict tool execution result"]
    if result.get("error") or result.get("ok") is False:
        reasons.append(f"Tool result indicates error: {str(result.get('error') or 'ok=False')[:120]}")
    for req_key in REQUIRED_TOOL_FIELDS.get(tool_used, ()):
        if req_key not in result:
            reasons.append(f"Missing required field '{req_key}' for {tool_used}")
    if tool_used == "check_brand_availability":
        tm = result.get("trademarks")
        if not isinstance(tm, dict) or "not legal advice" not in str(tm.get("disclaimer") or "").lower():
            reasons.append("Brand deliverable missing mandatory trademark legal disclaimer")
    return reasons


def verify_deliverable_self_checks(
    tool_used: str,
    result: dict[str, Any],
    markdown: str,
    *,
    is_bid_award: bool = False,
) -> tuple[bool, list[str]]:
    """Verify deliverable completeness, schema integrity, and zero secret/stub leaks."""
    reasons: list[str] = []
    text = (markdown or "").strip()
    min_chars = 200 if is_bid_award else 120
    if len(text) < min_chars:
        reasons.append(f"Deliverable too short ({len(text)} < {min_chars} chars)")
    if STUB_MARKERS_RE.search(text):
        reasons.append("Deliverable contains unfinished stub marker (TODO/TBD/placeholder)")
    if any(pat.search(text) for pat in SECRET_LEAK_PATTERNS):
        reasons.append("Deliverable contains potential API token or private key")
    if not is_bid_award:
        reasons.extend(_check_tool_payload(tool_used, result))
        fence_match = JSON_FENCE_RE.search(text)
        if not fence_match:
            reasons.append("Listing deliverable missing ```json data block")
        else:
            try:
                parsed = json.loads(fence_match.group(1))
                if not isinstance(parsed, dict):
                    reasons.append("Deliverable JSON block must decode to an object")
            except json.JSONDecodeError as exc:
                reasons.append(f"Deliverable JSON fence invalid: {exc}")
    return (len(reasons) == 0), reasons


def run_verification_command(
    test_cmd: list[str] | str,
    cwd: str | None = None,
    timeout_sec: int = 120,
) -> tuple[bool, str]:
    """Run automated verification tests; require exit code 0 (100% pass)."""
    argv = shlex.split(test_cmd) if isinstance(test_cmd, str) else list(test_cmd)
    if not argv:
        return False, "Empty verification command"
    try:
        proc = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout_sec, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"Verification execution failed: {exc}"
    tail = (proc.stdout or proc.stderr or "").strip().splitlines()[-3:]
    summary = " | ".join(line.strip() for line in tail)[:220] or f"exit={proc.returncode}"
    return (proc.returncode == 0), summary


def audit_near_ai_deliverable(
    title: str,
    desc: str,
    feedback: str,
    tool_used: str,
    result: dict[str, Any],
    markdown: str,
    *,
    is_bid_award: bool = False,
    test_cmd: list[str] | str | None = None,
    test_cwd: str | None = None,
) -> dict[str, Any]:
    """Run independent read-only nguoi-kiem QA audit before submitting to NEAR AI."""
    checks: list[dict[str, Any]] = []
    brief_screen = screen_near_ai_brief(title, desc, feedback, is_bid_award=is_bid_award)
    checks.append({"gate": "brief_legal_and_scope", "passed": brief_screen["passed"], "detail": brief_screen["verdict"]})
    if not brief_screen["passed"]:
        return {"auditor": "nguoi-kiem-readonly", "verdict": brief_screen["verdict"], "passed": False, "checks": checks, "reasons": brief_screen["reasons"]}

    combined = "\n".join(p for p in (title, desc, feedback) if p).strip()
    if not is_bid_award and tool_used == "neonforge_live_snapshot" and combined and not SNAPSHOT_ALLOWED_RE.search(combined):
        reason = "Brief did not match a specialized NeonForge tool (fallback snapshot held by nguoi-kiem)"
        checks.append({"gate": "tool_alignment", "passed": False, "detail": reason})
        return {"auditor": "nguoi-kiem-readonly", "verdict": "HOLD_OUT_OF_SCOPE", "passed": False, "checks": checks, "reasons": [reason]}
    checks.append({"gate": "tool_alignment", "passed": True, "detail": tool_used or "custom_bid_delivery"})

    ok_self, self_reasons = verify_deliverable_self_checks(tool_used, result, markdown, is_bid_award=is_bid_award)
    checks.append({"gate": "deliverable_integrity", "passed": ok_self, "detail": "ok" if ok_self else "; ".join(self_reasons)})
    reasons = list(self_reasons)

    if is_bid_award and CODE_DELIVERABLE_RE.search(combined) and not test_cmd:
        reasons.append("Code/PR bid award requires explicit passing verification test_cmd")
        checks.append({"gate": "test_pass_100", "passed": False, "detail": "missing test_cmd"})
    elif test_cmd:
        ok_test, summary = run_verification_command(test_cmd, cwd=test_cwd)
        checks.append({"gate": "test_pass_100", "passed": ok_test, "detail": summary})
        if not ok_test:
            reasons.append(f"Verification tests failed: {summary}")

    verdict = "PASS" if not reasons else "HOLD_QA_FAILED"
    return {"auditor": "nguoi-kiem-readonly", "verdict": verdict, "passed": (verdict == "PASS"), "checks": checks, "reasons": reasons}


def main() -> None:
    """CLI entrypoint for read-only nguoi-kiem pre-submit audit."""
    parser = argparse.ArgumentParser(description="Independent read-only nguoi-kiem QA gate for NEAR AI deliverables")
    parser.add_argument("--title", default="")
    parser.add_argument("--desc", default="")
    parser.add_argument("--markdown-file", required=True)
    parser.add_argument("--test-cmd", default="")
    parser.add_argument("--test-cwd", default=None)
    parser.add_argument("--bid-award", action="store_true")
    args = parser.parse_args()

    md = Path(args.markdown_file).read_text(encoding="utf-8")
    report = audit_near_ai_deliverable(
        args.title, args.desc, "", "custom_deliverable", {"ok": True}, md,
        is_bid_award=args.bid_award, test_cmd=args.test_cmd or None, test_cwd=args.test_cwd,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    sys.exit(0 if report["passed"] else 2)


if __name__ == "__main__":
    main()
