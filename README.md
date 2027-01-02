# NeonForge Edge MCP, x402 v2 & Zero-LLM Utility Suite

Sub-millisecond **0-LLM** developer & AI-agent infrastructure running live on **Cloudflare Workers Free (TypeScript)**, **Cloudflare Pages**, and **Apify Cloud**.

## Live Production Endpoints

| Service | Live URL | Runtime & SLA |
|---|---|---|
| **Edge MCP Server (Streamable HTTP)** | `https://neonforge-edge-mcp.docdao-worker-api.workers.dev/mcp` | Cloudflare Workers TS · `40.56 KiB` · `2 ms` startup |
| **MCP Discovery Manifest** | `https://neonforge-edge-mcp.docdao-worker-api.workers.dev/.well-known/mcp.json` | 4 deterministic tools |
| **Google A2A Agent Card** | `https://neonforge-edge-mcp.docdao-worker-api.workers.dev/.well-known/agent-card.json` | A2A v1.0 |
| **x402 v2 Bazaar Catalog** | `https://neonforge-edge-mcp.docdao-worker-api.workers.dev/.well-known/x402` | Base USDC (`eip155:8453`) + Solana USDC (`$0`-fee Dexter) |
| **Free GEO / AEO & `llms.txt` Grader** | https://geo-llms-grader.pages.dev | 100% Client-Side Browser (zero upload) |
| **Free VN E-Invoice XML Checker (TT78)** | https://vn-einvoice-xml.pages.dev | 100% Client-Side Browser (zero upload) |

## Live Apify Cloud Actors (`rational_folder`)

1. **GEO / AEO, AI-Crawler & `llms.txt` Bulk Auditor** — https://apify.com/rational_folder/geo-aeo-ai-crawler-auditor
2. **Multi-ATS Live Jobs Scraper (Greenhouse, Ashby, Lever, SmartRecruiters)** — https://apify.com/rational_folder/multi-ats-live-jobs-scraper
3. **Bulk Email & DNS Verifier (MX, SPF, DMARC, Disposable, Typos)** — https://apify.com/rational_folder/email-dns-mx-dmarc-verifier
4. **PDF to Clean RAG Markdown & JSON Extractor** — https://apify.com/rational_folder/pdf-to-rag-markdown-extractor

## 4 Edge MCP Tools (x402 v2 USDC or Stateless HMAC Prepaid Key)

| Tool | Route | Price | Purpose |
|---|---|---:|---|
| `audit_geo_aeo` | `POST /v1/audit/geo` | `$0.005` | Metadata, JSON-LD, 7-bot AI crawler `robots.txt` matrix & `/llms.txt` scorer |
| `verify_email_dns` | `POST /v1/verify/email-dns` | `$0.005` | RFC syntax, disposable/role check + Cloudflare DoH MX/SPF/DMARC |
| `repair_dirty_json` | `POST /v1/repair/json` | `$0.002` | Strip fences/comments, fix single quotes, trailing commas, Python literals & truncation |
| `parse_vn_einvoice_xml` | `POST /v1/vn/einvoice-xml` | `$0.005` | Vietnamese TT78 / NĐ123 XML parser, mod-11 MST check, totals & `<DSKy>` audit |

## Quick Test

```bash
curl -s https://neonforge-edge-mcp.docdao-worker-api.workers.dev/v1/health
curl -s https://neonforge-edge-mcp.docdao-worker-api.workers.dev/.well-known/mcp.json
```

<a id="dev-kit"></a>
## Self-Hosted Commercial Dev Kit (`v1.0` — `$19 USDC` Instant Delivery)

**[Open Storefront (`/buy-kit`)](https://neonforge-edge-mcp.docdao-worker-api.workers.dev/buy-kit)** · Instant zero-KYC fulfillment via **x402 v2 USDC** (Base `eip155:8453` or Solana, `$0`-fee Dexter facilitator) — returns `neonforge-edge-geo-kit-v1.0.zip` **plus 5,000 prepaid Edge MCP calls** (`X-Prepaid-Key`, 365 days) in the same HTTP response:

```bash
curl -i -X POST https://neonforge-edge-mcp.docdao-worker-api.workers.dev/v1/kit/buy-x402
# Returns HTTP 402 with Base/Solana USDC payment instructions ($19.00 USDC)
# Retry with PAYMENT-SIGNATURE header -> HTTP 200 ZIP + X-Prepaid-Key
```

Prefer **Card or PayPal** right now? Run any of our 4 hosted Pay-Per-Event Actors directly on **Apify Store** (linked above).
