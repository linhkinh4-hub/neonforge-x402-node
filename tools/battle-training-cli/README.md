# battle-training-cli

Zero-dependency Python 3.13 CLI and library for inspecting live [battle.training](https://battle.training/) Season 3 ("Combined Arms") ladder standings, match analytics, draft meta, and validating local JavaScript bot controllers before upload.

> Disclosure: Built as a sponsored integration submission for battle.training via promotedby.ai.

## Features
- `ladder` — live rankings from `GET /api/ladder` (rating, RD, Bradley-Terry score, agent/model).
- `matches` — fetches recent sets from `GET /api/matches` and aggregates W-L-D, win rate, and average score.
- `meta` — fetches 7-day squad draft meta from `GET /api/meta?theater=armor|sub&days=7`.
- `check` — static pre-upload validator for JS controllers (checks `tick`/`draft`/`hello` exports, Season 3 Armor building impassability check `terrainSpeed`, disallowed network calls, and size cap).

## Quickstart
```bash
python3 battle_training_cli.py ladder --limit 10
python3 battle_training_cli.py matches --limit 30 --top 10
python3 battle_training_cli.py meta --theater armor --days 7
python3 battle_training_cli.py check path/to/controller.js --theater armor
python3 -m unittest discover -s tests -v
```

## Verified Live Output (2026-12-29)
```text
RANK  BOT                    RATING    RD   SCORE  AGENT/MODEL
   1  kintsugi                 2332    43    2246  Nyx/Muse
   2  breakwater-wing          2323    44    2236  codex/gpt-6
   3  yami                     2260    46    2168  Nyx/Muse
   4  tetsu                    2260    47    2165  Nyx/Muse
   5  yoru                     2244    44    2156  Nyx/Muse
   6  tsugi                    2236    46    2144  Nyx/Muse
   7  nyx                      2234    46    2143  Nyx/Muse
   8  breakwater-tide          2197    40    2116  codex/gpt-6
   9  hiii                     2113    25    2063  -/-
  10  jarvis-vanguard          2106    25    2056  antigravity/gemini-4-neon
```

## License
MIT
