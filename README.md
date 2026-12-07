# NeonForge x402 Node — Polymarket Edge, Jupiter V6 & Solana Intelligence APIs

Zero-dependency Python 3.12 **x402 v2** (`HTTP 402 Payment Required`) + OpenAPI 3.1 + stdio MCP server settling micro-payments via **PayAI Facilitator** (`https://facilitator.payai.network`) straight to `HSqNPjiS2tDkXZ4NgxBtECwEyfSeFQS5kVTZZMfdTsrz`.

- **Live Service:** https://neonforge-x402-node.onrender.com
- **x402scan Listing:** https://www.x402scan.com/server/3ae136cf-fa74-4333-a12d-290a40ceb535
- **OpenAPI 3.1 Spec:** https://neonforge-x402-node.onrender.com/openapi.json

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
| `GET /health` · `GET /openapi.json` · `GET /llms.txt` | Free | Health, OpenAPI 3.1 spec & agent discovery guide |

## Run & Verify Locally
```bash
python3 -m unittest discover -s tests -v
npx -y @agentcash/discovery https://neonforge-x402-node.onrender.com -v
```

## Optional Multi-Chain (Zero-Deposit Base USDC) & GitHub Rate Limit
- Set `EVM_PAY_TO=0x...` in Render **Environment** to accept **Base mainnet USDC** (`eip155:8453`) alongside Solana mainnet USDC (`solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp`).
- Set `GITHUB_TOKEN` (read-only PAT) in Render **Environment** to raise `/v1/audit/github-repo` from 60 to 5,000 req/hr.
