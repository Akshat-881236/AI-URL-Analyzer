# AI URL Analyzer – AI-Powered Website SEO Audit & Recommendation Engine

[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.0.2-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Google Gemini](https://img.shields.io/badge/Google%20Gemini-2.5%20Flash-4285F4?logo=google&logoColor=white)](https://ai.google.dev/)
[![Security](https://img.shields.io/badge/Security-SSRF%20Shield%20%26%20CSP-10B981?logo=security&logoColor=white)](docs/security.md)
[![Tests](https://img.shields.io/badge/Tests-21%20Passed-success?logo=pytest&logoColor=white)](docs/testing.md)

An enterprise-grade, portfolio-ready web application that audits public website URLs, extracts on-page and technical SEO metrics, computes a deterministic 0–100 health score, and generates grounded, executive AI recommendations powered by Google Gemini.

Designed with clean service-oriented architecture, bank-grade SSRF defense, and a responsive SaaS dashboard built with vanilla web standards (HTML5, CSS3, Vanilla ES6 JavaScript).

---

## 🌟 Key Features

- 🛡️ **Enterprise Anti-SSRF Defense:** Blocks access to private IP ranges (RFC 1918), loopback (`127.0.0.1`, `::1`), and cloud metadata (`169.254.169.254`). Re-validates DNS and destination IPs on every redirect.
- 🎯 **Deterministic 0–100 SEO Score:** Transparent, rule-based scoring across 5 core categories with no arbitrary or simulated numbers.
- 🔍 **16 Comprehensive SEO Checks:** Inspects title tags, meta descriptions, H1/H2/H3 hierarchy, canonicalization, mobile viewport, charset, JSON-LD schemas, image alt coverage, internal/external links, and empty anchor text.
- 📖 **Readability Analysis:** Computes word count, character count, estimated reading time, and **Flesch Reading Ease** score via an algorithmic English syllable counter.
- 🤖 **Grounded Gemini AI Intelligence:** Communicates with Google Gemini 2.5 Flash to generate executive summaries, strengths, weaknesses, prioritized action items, and optimized copy suggestions. Explicitly forbidden from hallucinating traffic or rankings.
- 🔄 **Local Rule-Based Fallback:** If the Gemini API is offline or the API key is not configured, a built-in deterministic engine generates actionable recommendations so the app never fails.
- 🖥️ **Realistic SERP & Social Preview:** Simulates a live Google search result snippet and calculates character limits in real-time.
- 📑 **Export Capabilities:** One-click JSON export and a dedicated print stylesheet for clean PDF downloads.
- 🔒 **Security Best Practices:** Enforces Content Security Policy (CSP), X-Frame-Options, X-Content-Type-Options, rate limiting (Flask-Limiter), and XSS-safe DOM rendering.

---

## 📊 Deterministic Scoring Model

| Category | Max Score | Sub-Audits Included |
| :--- | :---: | :--- |
| **Metadata & SERP** | **25 pts** | Title presence (10), Title length 30–60 chars (5), Meta description presence (6), Description length 70–160 chars (4) |
| **Heading Structure** | **20 pts** | H1 presence (10), Exactly one H1 (5), Proper hierarchy & H2 subheadings (5) |
| **Technical SEO** | **25 pts** | HTTPS encryption (7), Mobile viewport (5), Charset declaration (3), Canonical tag (5), Structured Data / JSON-LD (3), Search indexability (2) |
| **Images & Media** | **15 pts** | Descriptive alt coverage percentage scaled across total images ($15 \times \frac{\text{images\_with\_alt}}{\text{total\_images}}$) |
| **Content & Links** | **15 pts** | Word count $\ge$ 300 words (5), Link architecture (4), Zero empty anchor tags (3), HTML language attribute (3) |
| **Total Score** | **100 pts** | **16 Independent Deterministic Checks** |

---

## 🏗️ Architecture & Project Structure

```text
AI-URL-Analyzer/
├── app.py                      # Flask Application factory, routing & security middleware
├── config.py                   # Environment & configuration classes
├── requirements.txt            # Curated production dependencies
├── .env                        # Local environment variables (DO NOT COMMIT)
├── .env.example                # Example environment configuration template
├── .gitignore                  # Git exclusion rules
│
├── services/
│   ├── __init__.py             # Services module initialization
│   ├── url_fetcher.py          # Secure HTTP client with anti-SSRF & redirect tracking
│   ├── seo_analyzer.py         # DOM parsing, readability & 0-100 deterministic scoring
│   ├── ai_service.py           # Grounded Google Gemini API & rule-based fallback
│   └── report_service.py       # Data sanitization & JSON export payload builder
│
├── templates/
│   └── index.html              # Modern, accessible semantic HTML5 dashboard
│
├── static/
│   ├── css/
│   │   └── style.css           # Design system, SVG gauge & print stylesheet
│   ├── js/
│   │   └── app.js              # DOM controller, filters, clipboard & export handlers
│   └── img/
│       └── lean-canvas.png     # Visual Lean Canvas business architecture
│
├── tests/
│   ├── __init__.py             # Test package initialization
│   ├── test_url_validation.py  # SSRF defense & URL parsing test suite
│   ├── test_seo_analyzer.py    # Scoring, DOM & readability test suite
│   └── test_api.py             # Route, rate limit & mock API test suite
│
└── docs/
    ├── architecture.md         # Comprehensive architecture specification
    ├── security.md             # Threat model, SSRF defense & headers guide
    ├── testing.md              # Test strategy & pytest execution guide
    └── project-report.md       # Full academic / internship project report
```

---

## 🚀 Getting Started

### 1. Prerequisites
- Python 3.10, 3.11, 3.12, or 3.14+
- Git

### 2. Clone and Setup
```bash
# Clone the repository
git clone https://github.com/your-username/AI-URL-Analyzer.git
cd AI-URL-Analyzer

# Create a virtual environment (recommended)
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```

Open `.env` and set your configuration:
```env
# Flask Application
FLASK_ENV=development
FLASK_DEBUG=false
SECRET_KEY=generate_a_random_secret_key

# Google Gemini API
# Get your free key at: https://aistudio.google.com/
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash

# Scraper Limits & Anti-SSRF
FETCH_TIMEOUT=20
MAX_RESPONSE_SIZE=2097152
MAX_REDIRECTS=3
MAX_URL_LENGTH=2048

# Security & Rate Limiting
RATE_LIMIT_PER_MINUTE=20
```

> **Note:** If `GEMINI_API_KEY` is not provided, the application runs automatically using its built-in deterministic fallback engine without crashing.

### 4. Run the Application
```bash
python app.py
```
Open your browser and navigate to:
```
http://127.0.0.1:5000
```

---

## 🧪 Running Automated Tests

The application features a comprehensive test suite with 21 unit and integration tests using `pytest`:

```bash
# Run the entire test suite
python -m pytest -v
```

All 21 tests execute in an isolated, offline environment using mocked responses, ensuring zero reliance on live network connections or API quota.

---

## 🛡️ Security Highlights

1. **SSRF Protection:** Validates target schemes (`http`/`https` only) and resolves DNS to inspect destination IPs. Blocks `127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.169.254` (cloud metadata), and IPv6 link-local/loopbacks.
2. **Redirect Interception:** Disables automatic redirects. Verifies each `Location` header and destination IP before following.
3. **Payload Capping:** Streams responses up to 2MB, immediately aborting if exceeded. Validates `Content-Type` to reject non-HTML binaries.
4. **XSS Defense:** Scraped webpage strings are inserted into the UI using `textContent` and safe DOM manipulation methods.
5. **Rate Limiting:** Enforces an in-memory token bucket rate limit of 20 requests/minute per client IP via `Flask-Limiter`.

---

## 📋 Lean Canvas Architecture

A complete Lean Canvas business model diagram is included with this project:
- **Image File:** [`static/img/lean-canvas.png`](static/img/lean-canvas.png)
- **High-Res Architecture View:** Documented in [`docs/project-report.md`](docs/project-report.md).

---

## 📄 Documentation Links

- [Architecture Specification](docs/architecture.md)
- [Security & SSRF Defense Guide](docs/security.md)
- [Testing Strategy & Test Suite](docs/testing.md)
- [Internship Project Report & Viva-Voce Guide](docs/project-report.md)

---

## ⚖️ License & Limitations

- **Scope:** Evaluates technical on-page and architectural factors accessible from public HTML.
- **Limitations:** Does not measure search engine rankings, domain authority, backlinks, organic search traffic, or real-user Core Web Vitals.
- **License:** MIT License. Free for educational and commercial use.
