# NeonForge Alpha Terminal — x402 v2, Remote HTTP MCP, Google A2A & Telegram Signal Bot

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-linhkinh4-hub-neonforge-x402-node-48a051cf/badge.svg)](https://www.tensorblock.co/mcp/servers/github-linhkinh4-hub-neonforge-x402-node-48a051cf)

[![linhkinh4-hub/neonforge-x402-node MCP server](https://glama.ai/mcp/servers/linhkinh4-hub/neonforge-x402-node/badges/score.svg)](https://glama.ai/mcp/servers/linhkinh4-hub/neonforge-x402-node)
[![NeonForge x402 Node MCP connector](https://glama.ai/mcp/connectors/com.onrender.neonforge-x402-node/neon-forge-x402-node/badges/score.svg)](https://glama.ai/mcp/connectors/com.onrender.neonforge-x402-node/neon-forge-x402-node)

Zero-dependency Python 3.12 **Triple-Protocol Agent Hub** (`x402 v2` + Streamable HTTP/Stdio `MCP` + `Google A2A v1.0`) + live **Alpha Terminal UI** + built-in **Telegram Signal Bot** with Jupiter Referral Fee attribution, settling USDC via **PayAI Facilitator** straight to **Solana** (`HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz`) and **Base (`eip155:8453`)** (`0xcd68b681d24ee2ac9a6c29b8b3226e640515c7bf`).

- **Live Alpha Terminal:** https://neonforge-x402-node.onrender.com
- **RapidAPI Hub (Solana, Whale & Polymarket Edge API — PayPal/Card):** https://rapidapi.com/KinhLinh/api/solana-token-risk-whale-polymarket-edge-api
- **RapidAPI Hub (Brand Availability, Web GEO & GitHub Audit API — PayPal/Card):** https://rapidapi.com/KinhLinh/api/brand-availability-web-seo-github-audit-api
- **x402scan (26/26):** https://www.x402scan.com/server/3ae136cf-fa74-4333-a12d-290a40ceb535
- **Glama MCP Server:** https://glama.ai/mcp/servers/linhkinh4-hub/neonforge-x402-node
- **Glama Remote MCP Connector:** https://glama.ai/mcp/connectors/com.onrender.neonforge-x402-node/neon-forge-x402-node
- **OpenAPI 3.1 (x402):** https://neonforge-x402-node.onrender.com/openapi.json
- **OpenAPI 3.0.3 (RapidAPI / Zyla):** https://neonforge-x402-node.onrender.com/rapidapi-openapi.json (`?bundle=solana-defi` · `?bundle=brand-web` · `?bundle=all`)
- **A2A Agent Card:** https://neonforge-x402-node.onrender.com/.well-known/agent.json
- **Remote HTTP MCP:** `POST https://neonforge-x402-node.onrender.com/mcp`
- **Telegram 4h Alpha Signal Channel:** https://t.me/neonforge_alpha_live (Bot: `@neonforge_alpha_x402_bot`)
- **Apify Store Actor:** https://apify.com/rational_folder/neonforge-solana-polymarket-intel

## Glama MCP Server & Online Inspector

View tool schemas, check the quality score, or test tools interactively before installing via our [Glama MCP Server listing](https://glama.ai/mcp/servers/linhkinh4-hub/neonforge-x402-node) and [Glama MCP Inspector](https://glama.ai/mcp/inspector):

- Browse all 15 Solana, DeFiLlama TVL, EVM gas, Polymarket CLOB, Jupiter V6, Brand Availability, Web GEO, and GitHub bounty-audit tools
- Connect locally via stdio (`python3 src/mcp_bridge.py`) or remotely over Streamable HTTP (`https://neonforge-x402-node.onrender.com/mcp`)

```json
{
  "mcpServers": {
    "neonforge": {
      "url": "https://neonforge-x402-node.onrender.com/mcp"
    }
  }
}
```

## Paid Endpoints (`15` Tools / `32` Total Routes, `0` LLM Token Cost)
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
| `GET/POST /v1/defi/protocol-tvl` | `0.002` | Live DeFiLlama protocol TVL, 1d/7d deltas & chain breakdown |
| `GET/POST /v1/evm/gas-oracle` | `0.001` | Live EVM EIP-1559 base fee, priority tips & congestion verdict |
| `GET/POST /v1/brand/check` | `0.005` | Live RDAP domains, handles, App Store & trademark links |
| `GET /health` · `/.well-known/agent.json` · `/llms.txt` | Free | Health, Google A2A card & agent discovery guide |

## 30-Second Telegram Signal Bot + Jupiter Referral Fee Setup
1. Create a bot with `@BotFather` and set `TELEGRAM_BOT_TOKEN` (+ optional `TELEGRAM_WEBHOOK_SECRET` and `JUPITER_REFERRAL_ACCOUNT`) in Render **Environment**.
2. Point the webhook to Render:
   ```bash
   curl -X POST "https://api.telegram.org/bot<TOKEN>/setWebhook" \
     -d "url=https://neonforge-x402-node.onrender.com/webhook/telegram"
   ```
3. Commands: `/rug <mint>`, `/whales <mint>`, `/poly [kw]`, `/quote <SOL> <USDC>`, `/ta <SOL>`, `/trending`.
