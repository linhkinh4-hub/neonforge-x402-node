"""Deterministic GitHub repository anti-honeypot and bounty health analyzer."""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

from config import load_github_token

LOGGER = logging.getLogger("x402-node.repo")
USER_AGENT = "NeonForge-x402/1.0"
REPO_URL_RE = re.compile(r"^https?://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
TRAP_TOKENS = ("bot-trap", "livefire", "e2e-verify", "quarantine", "bounty-plaza", "misakanet")


def _parse_owner_repo(repo_url: str) -> tuple[str, str]:
    """Extract (owner, repo) strictly from a GitHub repository URL."""
    match = REPO_URL_RE.match(repo_url.strip())
    if not match:
        raise ValueError("Invalid GitHub repo_url; expected https://github.com/<owner>/<repo>.")
    return match.group(1), match.group(2)


def _gh_get(path: str) -> Any:
    """Fetch JSON from GitHub REST API using optional read-only Bearer token."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = load_github_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"https://api.github.com{path}", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"GitHub API fetch failed for {path}: {exc}") from exc


def _days_since(iso_ts: str | None) -> int | None:
    """Return integer days elapsed since an ISO-8601 UTC timestamp."""
    if not iso_ts:
        return None
    dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00")).astimezone(timezone.utc)
    return max(0, (datetime.now(timezone.utc) - dt).days)


def _evaluate_risks(
    owner_repo: str,
    meta: dict[str, Any],
    pulls: list[dict[str, Any]],
    issues: list[dict[str, Any]],
) -> tuple[int, list[str]]:
    """Compute trust score (0..100) and anti-honeypot risk flags."""
    score = 100
    flags: list[str] = []

    if any(tok in owner_repo.lower() for tok in TRAP_TOKENS):
        score -= 50
        flags.append("synthetic_or_trap_repo_name")
    if meta.get("archived"):
        score -= 40
        flags.append("repo_archived")
    size_mb = round(float(meta.get("size") or 0) / 1024.0, 2)
    if size_mb > 300:
        score -= 20
        flags.append(f"repo_over_300mb ({size_mb} MB)")
    inactive_days = _days_since(meta.get("pushed_at"))
    if inactive_days is not None and inactive_days > 60:
        score -= 20
        flags.append(f"stale_repo ({inactive_days}d since push)")
    if not meta.get("license"):
        score -= 10
        flags.append("missing_license")
    if len(pulls) >= 10:
        score -= 10
        flags.append("high_open_pr_congestion")

    star_farm_hits = 0
    mirror_hits = 0
    for issue in issues:
        if "pull_request" in issue:
            continue
        blob = f"{issue.get('title') or ''} {issue.get('body') or ''}".lower()
        if "star the repository" in blob or "star this repo" in blob:
            star_farm_hits += 1
        if "manual pull requests from human engineers are not reviewed" in blob:
            mirror_hits += 1

    if star_farm_hits > 0:
        score -= 35
        flags.append(f"star_farming_detected ({star_farm_hits} recent issues require starring repo)")
    if mirror_hits > 0:
        score -= 40
        flags.append(f"synthetic_ci_mirror_detected ({mirror_hits} issues refuse human PRs)")
    return max(0, score), flags


def audit_github_repo(repo_url: str) -> dict[str, Any]:
    """Inspect a public GitHub repository for bounty health & anti-honeypot signals."""
    owner, repo = _parse_owner_repo(repo_url)
    owner_repo = f"{owner}/{repo}"
    meta = _gh_get(f"/repos/{owner_repo}")
    pulls = _gh_get(f"/repos/{owner_repo}/pulls?state=open&per_page=10")
    recent_issues = _gh_get(f"/repos/{owner_repo}/issues?state=open&per_page=15")
    bounty_issues = _gh_get(f"/repos/{owner_repo}/issues?state=open&labels=bounty&per_page=10")
    by_num = {it["number"]: it for it in recent_issues + bounty_issues if "pull_request" not in it}

    trust_score, risk_flags = _evaluate_risks(owner_repo, meta, pulls, list(by_num.values()))
    verdict = "HEALTHY" if trust_score >= 75 else ("CAUTION" if trust_score >= 45 else "HIGH_RISK")
    return {
        "repo": owner_repo,
        "url": meta.get("html_url") or f"https://github.com/{owner_repo}",
        "trust_score": trust_score,
        "verdict": verdict,
        "risk_flags": risk_flags,
        "metrics": {
            "stars": int(meta.get("stargazers_count") or 0),
            "size_mb": round(float(meta.get("size") or 0) / 1024.0, 2),
            "open_issues_count": int(meta.get("open_issues_count") or 0),
            "sample_open_prs": len(pulls),
            "pushed_at": meta.get("pushed_at"),
            "language": meta.get("language"),
            "license": (meta.get("license") or {}).get("spdx_id"),
            "archived": bool(meta.get("archived")),
        },
    }
