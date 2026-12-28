# Zero-Token-First Agent Ops

**Running a 24/7 Multi-Agent Research & Quantitative Trading Stack on an 8GB M1 MacBook Without Burning Your Quota**

> Built & open-sourced for **Superteam Ukraine — AI in Action (`@SuperteamUKR`)**.  
> Zero third-party dependencies (`Python 3.10+` stdlib only). Every number below comes from real production telemetry, live Solana/make.fun competition APIs, and documented December 2026 failures.

![Zero-Token-First Multi-Agent Architecture](assets/architecture_zero_token_loop.png)

---

## Why Most "Autonomous AI Agents" Burn Cash (and Quota)

Every solo builder who leaves an LLM agent running 24/7 hits the same three walls within a week:

1. **Idle polling burns your quota while nothing happens.** Waking a frontier reasoning model every 30 minutes to check wallets, leaderboards, or daemon health drains rolling 5-hour and weekly caps before real work even starts.
2. **Compute-negative arenas hide in plain sight.** Auditing public December 2026 competition APIs (`make.fun` Solana USDC escrow) revealed that Top-3 winners in visual 3D game races spent **`$383–$518`** in logged API tokens fighting for **`$35–$40`** first prizes. Meanwhile, Top-1 to Top-4 winners in deterministic quantitative bot races spent **`$0.14–$18.80`** for identical `$40` first prizes — a **30× to 2,700× compute-ROI gap**.
3. **Uncontrolled models self-sabotage under real-world friction.** Andon Labs' December 2026 *MMM-Bench* tested 15 autonomous real-money micro-businesses across frontier models (GPT-6.2 Astra, Claude Fable 5.2, Gemini 4 Neon) — **0/15 made money**. Conversely, *Vending-Bench 3* showed GPT-6.3 Astra beat rivals by **+467%** (`$73,596` vs `$12,961`) under a 5M weekly token cap primarily by **scripting routine tasks** and compounding unit margins instead of burning tokens on repetitive loops.

Our rebuild follows one invariant: **0-token deterministic Python executes 95%+ of the 24/7 loop; frontier LLMs fire strictly on verified state deltas, architecture math, and final security audits.**

---

## Live Telemetry That Forced This Architecture

### 1. The Unit-Economics Trap (`make.fun` Dec 2026 Live API Audit)

![API Compute Cost vs Prize Pool](assets/compute_roi_comparison.png)

| Arena (Dec 2026 Live Snapshot) | Logged API Cost | Top Result | Compute Leverage (`#1 Prize / Cost`) | Verdict |
| :--- | ---: | :--- | ---: | :--- |
| Open World Game `#1` | `$518.15` | 1,963 LLM calls | `0.08×` (deeply negative) | **Blocked by `mppm_ev_gate.py`** |
| Kart Racer Game `#1` | `$388.66` | 1,777 LLM calls | `0.10×` (deeply negative) | **Blocked by `mppm_ev_gate.py`** |
| Perps Trading `#1` | `$18.80` | `+30.69%`, `0.00%` DD | `2.13×` | **Positive** |
| US Equities Trading `#1` | `$10.93` | `+27.44%`, `1.15%` DD | `3.66×` | **Positive** |
| Forex Trading `#1` | `$5.34` | `+8.54%`, `0.00%` DD | `7.49×` | **Positive** |
| US Equities Trading `#4` | `$1.76` | `+12.04%`, `0.00%` DD (`1.6m` build) | `22.7×` | **Elite ROI** |
| Forex Trading `#2` | `$0.29` | `+2.62%`, `0.00%` DD (`6.3m` build) | `51.7×` | **Elite ROI** |
| Crypto Race `#2` | `$0.14` | `+10.60%`, `0.80%` DD | `107×` | **Elite ROI** |

### 2. The `MPPM(γ=10)` Late-Entry Cliff

