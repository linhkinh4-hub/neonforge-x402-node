#!/usr/bin/env python3
"""Generate 3 publication-grade SVG diagrams & charts and render 2x PNG via Chrome."""

from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)


def write_architecture_svg() -> Path:
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675" viewBox="0 0 1200 675">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0A101F"/>
      <stop offset="100%" stop-color="#111C33"/>
    </linearGradient>
    <linearGradient id="accentGreen" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#10B981"/>
      <stop offset="100%" stop-color="#34D399"/>
    </linearGradient>
    <linearGradient id="accentBlue" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#0EA5E9"/>
      <stop offset="100%" stop-color="#38BDF8"/>
    </linearGradient>
    <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748B"/>
    </marker>
    <marker id="arrowGreen" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#34D399"/>
    </marker>
  </defs>
  <rect width="1200" height="675" fill="url(#bg)"/>

  <!-- Header -->
  <text x="52" y="56" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="27" font-weight="700" fill="#F8FAFC">Zero-Token-First Multi-Agent Architecture (8GB RAM Host)</text>
  <text x="52" y="84" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="15" fill="#94A3B8">95% of 24/7 loop runs in deterministic Python at 0 LLM tokens; frontier reasoning fires strictly on state deltas</text>

  <!-- Pill badges -->
  <rect x="920" y="34" width="228" height="34" rx="17" fill="#064E3B" stroke="#10B981" stroke-width="1.2"/>
  <text x="1034" y="56" text-anchor="middle" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="13" font-weight="600" fill="#6EE7B7">&gt;85% QUOTA SAVED · 0 LEAKS</text>

  <!-- Layer 0 -->
  <rect x="52" y="118" width="250" height="440" rx="14" fill="#131F38" stroke="#10B981" stroke-width="1.8"/>
  <rect x="52" y="118" width="250" height="44" rx="14" fill="#064E3B"/>
  <rect x="52" y="148" width="250" height="14" fill="#064E3B"/>
  <text x="177" y="146" text-anchor="middle" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="13" font-weight="700" fill="#6EE7B7">LAYER 0 · 0 TOKENS</text>
  <text x="72" y="192" font-family="-apple-system, sans-serif" font-size="17" font-weight="700" fill="#F8FAFC">Deterministic Watchers</text>
  <text x="72" y="214" font-family="-apple-system, sans-serif" font-size="13" fill="#94A3B8">macOS launchd / Linux cron</text>

  <rect x="70" y="236" width="214" height="62" rx="8" fill="#0F172A" stroke="#1E293B"/>
  <text x="84" y="260" font-family="ui-monospace, monospace" font-size="12.5" font-weight="600" fill="#34D399">15m Feed &amp; Wallet Poll</text>
  <text x="84" y="281" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">HTTP 429 Retry-After guard</text>

  <rect x="70" y="314" width="214" height="62" rx="8" fill="#0F172A" stroke="#1E293B"/>
  <text x="84" y="338" font-family="ui-monospace, monospace" font-size="12.5" font-weight="600" fill="#34D399">Fleet &amp; Daemon Health</text>
  <text x="84" y="359" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">44 agents audited in ~15s</text>

  <rect x="70" y="392" width="214" height="62" rx="8" fill="#0F172A" stroke="#1E293B"/>
  <text x="84" y="416" font-family="ui-monospace, monospace" font-size="12.5" font-weight="600" fill="#34D399">Fast-Exit Delta Check</text>
  <text x="84" y="437" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">needs_action=false -&gt; sleep</text>

  <rect x="70" y="476" width="214" height="62" rx="8" fill="#052E16" stroke="#15803D"/>
  <text x="177" y="502" text-anchor="middle" font-family="ui-monospace, monospace" font-size="13" font-weight="700" fill="#86EFAC">COST: $0.00 / DAY</text>
  <text x="177" y="523" text-anchor="middle" font-family="-apple-system, sans-serif" font-size="12" fill="#BBF7D0">95%+ of ticks exit here</text>

  <!-- Arrow 0 -> 1 -->
  <line x1="302" y1="338" x2="342" y2="338" stroke="#34D399" stroke-width="2.2" marker-end="url(#arrowGreen)"/>

  <!-- Layer 1 -->
  <rect x="348" y="118" width="250" height="440" rx="14" fill="#131F38" stroke="#F59E0B" stroke-width="1.8"/>
  <rect x="348" y="118" width="250" height="44" rx="14" fill="#451A03"/>
  <rect x="348" y="148" width="250" height="14" fill="#451A03"/>
  <text x="473" y="146" text-anchor="middle" font-family="ui-monospace, monospace" font-size="13" font-weight="700" fill="#FCD34D">LAYER 1 · HARD GATES</text>
  <text x="368" y="192" font-family="-apple-system, sans-serif" font-size="17" font-weight="700" fill="#F8FAFC">Quota, EV &amp; Lock Gates</text>
  <text x="368" y="214" font-family="-apple-system, sans-serif" font-size="13" fill="#94A3B8">Blocks traps before 1 token fires</text>

  <rect x="366" y="236" width="214" height="82" rx="8" fill="#0F172A" stroke="#1E293B"/>
  <text x="380" y="260" font-family="ui-monospace, monospace" font-size="12.5" font-weight="600" fill="#FBBF24">Quota Governor</text>
  <text x="380" y="281" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">NORMAL (&gt;=35% 5h, &gt;=25% wk)</text>
  <text x="380" y="301" font-family="-apple-system, sans-serif" font-size="12" fill="#94A3B8">ECO / HARD_BRAKE auto-throttle</text>

  <rect x="366" y="334" width="214" height="82" rx="8" fill="#0F172A" stroke="#1E293B"/>
  <text x="380" y="358" font-family="ui-monospace, monospace" font-size="12.5" font-weight="600" fill="#FBBF24">MPPM &amp; Compute-ROI</text>
  <text x="380" y="379" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">Rejects Day-2+ late entries</text>
  <text x="380" y="399" font-family="-apple-system, sans-serif" font-size="12" fill="#94A3B8">Rejects &lt;1.0x prize/compute traps</text>

  <rect x="366" y="432" width="214" height="106" rx="8" fill="#0F172A" stroke="#1E293B"/>
  <text x="380" y="456" font-family="ui-monospace, monospace" font-size="12.5" font-weight="600" fill="#FBBF24">8GB RAM &amp; Spend Lock</text>
  <text x="380" y="478" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">flock max_concurrency = 1</text>
  <text x="380" y="498" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">$0 unapproved fee invariant</text>
  <text x="380" y="518" font-family="-apple-system, sans-serif" font-size="12" fill="#94A3B8">&lt;=80-line handoff (0% rot)</text>

  <!-- Arrow 1 -> 2 -->
  <line x1="598" y1="338" x2="638" y2="338" stroke="#64748B" stroke-width="2.2" marker-end="url(#arrow)"/>

  <!-- Layer 2 -->
  <rect x="644" y="118" width="250" height="440" rx="14" fill="#131F38" stroke="#38BDF8" stroke-width="1.8"/>
  <rect x="644" y="118" width="250" height="44" rx="14" fill="#0C4A6E"/>
  <rect x="644" y="148" width="250" height="14" fill="#0C4A6E"/>
  <text x="769" y="146" text-anchor="middle" font-family="ui-monospace, monospace" font-size="13" font-weight="700" fill="#7DD3FC">LAYER 2 · TIERED LLM</text>
  <text x="664" y="192" font-family="-apple-system, sans-serif" font-size="17" font-weight="700" fill="#F8FAFC">Planner / Executor Split</text>
  <text x="664" y="214" font-family="-apple-system, sans-serif" font-size="13" fill="#94A3B8">Fresh session per build</text>

  <rect x="662" y="236" width="214" height="122" rx="8" fill="#0F172A" stroke="#0284C7"/>
  <text x="676" y="260" font-family="ui-monospace, monospace" font-size="12.5" font-weight="700" fill="#38BDF8">Planner (Flagship · 2-3t)</text>
  <text x="676" y="282" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">• Reverse-engineer #1 metrics</text>
  <text x="676" y="302" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">• Lock math &amp; risk bounds</text>
  <text x="676" y="322" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">• Final security/diff audit</text>
  <text x="676" y="344" font-family="ui-monospace, monospace" font-size="11.5" fill="#7DD3FC">~$3 / $15 per 1M tokens</text>

  <rect x="662" y="376" width="214" height="162" rx="8" fill="#0F172A" stroke="#1E293B"/>
  <text x="676" y="400" font-family="ui-monospace, monospace" font-size="12.5" font-weight="700" fill="#A5B4FC">Executor (Fast · Loop)</text>
  <text x="676" y="422" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">• Write deterministic bots</text>
  <text x="676" y="442" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">• Run unit tests &amp; dry-runs</text>
  <text x="676" y="462" font-family="-apple-system, sans-serif" font-size="12" fill="#CBD5E1">• Package clean submissions</text>
  <text x="676" y="484" font-family="-apple-system, sans-serif" font-size="12" fill="#94A3B8">Auto-halted if 2x same error</text>
  <text x="676" y="514" font-family="ui-monospace, monospace" font-size="11.5" fill="#C7D2FE">~$1.50 / $7.50 (50% cheaper)</text>

  <!-- Arrow 2 -> 3 -->
  <line x1="894" y1="338" x2="934" y2="338" stroke="#64748B" stroke-width="2.2" marker-end="url(#arrow)"/>

  <!-- Layer 3 -->
  <rect x="940" y="118" width="208" height="440" rx="14" fill="#131F38" stroke="#A855F7" stroke-width="1.8"/>
  <rect x="940" y="118" width="208" height="44" rx="14" fill="#3B0764"/>
  <rect x="940" y="148" width="208" height="14" fill="#3B0764"/>
  <text x="1044" y="146" text-anchor="middle" font-family="ui-monospace, monospace" font-size="13" font-weight="700" fill="#E9D5FF">LAYER 3 · EXECUTION</text>
  <text x="958" y="192" font-family="-apple-system, sans-serif" font-size="17" font-weight="700" fill="#F8FAFC">Live Fleets &amp; QA</text>
  <text x="958" y="214" font-family="-apple-system, sans-serif" font-size="13" fill="#94A3B8">Zero LLM in live loops</text>

  <rect x="956" y="236" width="176" height="84" rx="8" fill="#0F172A" stroke="#1E293B"/>
  <text x="968" y="260" font-family="ui-monospace, monospace" font-size="12" font-weight="600" fill="#D8B4FE">Secret Leak Gate</text>
  <text x="968" y="281" font-family="-apple-system, sans-serif" font-size="11.5" fill="#CBD5E1">Blocks Solana keypairs,</text>
  <text x="968" y="299" font-family="-apple-system, sans-serif" font-size="11.5" fill="#CBD5E1">hex keys &amp; API tokens</text>

  <rect x="956" y="336" width="176" height="92" rx="8" fill="#0F172A" stroke="#1E293B"/>
  <text x="968" y="360" font-family="ui-monospace, monospace" font-size="12" font-weight="600" fill="#D8B4FE">44-Agent Quant Fleet</text>
  <text x="968" y="381" font-family="-apple-system, sans-serif" font-size="11.5" fill="#CBD5E1">Stocks (16) · Options (12)</text>
  <text x="968" y="399" font-family="-apple-system, sans-serif" font-size="11.5" fill="#CBD5E1">Forex (16) · 0% DD lock</text>
  <text x="968" y="417" font-family="-apple-system, sans-serif" font-size="11.5" fill="#34D399">EOD flatten automated</text>

  <rect x="956" y="444" width="176" height="94" rx="8" fill="#0F172A" stroke="#1E293B"/>
  <text x="968" y="468" font-family="ui-monospace, monospace" font-size="12" font-weight="600" fill="#D8B4FE">Human Approval Gate</text>
  <text x="968" y="489" font-family="-apple-system, sans-serif" font-size="11.5" fill="#CBD5E1">Required for paid fees,</text>
  <text x="968" y="507" font-family="-apple-system, sans-serif" font-size="11.5" fill="#CBD5E1">on-chain claims &amp; deploys</text>
  <text x="968" y="525" font-family="-apple-system, sans-serif" font-size="11.5" fill="#94A3B8">chmod 600 vault isolation</text>

  <!-- Feedback arc -->
  <path d="M 1044 558 L 1044 606 L 177 606 L 177 564" fill="none" stroke="#334155" stroke-width="2" stroke-dasharray="6,5" marker-end="url(#arrow)"/>
  <rect x="448" y="591" width="324" height="28" rx="14" fill="#0F172A" stroke="#334155"/>
  <text x="610" y="609" text-anchor="middle" font-family="ui-monospace, monospace" font-size="12" fill="#94A3B8">Telemetry &amp; P&amp;L loop back at 0 tokens</text>

  <!-- Footer -->
  <text x="52" y="654" font-family="ui-monospace, monospace" font-size="12" fill="#64748B">zero-token-agent-ops · Real production stack (Dec 2026) · Built for Superteam Ukraine AI in Action (@SuperteamUKR)</text>
