# Application Security & SSRF Defense Specification

## 1. Threat Modeling & Attack Surface

The **AI URL Analyzer** accepts arbitrary user-supplied URLs and fetches remote content over HTTP/HTTPS. Without rigorous security controls, this architecture is vulnerable to:

1. **Server-Side Request Forgery (SSRF) [OWASP Top 10 - A10:2021]**:
   - Probing internal private services (`192.168.x.x`, `10.x.x.x`, `172.16.x.x`).
   - Querying cloud metadata endpoints (e.g., AWS/GCP/Azure instance metadata at `169.254.169.254` to steal IAM credentials or API keys).
   - Accessing local loopback services (`127.0.0.1`, `localhost`, `[::1]`).
2. **Denial of Service (DoS) via Giant Payloads or Slowloris**:
   - Downloading multi-gigabyte files, ISOs, or video streams.
   - Hanging socket connections on dead remote servers.
3. **Cross-Site Scripting (XSS)**:
   - Untrusted scraped HTML containing malicious `<script>` payloads reflected into the dashboard.
4. **API Key Leakage**:
   - Inadvertently exposing the Google Gemini API key to frontend clients or generated reports.

---

## 2. Multi-Layered SSRF Defense Architecture

### Layer 1: Scheme & Hostname Validation
- **Supported Schemes**: Only `http` and `https` are permitted. Schemes like `file://`, `ftp://`, `gopher://`, `javascript:`, and `data:` are immediately rejected with `URLValidationError`.
- **Credential Stripping**: URLs containing embedded user info (e.g. `https://admin:pass@host`) raise an immediate security violation.
- **Obvious Hostname Blacklist**: `localhost`, `metadata.google.internal`, `instance-data`, and `.localhost` TLDs are rejected prior to DNS lookup.

### Layer 2: DNS Resolution & IP Blocklist Verification
Every target hostname is resolved via `socket.getaddrinfo`. Every resolved IPv4 and IPv6 address is evaluated against RFC standards:

```python
# Blocked address categories
ip_obj.is_loopback    # 127.0.0.0/8, ::1
ip_obj.is_private     # 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16
ip_obj.is_link_local   # 169.254.0.0/16 (Cloud Metadata), fe80::/10
ip_obj.is_multicast    # 224.0.0.0/4, ff00::/8
ip_obj.is_reserved     # 240.0.0.0/4
# Plus Carrier-Grade NAT (100.64.0.0/10) & Test Networks (192.0.2.0/24, etc.)
```

### Layer 3: Manual Validated Redirect Following
Automatic redirect following (`allow_redirects=True`) is **strictly disabled**. Instead, each redirect is intercepted:
1. Destination URL is resolved via `urllib.parse.urljoin`.
2. Destination hostname is passed through complete DNS & IP validation.
3. Maximum redirect limit is enforced (`MAX_REDIRECTS=3`). Redirect loops or redirects to private IPs trigger an immediate block.

---

## 3. Resource Exhaustion & Payload Limits

| Defense Mechanism | Value | Implementation |
| :--- | :--- | :--- |
| **Max Response Size** | 2 MB (2,097,152 bytes) | Streamed reading via `response.iter_content(8192)`. Aborts immediately if exceeded. |
| **Connection Timeout** | 10 seconds | Tuple `(connect_timeout=10, read_timeout=20)` on requests session. |
| **Read Timeout** | 20 seconds | Aborts long-hanging connections. |
| **Content-Type Filter** | `text/html`, `application/xhtml+xml` | Non-HTML responses (PDFs, binaries, images) are rejected before downloading content. |
| **Max URL Length** | 2048 characters | Prevents regex buffer overflows. |
| **Rate Limiter** | 20 requests/minute/IP | In-memory token bucket powered by `Flask-Limiter`. |

---

## 4. Frontend XSS Defense & Safe DOM Rendering

All scraped content from target websites is treated as **untrusted data**:
- Scraped titles, descriptions, headings, and URLs are inserted into DOM elements **exclusively** using `element.textContent` or `document.createTextNode`.
- No raw scraped strings are injected via `innerHTML`.
- Suggested titles and descriptions are escaped and wrapped in sanitized `<pre>` or `<div>` containers.

---

## 5. HTTP Security Headers

The Flask application enforces the following HTTP security headers via `@app.after_request`:

```http
Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https:; connect-src 'self';
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=()
```

---

## 6. Secret Management

- `GEMINI_API_KEY` is loaded securely via `python-dotenv` and read strictly in backend memory.
- The key is **never** transmitted to the frontend JavaScript client.
- The `ReportService` explicitly strips API keys and credentials before compiling downloadable JSON reports.
- `.env` is excluded in `.gitignore` to prevent repository leaks.