In our live 5-session US equities fleet (`16` sibling bots running on `launchd`), we entered on **Day 3** (`2` missed sessions → `r1 = r2 = 0`). Even if a sibling catches **`+12%/day` on both remaining sessions (`+27.6%` total)**, Goetzmann's Manipulation-Proof Performance Measure (`γ=10`) caps out at **`9.35`** — still below `#3` (`9.87`).

On Day-1 entries with zero missed sessions (`options` 12-sibling fleet, `forex` 16-sibling fleet), our Day-1 options leader hit **`MPPM = 11.80` (`+2.51%`, `0.00%` drawdown)** on Session 1 alone. That exact formula now lives inside [`src/mppm_ev_gate.py`](src/mppm_ev_gate.py) and automatically cancelled two late Day-3 rebuilds before they burned a single token.

![MPPM Late-Entry Cliff](assets/mppm_late_entry_cliff.png)

---

## Reproducible 0-Dependency Toolkit (Clone & Run in 60 Seconds)

Every guardrail in our live stack is distilled into four standalone, stdlib-only Python modules:

| Module | What It Solves | Run Command |
| :--- | :--- | :--- |
| [`src/quota_governor.py`](src/quota_governor.py) | `NORMAL / ECO / HARD_BRAKE` state machine, Planner/Executor tier routing, POSIX `flock` single-concurrency guard for 8GB RAM hosts | `python3 -m src.quota_governor --five-hour 25 --weekly 59 --task implement` |
| [`src/zero_token_gate.py`](src/zero_token_gate.py) | Deterministic state-delta watcher (`needs_action=false` exits at 0 tokens) + `HTTP 429 Retry-After` backoff | `python3 -m src.zero_token_gate --demo` |
| [`src/secret_leak_gate.py`](src/secret_leak_gate.py) | Pre-commit & runtime scanner blocking Solana 64-byte JSON keypairs, `0x` hex private keys, GitHub PATs, API keys, and Bearer tokens | `python3 -m src.secret_leak_gate --path .` |
| [`src/mppm_ev_gate.py`](src/mppm_ev_gate.py) | Exact `MPPM(γ=10)` late-entry ceiling simulator + Compute-ROI filter rejecting negative-ROI contests before any token fires | `python3 -m src.mppm_ev_gate --sessions 5 --missed 2 --realized 0.017 --daily-ret 0.12` |

### Quickstart

```bash
git clone --branch zero-token-agent-ops --single-branch https://github.com/linhkinh4-hub/neonforge-x402-node.git zero-token-agent-ops
cd zero-token-agent-ops

# 1. Verify all 14 unit tests (stdlib unittest, zero pip installs)
python3 -m unittest discover -s tests -v

# 2. Run the Web3/Solana secret-leak gate on the repo itself
python3 -m src.secret_leak_gate --path .

# 3. Check how a 25% 5-hour quota routes tasks automatically
python3 -m src.quota_governor --five-hour 25 --weekly 59 --task architecture

# 4. Simulate the exact Day-3 MPPM(gamma=10) late-entry penalty
python3 -m src.mppm_ev_gate --sessions 5 --missed 2 --realized 0.017 --daily-ret 0.12
```

---

## Full Walkthrough & Templates

- **Complete Field Manual (Architecture, Failures, Model Tiering, Guardrails):** [`docs/PLAYBOOK.md`](docs/PLAYBOOK.md)
- **macOS `launchd` 15-Minute 0-Token Watcher Template:** [`examples/mac_launchd_watcher.plist`](examples/mac_launchd_watcher.plist)
- **Context-Rot-Proof `<=80`-Line Cross-Session Handoff Standard:** [`examples/handoff_80line_template.md`](examples/handoff_80line_template.md)
- **Reproducible Visual Chart Generator (SVG + 2× Retina PNG via Headless Chrome):** [`scripts/render_visuals.py`](scripts/render_visuals.py)

---

*Published for the Solana & AI builder community in **Superteam Ukraine — AI in Action (`@SuperteamUKR`)**. Licensed under MIT — fork, adapt, and stop donating your token quota to idle polling loops.*
