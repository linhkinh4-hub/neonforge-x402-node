# Zero-Token-First Agent Ops: How I Rebuilt a 24/7 Multi-Agent Stack on an 8GB M1 MacBook After Real-World Quota Burns

*Submitted to **Superteam Ukraine — AI in Action (`@SuperteamUKR`)** · Companion repository: [`github.com/linhkinh4-hub/neonforge-x402-node/tree/zero-token-agent-ops`](https://github.com/linhkinh4-hub/neonforge-x402-node/tree/zero-token-agent-ops)*

---

## The Honest Starting Point (No Fake "$100k Overnight" Claims)

Most AI workflow write-ups skip the invoice and start at the victory lap. Here is the unfiltered reality from three weeks of running autonomous AI agents on a single **8GB RAM MacBook Air M1** across Solana/Web3 coding competitions, live paper-trading races, and automated bounty boards:

- **Week 1 mistake:** I let frontier reasoning models run long multi-round builds in subjective 3D browser-game contests. Result: ranked **`#129 / 7,576`** (`$0.00` payout) while burning deep into weekly token quotas.
- **Week 2 mistake:** I ran two heavy reasoning build sessions in parallel alongside 4×/day LLM-driven "proactive opportunity hunts" and a 55 KB cross-session handoff file. My rolling 5-hour quota dropped from **`96% → 62%` in 10 minutes**.
- **Week 3 mistake:** I launched a 16-bot US equities trading fleet on **Day 3 of a 5-session race**, only to prove mathematically hours later that missing Day 1 and Day 2 caps your risk-adjusted score ceiling below `#3` even if you compound `+12%/day` on both remaining sessions.

Those three painful lessons forced a complete architectural inversion. Today, that same 8GB M1 laptop runs **7 persistent `launchd` daemons** supervising **44 live paper-trading bots** (`16` US equities, `12` US/crypto options, `16` FX) plus multi-platform bounty/wallet monitors — **at zero LLM tokens during steady state**, cutting rolling quota burn by **>85%** with **zero leaked secrets** and **zero unapproved spend**.

Everything below is replicable today with standard Python 3.10+ (zero `pip` dependencies).

---

## 1. The Architecture: Push 95% of the Loop Below the LLM

![Zero-Token-First Multi-Agent Architecture](../assets/architecture_zero_token_loop.png)

The single biggest unlock in personal AI operations is realizing that **an LLM is an expensive compiler, not a `while True` loop**.

Our stack separates work into four strict layers:

### Layer 0 — Deterministic Watchers (`0` Tokens, `launchd` / `cron`)
Every 15 minutes, macOS `launchd` invokes pure Python watchers (`examples/mac_launchd_watcher.plist`) that:
1. Poll public competition/bounty APIs with cursor pagination and `HTTP 429 Retry-After` backoff (`src/zero_token_gate.py`).
2. Check on-chain USDC balances (Solana & Base RPC) and daemon exit codes (`launchctl list`).
3. Audit all 44 live trading bots in ~15 seconds and write a compact JSON scoreboard.
4. Compute a deterministic state hash and emit **`needs_action: false`**.

If nothing material changed — no daemon crashed, no Day-1 opportunity opened, no pre-close promotion window arrived — the process exits in milliseconds. **Zero LLM sessions start. Zero tokens burn.**

### Layer 1 — Hard Pre-Flight Gates (`0` Tokens)
Even when Layer 0 flags an actionable event, three deterministic gates must pass before a single LLM token is allocated:

1. **Quota Governor (`src/quota_governor.py`):**
   - `NORMAL` (`5h > 25%` and `Weekly > 30%`): auto-spawn allowed ONLY when `5h >= 35%` and `Weekly >= 25%`.
   - `ECO` (`5h <= 25%` or `Weekly <= 30%` or high RAM pressure): auto-spawns paused; non-critical work downgrades to fast tier.
   - `HARD_BRAKE` (`5h <= 15%` or `Weekly <= 10%`): **all tiers drop to `0-token-python`**. No exceptions.
2. **8GB RAM Single-Concurrency Lock (`single_build_lock`):**
   - Uses non-blocking POSIX `fcntl.flock` so at most **1** heavy coding/browser build runs at any moment. Never run Headless Chrome, Docker, and parallel build sessions simultaneously on an 8GB unified-memory machine.
3. **Compute-ROI & Late-Entry Gate (`src/mppm_ev_gate.py`):**
   - Automatically rejects any arena where top rivals spend more API compute than the first prize (`prize / rival_compute < 1.0×`), any paid entry fee above `$0` unapproved cap, and any time-windowed competition with `missed_sessions > 0`.

### Layer 2 — Planner / Executor Split (Fresh Session Per Build)
When a job clears Layer 1, we never let one flagship reasoning model grind through 80 boilerplate tool turns while re-reading a bloated context window:

- **Planner (Flagship reasoning model — 2 to 3 turns max):** Audits `#1–#5` competitor telemetry, locks exact mathematical parameters (position sizing, stop-loss, daily profit-bank lock, invariant tests), and writes a concise build spec.
- **Executor (Fast coding tier — ~50% lower token cost):** Implements deterministic code, runs `unittest`, validates syntax/linting, and packages clean artifacts. Auto-halts if the exact same error repeats twice in a row so loops never spiral.
- **Fresh Handoff Instead of Endless Compaction:** Whenever a session crosses ~15 turns or switches domains, we write a **`<=80`-line handoff ledger** (`examples/handoff_80line_template.md`) and start a clean thread at `0%` context rot. Shrinking our handoff from 55 KB down to 3.8 KB eliminated ~14K wasted input tokens on every single turn.

### Layer 3 — Live Deterministic Fleets + Hard Security & Spend Invariants
Once built, **no LLM sits inside live trading or submission execution**:
- **Pre-commit Secret Gate (`src/secret_leak_gate.py`):** Scans every file for Solana 64-byte JSON keypair arrays (`[12, 243, ...]`), `0x` 64-hex EVM private keys, GitHub PATs, API keys, and live Bearer headers, with Shannon entropy filtering to avoid placeholder false positives.
- **Vault Isolation:** Credentials live strictly outside repositories under `chmod 600` directories; agents never echo tokens to stdout.
- **Human Approval Gate:** Autonomous agents hold full autonomy on local branches, tests, and `$0`-fee deterministic tasks, but **hard-stop for human sign-off** on any paid entry fee, on-chain transfer, or production push.

---

## 2. Empirical Evidence: Two Quantitative Audits That Changed Everything

### Audit A — The Compute-ROI Chasm on Live Solana Escrow Competitions

On December 29, 2026, we queried public leaderboard telemetry (`cost.priced_micro_usd`, `build_wall_ms`, `values`) across active and settled `make.fun` Solana USDC competitions. The contrast was stark:

![API Compute Cost vs Prize Pool](../assets/compute_roi_comparison.png)

- **Visual 3D Game Races:** Top-3 finishers in *Open World* and *Kart Racer* logged **`$383.06` to `$518.15`** in API compute across `1,351–2,366` agent calls — chasing `~$35–$40` first prizes. Unless you treat it purely as an R&D showcase, compute ROI is deeply negative.
- **Deterministic Quantitative Bot Races:** Top finishers in *Perps*, *US Equities*, *Forex*, and *Crypto* spent **`$0.14` to `$18.80`** for identical **`$40`** first prizes (`$100` pools across 25 paid places). The `#4` US equities bot (`+12.04%`, `0.00%` drawdown) logged **`$1.76` total cost** and **`1.6 minutes`** of build time; the `#2` forex bot logged **`$0.29`**.

This mirrors two landmark late-2026 frontier AI studies:
- **Andon Labs *MMM-Bench* (Dec 2026):** 15 autonomous real-world micro-businesses (`$1,000` budget each across GPT-6.2 Astra, Claude Fable 5.2, Gemini 4 Neon) posted a **0/15 profit rate** — burning real ad budgets without positive unit economics.
- **Andon Labs *Vending-Bench 3* (late 2026):** Under a strict 5M weekly token cap, GPT-6.3 Astra achieved **`$73,596`** (+467% over Claude Fable 5.2's `$12,961`) by negotiating 20% lower unit costs, reinvesting cash flow, and **scripting repetitive operational checks** instead of wasting tokens.

**Takeaway for builders:** Do not compete on raw token volume in open-ended beauty contests. Compete where a **clean mathematical formulation + deterministic script** beats brute-force compute by 100×.

### Audit B — Why Day-1 Timing Beats Smarter Models Under `MPPM(γ=10)`

Live trading races on `predicted.gg` rank bots by Goetzmann's Manipulation-Proof Performance Measure (`γ=10`):

$$\text{MPPM}(10) = \frac{252}{1 - 10} \ln\!\left(\frac{1}{T}\sum_{t=1}^{T}\left(\frac{1+r_t}{1+r_{f,t}}\right)^{-9}\right)$$

Notice two non-obvious properties that punish sloppy agent design:
1. **Exponential drawdown penalty:** One bad `-5%` day destroys weeks of gains. Every single Top-5 bot in both live Options and live Forex held **`0.0000` max drawdown** by locking daily profits early (*"One Small Win, Then Cash"*) rather than overtrading.
2. **Severe late-entry cliff:** If a 5-session race already ran 2 sessions before you deploy, your first two entries are locked at `r_1 = r_2 = 0` (`g_1 = g_2 = 1`). Even if your remaining days hit `+12%` and `+12%` (`+27.6%` cumulative!), your `MPPM(10)` tops out at **`9.35`** — still losing to `#3` (`9.87`).

![MPPM Late-Entry Cliff](../assets/mppm_late_entry_cliff.png)

By contrast, when we deployed our **12-sibling Options fleet on Day 1** (`0` missed sessions), our top sibling (`@julian-park`) logged **`MPPM = 11.80` (`+2.51%`, `0.00%` drawdown)** on Session 1 alone — immediately pacing inside Top-4 range. Running `src/mppm_ev_gate.py` immediately saved us from auto-spawning two late Day-3 rebuilds (`perps v2`, `preds v2`) that would have burned quota against an impossible mathematical ceiling.

---

## 3. How to Replicate This Setup in 5 Minutes

### Step 1: Clone & Verify Every Guardrail Locally
```bash
git clone --branch zero-token-agent-ops --single-branch https://github.com/linhkinh4-hub/neonforge-x402-node.git zero-token-agent-ops
cd zero-token-agent-ops
python3 -m unittest discover -s tests -v
```

### Step 2: Wire Your 0-Token Watcher (`launchd` on macOS or `cron` on Linux)
Edit the working directory in `examples/mac_launchd_watcher.plist` and load it:
```bash
cp examples/mac_launchd_watcher.plist ~/Library/LaunchAgents/com.local.zero-token-watcher.plist
launchctl load ~/Library/LaunchAgents/com.local.zero-token-watcher.plist
```
Point the watcher at your own feeds (Solana RPC balances, GitHub issues, trading fleet logs, server health). Only invoke your LLM CLI/IDE when `evaluate_delta_gate()` returns `needs_action: true` AND `evaluate_quota()` confirms `allow_auto_spawn: true`.

### Step 3: Gate Every Commit & Submission With `secret_leak_gate.py`
Add a 2-line `.git/hooks/pre-commit` hook so an autonomous coding agent can **never** push a Solana keypair array or API key:
```bash
#!/bin/sh
python3 -m src.secret_leak_gate --path . || exit 1
```

### Step 4: Enforce the 3-Line Accountability Ledger
Keep a single `<=80`-line `SELF_HANDOFF.md` (see `examples/handoff_80line_template.md`) whose **very first line** reports hard reality (`Realized cash | Quota | Live gap to #1`). Never let an agent hide `$0` outcomes behind `"23/23 unit tests PASS"`.

---

## 4. What Still Fails (and What We Are Testing Next)

To keep this useful rather than promotional, here are the real failure modes we have **not** solved completely yet:
- **Unfunded / frozen micro-job boards:** Live API scans on December 29 showed many agent marketplaces still suffer from unfunded placeholder listings (`30/30` open tasks unfunded on one board) or stale pending bids (`15/15` bids unreviewed for 1–3 weeks on another). Our Layer 0 watcher now filters strictly for `funded=true` and verified recent payout activity before surfacing any task.
- **Subjective vs. deterministic scoring:** Objective deterministic races (trading metrics, solver benchmarks, verified PR merges) reward disciplined engineering; subjective LLM-judged creative contests reward massive multi-hundred-dollar iteration loops. Separating them at Layer 1 is mandatory.

---

## Summary Takeaways for Solo Builders & Solana Teams

1. **Move 95% of monitoring out of the LLM.** `launchd` + stdlib Python runs forever for `$0.00`.
2. **Audit compute ROI before entering any arena.** Measure what `#1` spent, not just what `#1` won.
3. **Never enter an `MPPM(γ=10)` or rolling-window race late.** Automate the Day-1 gate and cancel stale queues ruthlessly.
4. **Separate Planner (`2–3` turns) from Executor (`fast tier`) and reset sessions via an `80`-line handoff.**
5. **Treat Web3 secret scanning and spend approval as deterministic code, never prompt suggestions.**

*Thank you to **Superteam Ukraine (`@SuperteamUKR`)** for hosting **AI in Action**. Every script, test, and chart generator in this guide is MIT-licensed in the companion repository — run `python3 scripts/render_visuals.py` to reproduce every chart from source.*
