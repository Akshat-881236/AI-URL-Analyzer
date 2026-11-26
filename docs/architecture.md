# Architecture & Design Specification

## 1. System Overview

**AI URL Analyzer** is an enterprise-grade website SEO audit engine designed with a decoupled, service-oriented architecture using Python, Flask, BeautifulSoup, and Google Gemini AI.

The application follows strict clean-code principles, ensuring a separation of concerns across:
1. **Security & Ingress Layer**: Validates URLs, verifies IP spaces against SSRF attacks, and enforces rate limits.
2. **Network Fetcher Layer (`SafeURLFetcher`)**: Conducts streamed HTTP transactions with size caps, response timing, and validated redirect chains.
3. **Audit & Analysis Engine (`SEOAnalyzer`)**: Parses DOM elements and calculates deterministic 0–100 scores across 5 distinct categories.
4. **AI Intelligence Engine (`AIService`)**: Communicates with the Google Gemini API using condensed, grounded context without hallucinations.
5. **Presentation & Reporting Layer (`ReportService` & Frontend)**: Delivers a responsive dashboard with safe DOM rendering, JSON downloads, and print-ready stylesheets.

---

## 2. Component Diagram

```
[ User Browser ]
       │
       ▼ (HTTP POST /analyze)
[ Flask App (app.py) ] ── (Flask-Limiter / Memory Storage)
       │
       ├─► [ services.url_fetcher.SafeURLFetcher ]
       │         │
       │         ├─► [ validate_url & DNS Resolution ]
       │         │        └─► [ Block Loopback, Private, Metadata (169.254.169.254) ]
       │         │
       │         └─► [ HTTP Stream Fetch (Max 2MB, Max 3 Redirects) ]
       │                  └─► [ Target Website HTML & robots.txt ]
       │
       ├─► [ services.seo_analyzer.SEOAnalyzer ]
       │         │
       │         ├─► [ BeautifulSoup DOM Parser ]
       │         ├─► [ 16 Deterministic Checks (0-100 Score) ]
       │         └─► [ Flesch Reading Ease & Syllable Counter ]
       │
       ├─► [ services.ai_service.AIService ]
       │         │
       │         ├─► [ Condensed Context Builder (No Raw HTML) ]
       │         ├─► [ Google Gemini 2.5 Flash API (Structured JSON) ]
       │         └─► [ Deterministic Fallback Engine if Offline ]
       │
       └─► [ services.report_service.ReportService ]
                 │
                 └─► [ Clean Sanitized JSON & Audit Schema ]
```

---

## 3. Data Flow & Request Lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor User as User Browser
    participant Flask as Flask Server (app.py)
    participant Fetcher as SafeURLFetcher
    participant Target as External Target Webpage
    participant Analyzer as SEOAnalyzer
    participant Gemini as Google Gemini AI
    participant Report as ReportService

    User->>Flask: POST /analyze { "url": "https://example.com" }
    Flask->>Flask: Rate Limit Check (Flask-Limiter)
    Flask->>Fetcher: fetch("https://example.com")
    
    Fetcher->>Fetcher: validate_url(url)
    Fetcher->>Fetcher: DNS Resolve & Check Private/SSRF IPs
    
    alt IP is Private/Loopback/Metadata
        Fetcher-->>Flask: Raise SSRFError (403)
        Flask-->>User: 403 Forbidden ("Access blocked to restricted IP")
    else IP is Public & Valid
        Fetcher->>Target: GET / (stream=True, allow_redirects=False)
        Target-->>Fetcher: 200 OK (HTML bytes)
        Fetcher-->>Flask: fetch_result dictionary
    end

    Flask->>Analyzer: SEOAnalyzer(fetch_result).analyze()
    Analyzer->>Analyzer: Extract Metadata, Headings, Technical, Images, Content
    Analyzer->>Analyzer: Compute 16 Deterministic Checks & 0-100 Score
    Analyzer-->>Flask: audit_result

    Flask->>Gemini: AIService.generate_recommendations(audit_result)
    alt Gemini API Available
        Gemini-->>Flask: Grounded JSON Recommendations
    else Gemini Offline or Key Absent
        Flask->>Flask: Run Local Rule-Based Fallback Generator
    end

    Flask->>Report: Merge audit & AI recommendations
    Flask-->>User: 200 OK (Full Structured Audit JSON)
    User->>User: Render Dashboard safely via textContent
```

---

## 4. Deterministic Scoring Model

The overall SEO score is calculated deterministically on a **0 to 100 point scale** divided into 5 core categories:

| Category | Maximum Points | Sub-Audits Included |
| :--- | :---: | :--- |
| **Metadata & SERP** | **25 pts** | • Title Presence (10 pts)<br>• Title Length 30–60 chars (5 pts)<br>• Meta Description Presence (6 pts)<br>• Description Length 70–160 chars (4 pts) |
| **Heading Structure** | **20 pts** | • H1 Presence (10 pts)<br>• Exactly One H1 (5 pts)<br>• Heading Hierarchy & H2 Subheadings (5 pts) |
| **Technical SEO** | **25 pts** | • HTTPS Encryption (7 pts)<br>• Mobile Viewport Tag (5 pts)<br>• Charset Declaration (3 pts)<br>• Canonical Tag (5 pts)<br>• Structured Data / JSON-LD (3 pts)<br>• Search Indexability Directives (2 pts) |
| **Images & Media** | **15 pts** | • Image Alt Coverage Percentage ($15 \times \frac{\text{images\_with\_alt}}{\text{total\_images}}$) |
| **Content & Links** | **15 pts** | • Word Count $\ge$ 300 (5 pts)<br>• Link Architecture (4 pts)<br>• Zero Empty Anchor Links (3 pts)<br>• HTML Language Attribute (3 pts) |
| **Total** | **100 pts** | **16 Deterministic Checks** |

### Grading Scale:
- **90 – 100**: A+ (Exceptional SEO Health)
- **80 – 89**: A (Excellent, Production Ready)
- **65 – 79**: B (Good, Minor Optimizations Needed)
- **50 – 64**: C (Needs Work, Multiple Warnings)
- **0 – 49**: F (Critical Structural Errors)

---

## 5. Decoupling & Directory Layout

```text
AI-URL-Analyzer/
├── app.py                      # Flask Application factory & routing
├── config.py                   # Environment & configuration profiles
├── requirements.txt            # Curated dependencies
├── .env                        # Local secret configurations
├── .env.example                # Example configuration template
├── .gitignore                  # Git exclusion rules
│
├── services/
│   ├── __init__.py             # Services module
│   ├── url_fetcher.py          # Anti-SSRF client & redirect tracker
│   ├── seo_analyzer.py         # Parsing, scoring & readability
│   ├── ai_service.py           # Grounded Gemini AI integration
│   └── report_service.py       # Data sanitization & export builder
│
├── templates/
│   └── index.html              # Modern, accessible semantic HTML5 dashboard
│
├── static/
│   ├── css/
│   │   └── style.css           # Design system, SVG gauge & print CSS
│   └── js/
│       └── app.js              # DOM controller, filters & JSON export
│
├── tests/
│   ├── __init__.py             # Test package
│   ├── test_url_validation.py  # SSRF & URL validation test suite
│   ├── test_seo_analyzer.py    # Scoring, DOM & readability test suite
│   └── test_api.py             # Route, rate limit & mock API test suite
│
└── docs/
    ├── architecture.md         # Architecture specification (this file)
    ├── security.md             # Threat modeling & SSRF defense guide
    ├── testing.md              # Automated testing overview
    └── project-report.md       # Comprehensive academic/internship project report
```
