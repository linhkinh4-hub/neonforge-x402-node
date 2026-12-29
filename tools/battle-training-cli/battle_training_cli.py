#!/usr/bin/env python3
"""Zero-dependency Python 3.13 CLI for battle.training Season 3 (Combined Arms).

Live API client for https://api.battle.training:
  - ladder:  fetch public ladder rankings (with rank delta & rating/RD)
  - matches: fetch recent sets & compute bot win rates / average scores
  - meta:    fetch 7-day squad draft meta analytics (armor or sub theater)
  - check:   statically validate a local JS controller before upload
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_API = "https://api.battle.training"
USER_AGENT = "battle-training-cli/1.0"
REQUIRED_HOOKS = ("tick",)
RECOMMENDED_HOOKS = ("draft", "hello")
EXPORT_RE_TEMPLATE = r"(?:export\s+(?:async\s+)?function\s+{name}\b|export\s+(?:const|let|var)\s+{name}\b|module\.exports\s*=\s*\{{[^}}]*\b{name}\b)"


def fetch_json(url: str, timeout: float = 15.0) -> Any:
    req = Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    try:
        with urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} {url}: {body[:200]}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Network error {url}: {exc}") from exc


def summarize_matches(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    stats: dict[str, dict[str, Any]] = {}
    for m in matches:
        a = m.get("a") or {}
        b = m.get("b") or {}
        scores = m.get("score") or [0, 0]
        winner = m.get("winner")
        for idx, side in ((0, a), (1, b)):
            bot = str(side.get("bot") or "").strip()
            if not bot:
                continue
            row = stats.setdefault(bot, {"bot": bot, "sets": 0, "wins": 0, "losses": 0, "draws": 0, "score_sum": 0})
            row["sets"] += 1
            if idx < len(scores) and isinstance(scores[idx], (int, float)):
                row["score_sum"] += scores[idx]
            if winner == idx:
                row["wins"] += 1
            elif winner in (0, 1):
                row["losses"] += 1
            else:
                row["draws"] += 1
    out: list[dict[str, Any]] = []
    for row in stats.values():
        sets = max(row["sets"], 1)
        out.append({
            "bot": row["bot"],
            "sets": row["sets"],
            "wins": row["wins"],
            "losses": row["losses"],
            "draws": row["draws"],
            "win_rate": round(row["wins"] / sets, 4),
            "avg_score": round(row["score_sum"] / sets, 1),
        })
    out.sort(key=lambda r: (r["win_rate"], r["wins"], r["avg_score"]), reverse=True)
    return out


def validate_controller_source(source: str, theater: str = "armor") -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    found_hooks: list[str] = []

    if not source.strip():
        errors.append("Controller source is empty.")
        return {"ok": False, "theater": theater, "found_hooks": [], "errors": errors, "warnings": warnings}

    for hook in (*REQUIRED_HOOKS, *RECOMMENDED_HOOKS):
        if re.search(EXPORT_RE_TEMPLATE.format(name=re.escape(hook)), source, re.DOTALL):
            found_hooks.append(hook)

    for hook in REQUIRED_HOOKS:
        if hook not in found_hooks:
            errors.append(f"Missing required exported function `{hook}`.")
    for hook in RECOMMENDED_HOOKS:
        if hook not in found_hooks:
            warnings.append(f"Recommended export `{hook}` not detected (default behavior will be used).")

    if theater == "armor" and "terrainSpeed" not in source and "class === 8" not in source and "=== 8" not in source:
        warnings.append("Season 3 Armor note: no building impassability check (terrainSpeed / terrain class 8) detected.")
    if len(source.encode("utf-8")) > 256_000:
        errors.append("Source exceeds 256 KB practical upload limit.")
    if re.search(r"\b(?:fetch|XMLHttpRequest|require\s*\(\s*['\"]https?)", source):
        errors.append("Network APIs are disallowed inside the deterministic arena sandbox.")

    return {
        "ok": len(errors) == 0,
        "theater": theater,
        "bytes": len(source.encode("utf-8")),
        "found_hooks": found_hooks,
        "errors": errors,
        "warnings": warnings,
    }


def cmd_ladder(args: argparse.Namespace) -> int:
    data = fetch_json(f"{args.api.rstrip('/')}/api/ladder")
    entries = (data.get("entries") or [])[: args.limit]
    if args.json:
        print(json.dumps({"updated_at": data.get("updated_at"), "entries": entries}, indent=2))
        return 0
    print(f"{'RANK':>4}  {'BOT':<22} {'RATING':>6}  {'RD':>4}  {'SCORE':>6}  {'AGENT/MODEL'}")
    for e in entries:
        am = f"{e.get('agent') or '-'}/{e.get('model') or '-'}"
        print(f"{e.get('rank', 0):>4}  {str(e.get('bot') or '')[:22]:<22} {e.get('rating', 0):>6}  {e.get('rd', 0):>4}  {e.get('score', 0):>6}  {am}")
    return 0


def cmd_matches(args: argparse.Namespace) -> int:
    qs = f"?limit={args.limit}"
    if args.bot:
        qs += f"&bot={args.bot}"
    data = fetch_json(f"{args.api.rstrip('/')}/api/matches{qs}")
    matches = data.get("matches") or []
    summary = summarize_matches(matches)
    if args.json:
        print(json.dumps({"count": len(matches), "summary": summary}, indent=2))
        return 0
    print(f"Analyzed {len(matches)} recent matches:")
    print(f"{'BOT':<24} {'SETS':>4} {'W-L-D':>9} {'WIN%':>6} {'AVG_SCORE':>10}")
    for row in summary[: args.top]:
        wld = f"{row['wins']}-{row['losses']}-{row['draws']}"
        print(f"{row['bot'][:24]:<24} {row['sets']:>4} {wld:>9} {row['win_rate']*100:>5.1f}% {row['avg_score']:>10.1f}")
    return 0


def cmd_meta(args: argparse.Namespace) -> int:
    url = f"{args.api.rstrip('/')}/api/meta?theater={args.theater}&days={args.days}"
    data = fetch_json(url)
    print(json.dumps(data, indent=2)[:4000])
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    src = Path(args.file).read_text(encoding="utf-8")
    res = validate_controller_source(src, theater=args.theater)
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="battle-training-cli", description="Zero-dependency Python 3.13 CLI for battle.training")
    p.add_argument("--api", default=DEFAULT_API, help="Base API URL (default: https://api.battle.training)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp_l = sub.add_parser("ladder", help="Show public ladder rankings")
    sp_l.add_argument("--limit", type=int, default=15)
    sp_l.add_argument("--json", action="store_true")
    sp_l.set_defaults(func=cmd_ladder)

    sp_m = sub.add_parser("matches", help="Summarize recent match win rates and scores")
    sp_m.add_argument("--bot", default="")
    sp_m.add_argument("--limit", type=int, default=30)
    sp_m.add_argument("--top", type=int, default=15)
    sp_m.add_argument("--json", action="store_true")
    sp_m.set_defaults(func=cmd_matches)

    sp_meta = sub.add_parser("meta", help="Show 7-day squad draft meta")
    sp_meta.add_argument("--theater", choices=("armor", "sub"), default="armor")
    sp_meta.add_argument("--days", type=int, default=7)
    sp_meta.set_defaults(func=cmd_meta)

    sp_c = sub.add_parser("check", help="Validate a local JS controller file before upload")
    sp_c.add_argument("file")
    sp_c.add_argument("--theater", choices=("armor", "sub", "air", "space"), default="armor")
    sp_c.set_defaults(func=cmd_check)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
