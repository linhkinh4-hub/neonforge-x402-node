# Cross-Session Handoff Standard (Hard Limit: <= 80 Lines)

> Why 80 lines? After 15+ turns, bloated 50KB handoff docs trigger context rot
> and silently waste 10K-15K input tokens on every turn. Start fresh sessions
> with this compact ledger instead of endlessly compacting stale threads.

- **Updated:** `YYYY-MM-DD HH:MM UTC`
- **Realized Cash:** `$0.00` | **Budget Cap:** `$0 out-of-pocket` | **Quota Mode:** `NORMAL (5h=62%, Weekly=89%)`
- **Closed Permanently (Do Not Reopen):** List killed projects & root cause in 1 line.

## Operating Rules (3 Lines Max)
1. **Line 1 = Real Numbers:** Always report realized cash, live rank, and gap to `#1` before listing work done.
2. **0-Token First:** `launchd`/Python handles polling & telemetry; LLMs run Planner (`flagship`, 1-3 turns) -> Executor (`fast`, max 1 concurrent build, floors `5h>=35%`, `Weekly>=25%`).
3. **Hard Guardrails:** Run `secret_leak_gate.py` before every push; human approval required before any paid fee or wallet spend.

## Active Commitments
| Track | Prize / Goal | Deadline | Cut-Loss / Next Trigger | Live Status |
| :--- | :--- | :--- | :--- | :--- |
| `track-a` | `$100` (`#1 $40`) | `YYYY-MM-DD` | Promote top valid sibling `T-1h` | `LIVE (dd=0.00%, fills=12)` |
| `track-b` | `$250` | `YYYY-MM-DD` | Submit repo + live charts | `IN PROGRESS` |
