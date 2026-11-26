# Testing Strategy & Automated Test Suite

## 1. Testing Philosophy

The test suite for **AI URL Analyzer** is designed around three core principles:
1. **Deterministic & Isolated Execution**: Tests must run fast and reliably in any environment without making live external HTTP calls or spending Gemini API quota.
2. **Comprehensive Security Boundaries**: Rigorous testing of edge cases, malicious schemes, private IP spaces, and SSRF attacks.
3. **High Code Coverage**: Covering URL parsing, HTML DOM extraction, readability calculation, score computation, API routes, and rate limiting.

---

## 2. Test Suite Breakdown

### 2.1 URL Validation & SSRF Suite (`tests/test_url_validation.py`)
- `test_valid_public_urls`: Verifies valid HTTP/HTTPS URLs and auto-prepending `https://`.
- `test_invalid_scheme_rejection`: Validates rejection of `ftp://`, `file:///`, `javascript:`, `data:`, `gopher://`.
- `test_url_credentials_blocked`: Rejects embedded usernames and passwords.
- `test_loopback_and_localhost_blocked`: Checks blocking of `localhost`, `127.0.0.1`, `[::1]`.
- `test_private_ip_blocking`: Tests RFC 1918 private subnets (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`).
- `test_cloud_metadata_blocked`: Tests link-local addresses (`169.254.169.254`).
- `test_ip_address_validator`: Unit tests `validate_ip_address` helper against standard and IPv6 addresses.
- `test_url_max_length_limit`: Ensures URLs longer than 2048 characters are rejected.

### 2.2 SEO Analysis & Scoring Suite (`tests/test_seo_analyzer.py`)
- `test_perfect_seo_audit`: Feeds valid HTML with optimal metadata, H1/H2 headings, JSON-LD, and image alts; asserts score $\ge 85$ and 0 failed checks.
- `test_flawed_seo_audit`: Feeds HTML missing title, meta, viewport, canonical, with multiple H1s, missing alts, and empty anchor text; asserts score $< 50$ and multiple failures.
- `test_flesch_reading_ease`: Validates Flesch Reading Ease score, sentence counting, and reading level assignment.
- `test_syllable_counter`: Checks syllable calculation heuristics on English words.
- `test_deterministic_score_bounds`: Verifies scores remain strictly within $0 \le \text{score} \le 100$.

### 2.3 Flask API & Route Integration Suite (`tests/test_api.py`)
- `test_health_endpoint`: Verifies `/health` returns status 200 and healthy JSON schema.
- `test_home_page_renders`: Confirms `/` renders HTML dashboard.
- `test_security_headers_present`: Verifies CSP, X-Content-Type-Options, X-Frame-Options, and Referrer-Policy headers.
- `test_analyze_missing_url`: Asserts 400 Bad Request on empty URL.
- `test_analyze_ssrf_blocked`: Asserts 403 Forbidden with `SSRFError` on loopback requests.
- `test_analyze_successful_mocked`: Tests the full `/analyze` pipeline with mocked `SafeURLFetcher.fetch`.
- `test_ai_service_fallback`: Confirms deterministic recommendations when Gemini API is unconfigured.
- `test_export_json_endpoint`: Confirms `/api/export/json` generates downloadable attachments.

---

## 3. Running the Tests

To execute the test suite, run:

```bash
# Run all tests with verbose output
python -m pytest -v

# Run tests with short traceback on failure
python -m pytest -q

# Run specific test file
python -m pytest tests/test_url_validation.py -v
```

### Expected Output
```text
============================= test session starts =============================
platform win32 -- Python 3.14.0, pytest-9.1.1, pluggy-1.5.0
collected 21 items

tests/test_api.py::test_health_endpoint PASSED                           [  4%]
tests/test_api.py::test_home_page_renders PASSED                         [  9%]
tests/test_api.py::test_security_headers_present PASSED                  [ 14%]
tests/test_api.py::test_analyze_missing_url PASSED                       [ 19%]
tests/test_api.py::test_analyze_ssrf_blocked PASSED                      [ 23%]
tests/test_api.py::test_analyze_successful_mocked PASSED                 [ 28%]
tests/test_api.py::test_ai_service_fallback PASSED                       [ 33%]
tests/test_api.py::test_export_json_endpoint PASSED                      [ 38%]
tests/test_seo_analyzer.py::test_perfect_seo_audit PASSED                [ 42%]
tests/test_seo_analyzer.py::test_flawed_seo_audit PASSED                 [ 47%]
tests/test_seo_analyzer.py::test_flesch_reading_ease PASSED              [ 52%]
tests/test_seo_analyzer.py::test_syllable_counter PASSED                 [ 57%]
tests/test_seo_analyzer.py::test_deterministic_score_bounds PASSED       [ 61%]
tests/test_url_validation.py::test_valid_public_urls PASSED              [ 66%]
tests/test_url_validation.py::test_invalid_scheme_rejection PASSED       [ 71%]
tests/test_url_validation.py::test_url_credentials_blocked PASSED        [ 76%]
tests/test_url_validation.py::test_loopback_and_localhost_blocked PASSED [ 80%]
tests/test_url_validation.py::test_private_ip_blocking PASSED            [ 85%]
tests/test_url_validation.py::test_cloud_metadata_blocked PASSED         [ 90%]
tests/test_url_validation.py::test_ip_address_validator PASSED           [ 95%]
tests/test_url_validation.py::test_url_max_length_limit PASSED           [100%]

============================= 21 passed in 4.06s ==============================
```