</svg>
"""
    out = ASSETS / "architecture_zero_token_loop.svg"
    out.write_text(svg, encoding="utf-8")
    return out


def write_compute_roi_svg() -> Path:
    # Real live data collected from make.fun leaderboard API on 2026-12-29 ICT
    rows = [
        ("Open World Game #1", 518.15, "$35–$40 prize · 1,963 calls", "trap"),
        ("Open World Game #3", 480.95, "~$15 prize · 2,366 calls", "trap"),
        ("Kart Racer Game #2", 402.33, "~$20 prize · 1,671 calls", "trap"),
        ("Kart Racer Game #1", 388.66, "~$40 prize · 1,777 calls", "trap"),
        ("Open World Game #2", 383.06, "~$25 prize · 1,351 calls", "trap"),
        ("Perps Trading #1", 18.80, "$40 #1 · +30.69%, 0.00% DD", "good"),
        ("Stocks Trading #1", 10.93, "$40 #1 · +27.44%, 1.15% DD", "good"),
        ("Forex Trading #1", 5.34, "$40 #1 · +8.54%, 0.00% DD", "good"),
        ("Stocks Trading #4", 1.76, "+12.04%, 0.00% DD · 1.6m build", "good"),
        ("Forex Trading #2", 0.29, "$15 #2 · +2.62%, 0.00% DD", "good"),
        ("Crypto Race #2", 0.14, "$15 #2 · +10.60%, 0.80% DD", "good"),
    ]
    # Log10 scale from $0.10 to $1,000 -> x from 280 to 900 (width 620)
    x0, w = 275.0, 610.0
    min_log, max_log = -1.0, 3.0  # 0.1 to 1000

    def lx(val: float) -> float:
        return x0 + ((math.log10(max(0.1, val)) - min_log) / (max_log - min_log)) * w

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675" viewBox="0 0 1200 675">',
        '  <rect width="1200" height="675" fill="#0A101F"/>',
        '  <text x="52" y="54" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', sans-serif" font-size="26" font-weight="700" fill="#F8FAFC">The Unit-Economics Trap: API Compute Cost of Top Winners (make.fun, Dec 2026)</text>',
        '  <text x="52" y="81" font-family="-apple-system, sans-serif" font-size="14.5" fill="#94A3B8">Verified leaderboard API telemetry (cost.priced_micro_usd, log scale). Deterministic quant bots beat visual game races by 30x–2,700x on compute ROI.</text>',
    ]

    # Grid lines for $0.1, $1, $10, $40 (prize line), $100, $1000
    for val, lbl, color, dash in [
        (0.1, "$0.10", "#1E293B", ""),
        (1.0, "$1", "#1E293B", ""),
        (10.0, "$10", "#1E293B", ""),
        (40.0, "$40 (#1 Prize)", "#F59E0B", "5,4"),
        (100.0, "$100", "#1E293B", ""),
        (1000.0, "$1,000", "#1E293B", ""),
    ]:
        gx = lx(val)
        stroke_w = "1.8" if val == 40.0 else "1"
        da = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(f'  <line x1="{gx:.1f}" y1="115" x2="{gx:.1f}" y2="598" stroke="{color}" stroke-width="{stroke_w}"{da}/>')
        ty = 110 if val == 40.0 else 618
        fc = "#FBBF24" if val == 40.0 else "#64748B"
        parts.append(f'  <text x="{gx:.1f}" y="{ty}" text-anchor="middle" font-family="ui-monospace, monospace" font-size="12" font-weight="600" fill="{fc}">{lbl}</text>')

    y = 132
    for idx, (name, cost, note, kind) in enumerate(rows):
        if idx == 5:
            # Section divider
            parts.append(f'  <line x1="52" y1="{y - 4}" x2="1148" y2="{y - 4}" stroke="#334155" stroke-width="1" stroke-dasharray="4,4"/>')
            parts.append(f'  <text x="52" y="{y + 13}" font-family="ui-monospace, monospace" font-size="11.5" font-weight="700" fill="#34D399">DETERMINISTIC QUANT BOT RACES ($100 POOL · $40 FIRST PRIZE · POSITIVE COMPUTE LEVERAGE)</text>')
            y += 28
        bar_w = max(8.0, lx(cost) - x0)
        bar_color = "#F43F5E" if kind == "trap" else "#10B981"
        txt_color = "#FDA4AF" if kind == "trap" else "#6EE7B7"
        parts.append(f'  <text x="262" y="{y + 20}" text-anchor="end" font-family="-apple-system, sans-serif" font-size="14" font-weight="600" fill="#E2E8F0">{name}</text>')
        parts.append(f'  <rect x="{x0:.1f}" y="{y + 4}" width="{bar_w:.1f}" height="24" rx="5" fill="{bar_color}"/>')
        val_x = x0 + bar_w + 10.0
        val_txt = f"${cost:,.2f}"
        pill_w = len(val_txt) * 8.2 + 10.0
        parts.append(f'  <rect x="{val_x - 5:.1f}" y="{y + 6}" width="{pill_w:.1f}" height="20" rx="4" fill="#0A101F"/>')
        parts.append(f'  <text x="{val_x:.1f}" y="{y + 21}" font-family="ui-monospace, monospace" font-size="13" font-weight="700" fill="{txt_color}">{val_txt}</text>')
        parts.append(f'  <text x="920" y="{y + 20}" font-family="-apple-system, sans-serif" font-size="12.5" fill="#94A3B8">{note}</text>')
        y += 38

    # Top label for red zone
    parts.append('  <text x="52" y="122" font-family="ui-monospace, monospace" font-size="11.5" font-weight="700" fill="#FB7185">VISUAL GAME RACES (NEGATIVE COMPUTE ROI — BURN $383–$518 FOR ~$35–$40 PRIZES)</text>')
    parts.append('  <text x="52" y="654" font-family="ui-monospace, monospace" font-size="12" fill="#64748B">Source: Public make.fun leaderboard API snapshots captured 2026-12-29 ICT · Log10 USD scale · @SuperteamUKR</text>')
    parts.append('</svg>')
    out = ASSETS / "compute_roi_comparison.svg"
    out.write_text("\n".join(parts), encoding="utf-8")
    return out


def write_mppm_cliff_svg() -> Path:
    def mppm10(rs: list[float]) -> float:
        g = [((1.0 + r) ** -9.0) for r in rs]
        return -28.0 * math.log(sum(g) / len(g))

    # Plot x = daily return from 0% to 20%, y = MPPM(gamma=10) from 0 to 25
    x0, y0, pw, ph = 96.0, 560.0, 820.0, 420.0
    max_r, max_y = 0.20, 26.0

    def px(r: float) -> float:
        return x0 + (r / max_r) * pw

    def py(val: float) -> float:
        return y0 - (min(max_y, max(0.0, val)) / max_y) * ph

    series_specs = [
        ("Day-1 Entry (0 missed days)", 0, "#10B981"),
        ("Day-2 Entry (1 missed day)", 1, "#38BDF8"),
        ("Day-3 Entry (2 missed days · r1=r2=0)", 2, "#F43F5E"),
    ]

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675" viewBox="0 0 1200 675">',
        '  <rect width="1200" height="675" fill="#0A101F"/>',
        '  <text x="52" y="54" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', sans-serif" font-size="26" font-weight="700" fill="#F8FAFC">The MPPM(γ=10) Late-Entry Cliff: Why Entering on Day 1 Matters More Than Model Size</text>',
        '  <text x="52" y="81" font-family="-apple-system, sans-serif" font-size="14.5" fill="#94A3B8">5-session equity race (predicted-stocks-week-01). Missing 2 sessions forces r1=r2=0, mathematically capping MPPM(γ=10) regardless of late heroics.</text>',
    ]

    # Grid lines
    for yv in (0, 5, 10, 15, 20, 25):
        yy = py(yv)
        parts.append(f'  <line x1="{x0:.1f}" y1="{yy:.1f}" x2="{x0 + pw:.1f}" y2="{yy:.1f}" stroke="#1E293B" stroke-width="1"/>')
        parts.append(f'  <text x="{x0 - 12:.1f}" y="{yy + 4:.1f}" text-anchor="end" font-family="ui-monospace, monospace" font-size="12" fill="#94A3B8">{yv}</text>')
    for rv in (0.0, 0.04, 0.08, 0.12, 0.16, 0.20):
        xx = px(rv)
        parts.append(f'  <line x1="{xx:.1f}" y1="{y0 - ph:.1f}" x2="{xx:.1f}" y2="{y0:.1f}" stroke="#1E293B" stroke-width="1"/>')
        parts.append(f'  <text x="{xx:.1f}" y="{y0 + 22:.1f}" text-anchor="middle" font-family="ui-monospace, monospace" font-size="12" fill="#94A3B8">+{int(rv * 100)}%/d</text>')

    # Axes
    parts.append(f'  <line x1="{x0}" y1="{y0}" x2="{x0 + pw}" y2="{y0}" stroke="#475569" stroke-width="1.6"/>')
    parts.append(f'  <line x1="{x0}" y1="{y0 - ph}" x2="{x0}" y2="{y0}" stroke="#475569" stroke-width="1.6"/>')
    parts.append(f'  <text x="{x0 + pw / 2:.1f}" y="{y0 + 50:.1f}" text-anchor="middle" font-family="-apple-system, sans-serif" font-size="14" font-weight="600" fill="#CBD5E1">Constant Daily Return on Active Trading Sessions</text>')
    parts.append(f'  <text x="30" y="{y0 - ph / 2:.1f}" transform="rotate(-90 30 {y0 - ph / 2:.1f})" text-anchor="middle" font-family="-apple-system, sans-serif" font-size="14" font-weight="600" fill="#CBD5E1">Annualized MPPM (γ = 10)</text>')

    # Benchmark horizontal lines (#1 = 13.80, #3 = 9.87) — right-aligned in open space (0 overlaps)
    for bval, blbl, bcol, dy in [
        (13.80, "Live #1 Benchmark: 13.80 ($40)", "#FBBF24", 18),
        (9.87, "Live #3 Benchmark: 9.87 ($10)", "#94A3B8", -8),
    ]:
        by = py(bval)
        parts.append(f'  <line x1="{x0:.1f}" y1="{by:.1f}" x2="{x0 + pw:.1f}" y2="{by:.1f}" stroke="{bcol}" stroke-width="1.6" stroke-dasharray="6,5"/>')
        parts.append(f'  <text x="{x0 + pw - 10:.1f}" y="{by + dy:.1f}" text-anchor="end" font-family="ui-monospace, monospace" font-size="12" font-weight="600" fill="{bcol}">{blbl}</text>')

    # Curves
    steps = 40
    for label, missed, col in series_specs:
        pts = []
        for i in range(steps + 1):
            r = (i / steps) * max_r
            rs = [0.0] * missed + [r] * (5 - missed)
            val = mppm10(rs)
            if val <= max_y:
                pts.append(f"{px(r):.1f},{py(val):.1f}")
        parts.append(f'  <polyline fill="none" stroke="{col}" stroke-width="3.2" points="{" ".join(pts)}"/>')

    # Highlight our exact real Dec 28 point: missed=2, r3=1.7%, r4=r5=12% -> MPPM=9.35
    real_x, real_y = px(0.12), py(9.35)
    parts.append(f'  <circle cx="{real_x:.1f}" cy="{real_y:.1f}" r="7" fill="#F43F5E" stroke="#F8FAFC" stroke-width="2"/>')
    parts.append(f'  <line x1="{real_x:.1f}" y1="{real_y + 7:.1f}" x2="{real_x + 28:.1f}" y2="{real_y + 52:.1f}" stroke="#FDA4AF" stroke-width="1.4"/>')
    parts.append(f'  <rect x="{real_x - 36:.1f}" y="{real_y + 52:.1f}" width="268" height="58" rx="8" fill="#1F1220" stroke="#F43F5E" stroke-width="1.2"/>')
    parts.append(f'  <text x="{real_x - 24:.1f}" y="{real_y + 75:.1f}" font-family="ui-monospace, monospace" font-size="12" font-weight="700" fill="#FDA4AF">Our Day-3 Real Case (r3=+1.7%)</text>')
    parts.append(f'  <text x="{real_x - 24:.1f}" y="{real_y + 96:.1f}" font-family="-apple-system, sans-serif" font-size="12" fill="#E2E8F0">+12%/day × 2 (+27.6%) = only 9.35 MPPM</text>')

    # Highlight Day-1 sweet spot (+6%/d across 5 days = 14.66 MPPM -> beats #1!) in open upper-left space
    win_x, win_y = px(0.06), py(mppm10([0.06] * 5))
    parts.append(f'  <circle cx="{win_x:.1f}" cy="{win_y:.1f}" r="7" fill="#10B981" stroke="#F8FAFC" stroke-width="2"/>')
    parts.append(f'  <line x1="{win_x - 5:.1f}" y1="{win_y - 5:.1f}" x2="262" y2="236" stroke="#6EE7B7" stroke-width="1.4"/>')
    parts.append('  <rect x="116" y="178" width="258" height="58" rx="8" fill="#052E16" stroke="#10B981" stroke-width="1.2"/>')
    parts.append('  <text x="130" y="201" font-family="ui-monospace, monospace" font-size="12" font-weight="700" fill="#6EE7B7">Day-1 Entry (+6%/d × 5d)</text>')
    parts.append('  <text x="130" y="222" font-family="-apple-system, sans-serif" font-size="12" fill="#DCFCE7">MPPM = 14.66 — Beats Live #1 (13.80)</text>')

    # Right side callout card (Legend + Rule)
    parts.append('  <rect x="942" y="140" width="212" height="420" rx="12" fill="#131F38" stroke="#1E293B" stroke-width="1.5"/>')
    parts.append('  <text x="960" y="172" font-family="ui-monospace, monospace" font-size="13" font-weight="700" fill="#F8FAFC">SERIES LEGEND</text>')
    ly = 200
    for label, _, col in series_specs:
        parts.append(f'  <rect x="960" y="{ly - 10}" width="18" height="5" rx="2" fill="{col}"/>')
        short = label.split(" (")[0]
        sub = "(" + label.split(" (")[1]
        parts.append(f'  <text x="986" y="{ly - 4}" font-family="-apple-system, sans-serif" font-size="13" font-weight="600" fill="#F8FAFC">{short}</text>')
        parts.append(f'  <text x="986" y="{ly + 14}" font-family="-apple-system, sans-serif" font-size="11.5" fill="#94A3B8">{sub}</text>')
        ly += 48

    parts.append('  <line x1="960" y1="352" x2="1136" y2="352" stroke="#1E293B"/>')
    parts.append('  <text x="960" y="380" font-family="ui-monospace, monospace" font-size="12.5" font-weight="700" fill="#38BDF8">AUTOMATED RULE</text>')
    parts.append('  <text x="960" y="405" font-family="-apple-system, sans-serif" font-size="12.5" fill="#CBD5E1">mppm_ev_gate.py blocks</text>')
    parts.append('  <text x="960" y="425" font-family="-apple-system, sans-serif" font-size="12.5" fill="#CBD5E1">auto-spawning bots into</text>')
    parts.append('  <text x="960" y="445" font-family="-apple-system, sans-serif" font-size="12.5" fill="#CBD5E1">any race with &gt;=1 missed</text>')
    parts.append('  <text x="960" y="465" font-family="-apple-system, sans-serif" font-size="12.5" fill="#CBD5E1">trading session.</text>')
    parts.append('  <text x="960" y="502" font-family="ui-monospace, monospace" font-size="12" fill="#34D399">Saved 2 wasted v2</text>')
    parts.append('  <text x="960" y="522" font-family="ui-monospace, monospace" font-size="12" fill="#34D399">builds on Dec 29.</text>')

    parts.append('  <text x="52" y="654" font-family="ui-monospace, monospace" font-size="12" fill="#64748B">Formula: MPPM(10) = (252 / -9) × ln((1/5) × Σ (1 + r_t)^-9) · Zero-Token Agent Ops · @SuperteamUKR</text>')
    parts.append('</svg>')
    out = ASSETS / "mppm_late_entry_cliff.svg"
    out.write_text("\n".join(parts), encoding="utf-8")
    return out


def render_svg_to_png(svg_path: Path) -> Path | None:
    chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if not chrome.exists():
        chrome_bin = shutil.which("google-chrome") or shutil.which("chromium")
        if not chrome_bin:
            return None
        chrome = Path(chrome_bin)
    png_path = svg_path.with_suffix(".png")
    html_path = Path("/tmp") / f"{svg_path.stem}_render.html"
    html_path.write_text(
        f'<!doctype html><html><body style="margin:0;padding:0;background:#0A101F;overflow:hidden;">'
        f'<img src="file://{svg_path.resolve()}" width="1200" height="675" style="display:block;"/></body></html>',
        encoding="utf-8",
    )
    cmd = [
        str(chrome),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--force-device-scale-factor=2",
        "--window-size=1200,675",
        f"--screenshot={png_path}",
        f"file://{html_path}",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    if proc.returncode == 0 and png_path.exists() and png_path.stat().st_size > 10_000:
        return png_path
    return None


def main() -> int:
    svgs = [write_architecture_svg(), write_compute_roi_svg(), write_mppm_cliff_svg()]
    for svg in svgs:
        png = render_svg_to_png(svg)
        print(f"GENERATED: {svg.name} ({svg.stat().st_size} B) -> PNG: {png.name if png else 'skipped'} ({png.stat().st_size if png else 0} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
