"""0-token conversion funnel tracker (qualified -> submitted -> replied -> awarded -> paid)."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parent.parent
FUNNEL_PATH = LAB_ROOT / "state" / "funnel.jsonl"
VALID_STAGES = ("qualified", "submitted", "replied", "awarded", "paid")


def log_funnel_event(
    stage: str,
    channel: str,
    item_id: str,
    title: str = "",
    amount_usd: float = 0.0,
    note: str = "",
    funnel_path: Path = FUNNEL_PATH,
) -> dict[str, Any]:
    """Append one conversion funnel event to state/funnel.jsonl."""
    clean_stage = stage.strip().lower()
    if clean_stage not in VALID_STAGES:
        raise ValueError(f"Invalid stage '{stage}', expected one of {VALID_STAGES}")
    rec = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stage": clean_stage,
        "channel": channel.strip() or "unknown",
        "item_id": item_id.strip(),
        "title": title.strip()[:100],
        "amount_usd": round(float(amount_usd), 4),
        "note": note.strip()[:160],
    }
    funnel_path.parent.mkdir(parents=True, exist_ok=True)
    with funnel_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def summarize_funnel(funnel_path: Path = FUNNEL_PATH, days: int = 7) -> dict[str, Any]:
    """Compute unique item counts per stage and paid USD over the last N days and overall."""
    stage_items_all: dict[str, set[str]] = {s: set() for s in VALID_STAGES}
    stage_items_win: dict[str, set[str]] = {s: set() for s in VALID_STAGES}
    paid_all = 0.0
    paid_win = 0.0
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    if funnel_path.exists():
        for line in funnel_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            stage = str(row.get("stage") or "").lower()
            if stage not in stage_items_all:
                continue
            key = f"{row.get('channel')}:{row.get('item_id')}"
            stage_items_all[stage].add(key)
            amt = float(row.get("amount_usd") or 0.0)
            if stage == "paid":
                paid_all += amt
            ts_raw = str(row.get("ts") or "").replace("Z", "+00:00")
            try:
                dt = datetime.fromisoformat(ts_raw)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt >= cutoff:
                    stage_items_win[stage].add(key)
                    if stage == "paid":
                        paid_win += amt
            except ValueError:
                continue

    return {
        "window_days": days,
        "window": {s: len(stage_items_win[s]) for s in VALID_STAGES} | {"paid_usd": round(paid_win, 4)},
        "total": {s: len(stage_items_all[s]) for s in VALID_STAGES} | {"paid_usd": round(paid_all, 4)},
    }


def format_funnel_line(summary: dict[str, Any]) -> str:
    """Format a compact one-line funnel conversion string for logs and Telegram."""
    w = summary["window"]
    return (
        f"Phễu {summary['window_days']}d: "
        f"ĐạtEV={w['qualified']} -> Nộp={w['submitted']} -> "
        f"Phản hồi={w['replied']} -> Trúng={w['awarded']} -> "
        f"Thu=${w['paid_usd']:.2f}"
    )


def main() -> None:
    """CLI entrypoint to log or inspect funnel conversion metrics."""
    parser = argparse.ArgumentParser(description="NeonForge 0-token conversion funnel tracker")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_log = sub.add_parser("log", help="Record a funnel event")
    p_log.add_argument("--stage", required=True, choices=VALID_STAGES)
    p_log.add_argument("--channel", required=True)
    p_log.add_argument("--id", required=True, dest="item_id")
    p_log.add_argument("--title", default="")
    p_log.add_argument("--amount", type=float, default=0.0)
    p_log.add_argument("--note", default="")
    p_sum = sub.add_parser("summary", help="Print funnel summary JSON")
    p_sum.add_argument("--days", type=int, default=7)
    args = parser.parse_args()
    if args.cmd == "log":
        print(json.dumps(log_funnel_event(args.stage, args.channel, args.item_id, args.title, args.amount, args.note), ensure_ascii=False))
    else:
        print(json.dumps(summarize_funnel(days=args.days), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
