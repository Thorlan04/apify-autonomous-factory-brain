# Sitemap XML Deep Health & Canonical Status Checker

> High-performance, zero-proxy, deterministic B2B micro-actor designed for Make.com, n8n, Zapier, and autonomous AI Agents.

[![Apify Actor](https://apify.com/actor-badge?actor=sitemap-xml-deep-health-auditor)](https://apify.com/)
[![Protocol](https://img.shields.io/badge/Protocol-XML%20Sitemap%20Parsing%20&%20Fast%20HEAD%20Requests-blue.svg)](#)
[![Zero Proxy Required](https://img.shields.io/badge/Proxy-Zero%20Proxy%20Required-success.svg)](#)

---

## ⚡ What is Sitemap XML Deep Health & Canonical Status Checker?

**Sitemap XML Deep Health & Canonical Status Checker** is an enterprise-grade automated tool engineered to analyse récursivement les sitemaps et sitemap-index d'un domaine pour vérifier les codes http, redirections, balises canoniques et dates de màj..

Unlike fragile web scrapers that break upon layout changes or require expensive residential proxies, this Actor leverages standard, open protocols (XML Sitemap Parsing & Fast HEAD Requests) to deliver **100% deterministic, high-speed results** at the lowest possible computing cost.

### 🎯 Ideal For:
- **Automation Builders**: Seamlessly plug into **Make.com**, **n8n**, **Zapier**, and custom webhooks.
- **AI Agent Engineers**: Feed fresh, verified structured data directly to LLMs (Claude, OpenAI, Gemini) and RAG pipelines.
- **B2B Professionals**: Consultants SEO, créateurs de sites e-commerce, webmasters.

---

## 🚀 Key Features

- **Zero-Proxy Architecture**: Works 100% reliably on standard cloud datacenter IPs without costly residential proxies.
- **Ultra-Fast Execution**: Minimal memory footprint (less than 256MB RAM) for lightning-fast runs.
- **Production-Ready JSON**: Validated structured output ready for direct database storage or API dispatch.
- **Continuous Maintenance**: Maintained and auto-updated weekly by the *Autonomous Factory Brain*.

---

## 📥 Input Parameters

| Parameter | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `sitemapUrl` | `str` | `https://www.python.org/sitemap.xml` | Input argument for `sitemapUrl` |
| `maxUrlsToCheck` | `int` | `50` | Input argument for `maxUrlsToCheck` |

---

## 📤 Sample Output

```json
[
  {
    "scrapedAt": "2026-10-18T08:00:00Z",
    "status": "SUCCESS",
    "protocol": "XML Sitemap Parsing & Fast HEAD Requests",
    "data": {
      "exampleKey": "exampleValue"
    }
  }
]
```

---

## 🔗 Integration Examples

### Make.com / n8n
1. Add an **Apify** node to your workflow.
2. Select **Run Actor** and choose `sitemap-xml-deep-health-auditor`.
3. Map the output dataset to your downstream CRM, Slack, Notion, or PostgreSQL database.

### Python / cURL
```bash
curl "https://api.apify.com/v2/acts/sitemap-xml-deep-health-auditor/runs?token=$APIFY_API_TOKEN" \
  -X POST \
  -H "Content-Type: application/json" \
  -d '{"sitemapUrl": "https://www.python.org/sitemap.xml", "maxUrlsToCheck": 50}'
```

---

## 💼 Pricing & Support

- **Rental Model**: $20/month with unlimited runs under platform fair-use.
- **SLA & Maintenance**: Monitored and verified automatically.
- **Custom Integrations**: Open an issue or contact support via Apify Console.
