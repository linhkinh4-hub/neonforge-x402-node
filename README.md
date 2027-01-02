# NeonForge Edge MCP, GEO/AEO Tools & x402 Gateway

[![linhkinh4-hub/neonforge-x402-node MCP server](https://glama.ai/mcp/servers/linhkinh4-hub/neonforge-x402-node/badges/score.svg)](https://glama.ai/mcp/servers/linhkinh4-hub/neonforge-x402-node)
[![NeonForge x402 Node MCP connector](https://glama.ai/mcp/connectors/com.onrender.neonforge-x402-node/neon-forge-x402-node/badges/score.svg)](https://glama.ai/mcp/connectors/com.onrender.neonforge-x402-node/neon-forge-x402-node)

Deterministic, **zero-LLM** developer utilities running at `<1.2 ms p99` CPU on **Cloudflare Workers Free** (`x402 v2` + Streamable HTTP `MCP` + `Google A2A v1.0`), paired with **free browser tools (`100/100 Grade A+` self-score)**, **ready-to-import n8n workflows**, and **Pay-Per-Event Apify Store Actors**.

## Live Products & Free Tools
- **Buy Full Dev Kit ($19 · Card / PayPal · Payhip):** https://payhip.com/b/0hGem
- **RapidAPI Hub (5 Live Edge REST Endpoints):** https://rapidapi.com/KinhLinh/api/neonforge-edge-utils
- **Free 1-Click GEO/AEO & `llms.txt` Grader (`100/100 A+`):** https://geo-llms-grader.pages.dev/
- **Free VN TT78 E-Invoice XML Checker (`100/100 A+`, client-side):** https://vn-einvoice-xml.pages.dev/
- **Cloudflare Edge MCP Storefront (`$19 USDC` x402 + Apify + RapidAPI):** https://neonforge-edge-mcp.docdao-worker-api.workers.dev/buy-kit
- **Streamable HTTP MCP Endpoint:** `https://neonforge-edge-mcp.docdao-worker-api.workers.dev/mcp`
- **Discovery Manifests:** [`/.well-known/mcp.json`](https://neonforge-edge-mcp.docdao-worker-api.workers.dev/.well-known/mcp.json) · [`/.well-known/agent-card.json`](https://neonforge-edge-mcp.docdao-worker-api.workers.dev/.well-known/agent-card.json) · [`/.well-known/x402`](https://neonforge-edge-mcp.docdao-worker-api.workers.dev/.well-known/x402)
- **Glama MCP Server & Connector:** [Server](https://glama.ai/mcp/servers/linhkinh4-hub/neonforge-x402-node) · [Connector](https://glama.ai/mcp/connectors/com.onrender.neonforge-x402-node/neon-forge-x402-node)
- **Legacy Render Alpha Terminal:** https://neonforge-x402-node.onrender.com · [x402scan (26/26)](https://www.x402scan.com/server/3ae136cf-fa74-4333-a12d-290a40ceb535)

## Hosted Apify Store Actors (Card / PayPal · `$0.00005` start fee)
| Actor | Price | Use Case |
|---|---|---|
| [GEO / AEO, AI-Crawler & `llms.txt` Bulk Auditor](https://apify.com/rational_folder/geo-aeo-ai-crawler-auditor) | `$0.004/URL` | Audit 100–2,000 URLs, 7 AI bots, JSON-LD & `/llms.txt` |
| [Multi-ATS Live Jobs Scraper](https://apify.com/rational_folder/multi-ats-live-jobs-scraper) | `$0.001/job` | Greenhouse, Ashby, Lever & SmartRecruiters jobs |
| [Bulk Email & DNS Verifier](https://apify.com/rational_folder/email-dns-mx-dmarc-verifier) | `$0.002/email` | MX, SPF, DMARC, role & disposable checks |
| [PDF to Clean RAG Markdown Extractor](https://apify.com/rational_folder/pdf-to-rag-markdown-extractor) | `$0.005/PDF` | Clean Markdown + chunk arrays for vector stores |
| [Solana, Whale & Polymarket Intel](https://apify.com/rational_folder/neonforge-solana-polymarket-intel) | Pay-Per-Event | SPL risk, whales & Polymarket CLOB spread/depth |

## Ready-to-Import n8n Workflow Templates
- [`examples/n8n-geo-aeo-audit.json`](./examples/n8n-geo-aeo-audit.json) — Bulk GEO/AEO audit & alert when score `< 80`
- [`examples/n8n-multi-ats-jobs-monitor.json`](./examples/n8n-multi-ats-jobs-monitor.json) — Daily Greenhouse/Ashby/Lever job monitor
- [`examples/n8n-pdf-to-rag-pipeline.json`](./examples/n8n-pdf-to-rag-pipeline.json) — PDF URL to clean RAG Markdown chunk splitter

## Cloudflare Edge API & MCP Routes (`22/22` tests PASS)
| Route | Auth | Purpose |
|---|---|---|
| `GET /v1/health` | Free | Health & CPU budget (`10 ms` Free tier) |
| `POST /v1/preview/geo` | Free (10/min/IP) | SSRF-safe live URL GEO/AEO preview |
| `POST /v1/audit/geo` | x402 / Prepaid / RapidAPI | Full deterministic GEO/AEO, JSON-LD & 7-bot audit |
| `POST /v1/verify/email-dns` | x402 / Prepaid / RapidAPI | Email MX/SPF/DMARC & disposable check |
| `POST /v1/repair/json` | x402 / Prepaid / RapidAPI | Deterministic dirty JSON repair |
| `POST /v1/vn/einvoice-xml` | x402 / Prepaid / RapidAPI | Vietnamese TT78 e-invoice XML & mod-11 MST validator |
| `POST /v1/kit/buy-x402` | `$19 USDC` (Base / Solana) | Instant Dev Kit ZIP + 5,000 prepaid MCP calls |

```json
{
  "mcpServers": {
    "neonforge-edge-mcp": {
      "url": "https://neonforge-edge-mcp.docdao-worker-api.workers.dev/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_PREPAID_KEY"
      }
    }
  }
}
```

## Live 8-Site GEO/AEO Benchmark (Zero-LLM, `POST /v1/preview/geo`)
| Domain | Round-trip | Score | Grade | `/llms.txt` | JSON-LD | AI Crawlers |
|---|---:|---:|---:|---|---:|---|
| `supabase.com` | 237 ms | **100** | **A+** | Yes (967 links) | 4 valid | 7/7 allowed |
| `vercel.com` | 461 ms | **90** | **A** | Yes (115 links) | 3 valid | partial |
| `linear.app` | 1,190 ms | **68** | **C** | Yes (186 links) | 0 | partial |
| `openai.com` | 252 ms | 43 | F | Missing | 0 | partial |
| `stripe.com` | 894 ms | 33 | F* | Yes (307 links) | 0* | partial |
| `cloudflare.com` | 362 ms | 20 | F* | Missing | 0* | 7/7 allowed |
| `anthropic.com` | 234 ms | 20 | F* | Missing | 0* | 7/7 allowed |
| `docs.python.org` | 589 ms | 13 | F* | Missing | 0* | partial |

*\*Origin HTML reads are capped at `256 KiB` on Workers Free; bot-challenge or JS-gated homepages score lower under static crawler fetches.*

## RapidAPI Hub (Card / PayPal) & Technical Write-ups
- [Solana Token Risk, Whale & Polymarket Edge API](https://rapidapi.com/KinhLinh/api/solana-token-risk-whale-polymarket-edge-api)
- [Brand Availability, Web SEO & GitHub Audit API](https://rapidapi.com/KinhLinh/api/brand-availability-web-seo-github-audit-api)
- [Dev.to: Building a `<1.2ms` Zero-LLM GEO/AEO & `llms.txt` Auditor on Cloudflare Workers](https://dev.to/linhkinh4hub/building-a-12ms-zero-llm-geoaeo-llmstxt-auditor-on-cloudflare-workers-3kk0)
- [Dev.to: 3 Zero-LLM n8n Workflows Below `$0.005/Item`](https://dev.to/linhkinh4hub/3-zero-llm-n8n-workflows-that-cut-scraping-rag-bills-below-0005item-593f)
