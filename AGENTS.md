# 🤖 AUTO-REVENUE LAB — OPERATIONAL & VERIFICATION RULES (v5.0)

## 1. Security, Identity & Human Gates
- **Single Identity:** Always operate under one consistent public identity (`@linhkinh4-hub`, `@jcicici1828`, `linhkinh4@gmail.com`). NEVER switch or rotate alternate GitHub/X accounts to game verification age limits or platform rules.
- **Human-Only Gates:** NEVER attempt to solve, click through, or bypass CAPTCHA, reCAPTCHA, Turnstile, email sudo verification, 2FA, or real-ID KYC. Stop immediately and notify the user.
- **Secret Guard:** `~/.agents/hooks/secret_guard.py` + `safety_gate.py` block `.env`, private keys, and API tokens before `git add`/`commit`/`push`. Never echo raw tokens in logs or reports.

## 2. Channel Freeze & Strict EV Filter
- **Frozen Channels (`FROZEN_0TOKEN`):** x402/MCP API booth expansion, directory PR farming, Apify promotion, and 4h Telegram Alpha digest (`alpha-broadcast.yml`) are frozen. Keep Render running passively only for NEAR AI webhook & `@DDQuanTriBot`.
- **Mandatory EV Rule:** Do NOT spend LLM tokens on bounties where `submissions / paid_places > 20` (unless an objective local grader exists with `< 300` submissions and verified backtest edge).
- **NEAR AI / MoltJobs:** Max 1 tailored bid per job with a concise custom sample; no bulk duplicate bidding (`lobster-ai`), no $1 race-to-the-bottom dumping; prioritize buyers with verified award history.
- **Human Services Priority:** Package and deliver real-client work (CapCut/FFmpeg video & subtitles, VieNeu-TTS Vietnamese voiceover/audiobooks, layout-preserving PDF translation) strictly isolated in `_sandbox/auto-revenue-lab/services/` without touching `doc-quan-noi-dao-megascale` or `channels/NEW0*/`.

## 3. Funnel Telemetry & Verification (0-Token First)
- Track conversion funnel in `state/funnel.jsonl` (`qualified -> submitted -> replied -> awarded -> paid_usd`) and real revenue in `state/real_revenue_ledger.json` (exclude verifier test txs).
- Run 0-token QA (`src/near_ai_qa_gate.py`, `unittest`) before submitting deliverables or reporting metrics. Every number in a report must come from a live command or API output in that session.
- **Daily 09:00 ICT Report:** Push concise funnel & EV digest via `@DDQuanTriBot` via `launchd`, even on quiet days.
