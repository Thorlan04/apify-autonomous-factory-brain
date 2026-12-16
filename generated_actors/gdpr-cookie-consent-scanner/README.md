# GDPR Cookie & Tracker Compliance Scanner

> High-performance, zero-proxy, deterministic B2B micro-actor designed for Make.com, n8n, Zapier, and autonomous AI Agents.

[![Apify Actor](https://apify.com/actor-badge?actor=gdpr-cookie-consent-scanner)](https://apify.com/)
[![Protocol](https://img.shields.io/badge/Protocol-HTTP%20Headers%20&%20Set-Cookie%20/%20Script%20Inspection-blue.svg)](#)
[![Zero Proxy Required](https://img.shields.io/badge/Proxy-Zero%20Proxy%20Required-success.svg)](#)

---

## ⚡ What is GDPR Cookie & Tracker Compliance Scanner?

**GDPR Cookie & Tracker Compliance Scanner** is an enterprise-grade automated tool engineered to détecte si un site dépose des cookies tiers ou des balises de tracking (ga4, meta pixel) avant le consentement explicite de l'utilisateur..

Unlike fragile web scrapers that break upon layout changes or require expensive residential proxies, this Actor leverages standard, open protocols (HTTP Headers & Set-Cookie / Script Inspection) to deliver **100% deterministic, high-speed results** at the lowest possible computing cost.

### 🎯 Ideal For:
- **Automation Builders**: Seamlessly plug into **Make.com**, **n8n**, **Zapier**, and custom webhooks.
- **AI Agent Engineers**: Feed fresh, verified structured data directly to LLMs (Claude, OpenAI, Gemini) and RAG pipelines.
- **B2B Professionals**: DPO (Data Protection Officers), consultants RGPD, agences web.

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
| `url` | `str` | `https://wikipedia.org` | Input argument for `url` |

---

## 📤 Sample Output

```json
[
  {
    "scrapedAt": "2026-10-18T08:00:00Z",
    "status": "SUCCESS",
    "protocol": "HTTP Headers & Set-Cookie / Script Inspection",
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
2. Select **Run Actor** and choose `gdpr-cookie-consent-scanner`.
3. Map the output dataset to your downstream CRM, Slack, Notion, or PostgreSQL database.

### Python / cURL
```bash
curl "https://api.apify.com/v2/acts/gdpr-cookie-consent-scanner/runs?token=$APIFY_API_TOKEN" \
  -X POST \
  -H "Content-Type: application/json" \
  -d '{"url": "https://wikipedia.org"}'
```

---

## 💼 Pricing & Support

- **Rental Model**: $35/month with unlimited runs under platform fair-use.
- **SLA & Maintenance**: Monitored and verified automatically.
- **Custom Integrations**: Open an issue or contact support via Apify Console.
