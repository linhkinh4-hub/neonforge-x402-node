# NeonForge x402 Node — Solana USDC Autonomous M2M Service

Zero-dependency Python 3.12 HTTP `402 Payment Required` (x402) service + stdio MCP bridge settling Solana mainnet USDC per tool call via **PayAI Facilitator** (`https://facilitator.payai.network`) straight to `HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz`.

## Endpoints (Solana USDC · 0 LLM Token Cost on Execution)
| Route | Price | Purpose |
|---|---|---|
| `POST /v1/audit/web-geo` | `0.02 USDC` | SEO, AI-search (`llms.txt`, JSON-LD), and security header audit |
| `POST /v1/audit/github-repo` | `0.03 USDC` | Anti-honeypot, star-farming, and bounty-health inspection |
| `POST /v1/extract/clean-doc` | `0.02 USDC` | Token-efficient HTML-to-Markdown + link extraction |
| `POST /v1/solana/token-risk` | `0.02 USDC` | Flagship live RugCheck + DexScreener Solana SPL risk verdict |
| `GET /.well-known/x402` | Free | Machine-readable x402 discovery catalog |
| `GET /llms.txt` | Free | Agent discovery guide |

## Local Verification
```bash
python3 -m unittest discover -s tests -v
```

## Deploy Free 24/7 (Separate from Đọc Dạo)

### Option A: Render Free Tier (Recommended, Blueprint `render.yaml` Included)
1. Push `_sandbox/auto-revenue-lab/` to its own public GitHub repo (`.gitignore` already excludes `*.env`).
2. On https://dashboard.render.com → **New +** → **Blueprint** (or **Web Service**) → select the repo.
3. Render reads `render.yaml` automatically (`startCommand: python3 src/server.py --host 0.0.0.0 --port $PORT`, `healthCheckPath: /health`).
4. In Render **Environment**, add `GITHUB_TOKEN` (read-only fine-grained PAT) so `/v1/audit/github-repo` gets 5,000 req/hr.
5. *(Optional anti-sleep)* Ping `https://<your-app>.onrender.com/health` every 14 min via UptimeRobot free plan.

### Option B: Fly.io (`Dockerfile` Included)
```bash
fly launch --no-deploy
fly secrets set GITHUB_TOKEN="github_pat_..."
fly deploy
```

## Register & Verify on PayAI / x402 Bazaar
1. **CRITICAL Phantom Wallet Check:** Ensure `HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz` has an initialized **Solana USDC Associated Token Account (ATA)** (hold/swap even `0.01 USDC` once in Phantom so the ATA exists on-chain).
2. PayAI provides **1,000 free facilitator settlements/verifications** at `https://facilitator.payai.network` with no API key required. Once a client pays/settles an x402 request with `extensions.bazaar`, PayAI indexes it automatically; verify with:
   ```bash
   curl "https://facilitator.payai.network/discovery/resources?type=http" | grep -i onrender
   ```
3. Manage merchant analytics / API keys at `https://payai.network` and list `src/mcp_bridge.py` on `mcp.so` / Smithery.
