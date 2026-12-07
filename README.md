# NeonForge Alpha Terminal — x402 v2, Remote HTTP MCP, Google A2A & Telegram Signal Bot

Zero-dependency Python 3.12 **Triple-Protocol Agent Hub** (`x402 v2` + Streamable HTTP `MCP` + `Google A2A v1.0`) + live **Alpha Terminal UI** + built-in **Telegram Signal Bot** with Jupiter Referral Fee attribution, settling USDC via **PayAI Facilitator** straight to `HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz`.

- **Live Alpha Terminal:** https://neonforge-x402-node.onrender.com
- **x402scan (26/26):** https://www.x402scan.com/server/3ae136cf-fa74-4333-a12d-290a40ceb535
- **OpenAPI 3.1:** https://neonforge-x402-node.onrender.com/openapi.json
- **A2A Agent Card:** https://neonforge-x402-node.onrender.com/.well-known/agent.json
- **Remote HTTP MCP:** `POST https://neonforge-x402-node.onrender.com/mcp`

## Paid Endpoints (`12` Tools / `26` Total Routes, `0` LLM Token Cost)
| Route | Price (USDC) | Purpose |
|---|---|---|
| `GET/POST /v1/ping` | `0.001` | x402 connectivity ping + live Solana mainnet slot |
| `GET/POST /v1/polymarket/edge` | `0.015` | Live Polymarket CLOB spread_bps, top-5 USD depth & imbalance |
| `GET/POST /v1/solana/jupiter-quote` | `0.005` | Live Jupiter V6 swap quote, DEX route hops & price impact |
| `GET/POST /v1/solana/whale-holders` | `0.01` | Top-20 SPL holder concentration & insider exposure check |
| `GET/POST /v1/solana/wallet-intel` | `0.005` | Wallet SOL/USDC balances, ATA status, SPL count & tier |
| `GET/POST /v1/solana/trending` | `0.005` | Live DexScreener top boosted Solana tokens + liquidity/volume |
| `GET/POST /v1/solana/tx-decode` | `0.005` | Decode Solana tx status, invoked programs & balance deltas |
| `GET/POST /v1/crypto/indicators` | `0.005` | Live OHLCV EMA9/21, RSI14, MACD & trend signal |
| `GET/POST /v1/extract/clean-doc` | `0.005` | Token-efficient HTML-to-Markdown + link extraction |
| `GET/POST /v1/solana/token-risk` | `0.01` | Real-time RugCheck + DexScreener SPL rug-risk verdict |
| `GET/POST /v1/audit/web-geo` | `0.01` | SEO, AI-discovery (`llms.txt`/JSON-LD) & security headers |
| `GET/POST /v1/audit/github-repo` | `0.015` | Anti-honeypot, star-farming & GitHub bounty health check |
| `GET /health` · `/.well-known/agent.json` · `/llms.txt` | Free | Health, Google A2A card & agent discovery guide |

## 30-Second Telegram Signal Bot + Jupiter Referral Fee Setup
1. Create a bot with `@BotFather` and set `TELEGRAM_BOT_TOKEN` (+ optional `TELEGRAM_WEBHOOK_SECRET` and `JUPITER_REFERRAL_ACCOUNT`) in Render **Environment**.
2. Point the webhook to Render:
   ```bash
   curl -X POST "https://api.telegram.org/bot<TOKEN>/setWebhook" \
     -d "url=https://neonforge-x402-node.onrender.com/webhook/telegram"
   ```
3. Commands: `/rug <mint>`, `/whales <mint>`, `/poly [kw]`, `/quote <SOL> <USDC>`, `/ta <SOL>`, `/trending`.
