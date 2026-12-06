import json
from unittest.mock import patch
import pytest
from app import create_app
from config import TestingConfig
from services.ai_service import AIService
from services.report_service import ReportService
from services.url_fetcher import SSRFError, URLValidationError


@pytest.fixture
def client():
    app = create_app(TestingConfig)
    with app.test_client() as test_client:
        yield test_client


def test_health_endpoint(client):
    """Test health check route."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "healthy"
    assert data["service"] == "AI-URL-Analyzer"


def test_home_page_renders(client):
    """Test dashboard homepage rendering."""
    response = client.get("/")
    assert response.status_code == 200
    assert b"AI URL Analyzer" in response.data
    assert b"Audit Website" in response.data


def test_security_headers_present(client):
    """Ensure essential security headers are delivered on responses."""
    response = client.get("/")
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "DENY"
    assert response.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "Content-Security-Policy" in response.headers


def test_analyze_missing_url(client):
    """Test validation error when URL is missing from request."""
    response = client.post("/analyze", json={})
    assert response.status_code == 400
    data = response.get_json()
    assert "error" in data
    assert data["error_type"] == "MissingURL"


def test_analyze_ssrf_blocked(client):
    """Ensure private IPs trigger 403 Forbidden with SSRF error type."""
    response = client.post("/analyze", json={"url": "http://127.0.0.1:8000"})
    assert response.status_code == 403
    data = response.get_json()
    assert data["error_type"] == "SSRFError"


@patch("app.AIService.generate_recommendations")
@patch("app.SafeURLFetcher.fetch")
def test_analyze_successful_mocked(mock_fetch, mock_ai, client):
    """Test successful audit pipeline with mocked HTML fetch and AI service."""
    mock_ai.return_value = {
        "website_summary": "Test Summary",
        "seo_strengths": ["Strengths"],
        "seo_weaknesses": ["Weaknesses"],
        "prioritized_recommendations": [],
        "quick_fixes": [],
        "long_term_improvements": [],
        "suggested_title_tag": "Suggested Title",
        "suggested_meta_description": "Suggested Desc",
        "suggested_h1": "Suggested H1",
        "is_ai_generated": True
    }
    mock_fetch.return_value = {
        "submitted_url": "https://example.com",
        "final_url": "https://example.com/",
        "status_code": 200,
        "response_time_ms": 140.2,
        "content_type": "text/html; charset=UTF-8",
        "html_content": """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Example Domain - Official Production Verification Page</title>
  <meta name="description" content="This domain is for use in illustrative examples in documents. You may use this domain in literature without prior coordination.">
  <link rel="canonical" href="https://example.com/">
</head>
<body>
  <h1>Example Domain</h1>
  <h2>Overview & Information</h2>
  <p>This domain is established to be used for illustrative examples in documents. You may use this domain in examples without prior coordination or asking for permission.</p>
  <img src="https://example.com/logo.png" alt="Example Logo">
  <a href="https://www.iana.org/domains/example">More information...</a>
</body>
</html>""",
        "content_length": 800,
        "headers": {"Content-Type": "text/html"},
        "redirect_chain": [],
        "is_https": True,
        "sitemaps": []
    }

    response = client.post("/analyze", json={"url": "https://example.com"})
    assert response.status_code == 200

    data = response.get_json()
    assert "summary" in data
    assert "metadata" in data
    assert "headings" in data
    assert "technical" in data
    assert "category_scores" in data
    assert "ai_recommendations" in data
    assert "checks" in data

    assert data["summary"]["overall_score"] > 70
    assert data["metadata"]["title_length"] > 30


def test_ai_service_fallback():
    """Ensure AI service generates grounded rule-based recommendations when key is absent."""
    ai = AIService(api_key="")
    sample_audit = {
        "summary": {"final_url": "https://example.com", "is_https": True, "overall_score": 80},
        "metadata": {"title": "Test Title", "description": ""},
        "headings": {"h1_list": ["Main Heading"]},
        "images": {"missing_alt_count": 0},
        "content_and_links": {"word_count": 400},
        "checks": []
    }
    recs = ai.generate_recommendations(sample_audit)
    assert recs["is_ai_generated"] is False
    assert len(recs["seo_strengths"]) > 0
    assert len(recs["prioritized_recommendations"]) > 0
    assert "suggested_title_tag" in recs


def test_export_json_endpoint(client):
    """Test exporting structured audit as downloadable JSON."""
    mock_audit = {
        "summary": {
            "final_url": "https://example.com/test",
            "overall_score": 88
        },
        "metadata": {"title": "Test"},
        "headings": {"h1_count": 1, "h1_list": ["Title"]},
        "technical": {"has_mobile_viewport": True},
        "images": {"total_images": 1, "missing_alt_count": 0},
        "content_and_links": {"word_count": 350},
        "category_scores": {},
        "checks": [],
        "ai_recommendations": {}
    }

    response = client.post("/api/export/json", json=mock_audit)
    assert response.status_code == 200
    assert response.headers.get("Content-Type") == "application/json"
    assert "attachment" in response.headers.get("Content-Disposition", "")
    exported = response.get_json()
    assert "report_metadata" in exported
    assert exported["report_metadata"]["version"] == ReportService.VERSION


def test_favicon_routes(client):
    """Test that favicon.ico and favicon.png are properly served with 200 OK."""
    res_ico = client.get("/favicon.ico")
    assert res_ico.status_code == 200
    assert "image" in res_ico.headers.get("Content-Type", "")

    res_png = client.get("/favicon.png")
    assert res_png.status_code == 200
    assert "image" in res_png.headers.get("Content-Type", "")


def test_environment_telemetry_endpoint(client):
    """Test /api/environment returns valid client and server telemetry."""
    response = client.get("/api/environment", headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"})
    assert response.status_code == 200
    data = response.get_json()
    assert "client" in data
    assert "server" in data
    assert data["client"]["browser_name"] == "Google Chrome"
    assert data["client"]["os_name"] == "Windows"
    assert "python_version" in data["server"]


def test_analyze_includes_runtime_and_overview(client):
    """Test that audit returns runtime_rendering, environment, and detailed overview."""
    mock_html = """<!DOCTYPE html>
    <html lang="en">
    <head>
      <title>Full-Stack Next.js Demo Page</title>
      <meta name="description" content="A demonstration page built with Next.js 14 server components.">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"title":"Test"}},"page":"/","buildId":"abc123"}</script>
    </head>
    <body>
      <div id="__next">
        <h1>Next.js SEO Powerhouse</h1>
        <p>This is a full-stack website with server-side pre-rendered content and client-side hydration capabilities.</p>
        <a href="https://example.com/about">About Us</a>
      </div>
    </body>
    </html>"""

    with patch("services.url_fetcher.SafeURLFetcher.fetch") as mock_fetch:
        mock_fetch.return_value = {
            "html_content": mock_html,
            "final_url": "https://example.com",
            "submitted_url": "https://example.com",
            "status_code": 200,
            "is_https": True,
            "response_time_ms": 110.0,
            "redirect_chain": []
        }

        response = client.post("/analyze", json={"url": "https://example.com", "crawl_mode": "standard"})
        assert response.status_code == 200
        data = response.get_json()

        assert "runtime_rendering" in data
        assert data["runtime_rendering"]["framework"] == "Next.js (React Full-Stack)"
        assert data["runtime_rendering"]["hydration_payload_detected"] is True

        assert "environment" in data
        assert "ai_recommendations" in data
        assert "detailed_page_overview" in data["ai_recommendations"]
        assert "rendering_and_architecture_verdict" in data["ai_recommendations"]
        assert "unified_health_score" in data
        assert "source_code_analysis" in data
        assert "structured_data" in data


def test_audit_history_endpoint(client):
    """Test /api/audit/history retrieves stored records."""
    response = client.get("/api/audit/history")
    assert response.status_code == 200
    data = response.get_json()
    assert "sessions" in data
    assert isinstance(data["sessions"], list)


def test_export_source_zip_endpoint(client):
    """Test /api/export/source-zip downloads valid zip archive."""
    response = client.post("/api/export/source-zip", json={
        "url": "https://example.com",
        "html_content": "<!DOCTYPE html><html><head><title>Test</title></head><body><h1>Hello</h1></body></html>"
    })
    assert response.status_code == 200
    assert response.headers["Content-Type"] == "application/zip"
    assert "source-bundle-" in response.headers["Content-Disposition"]


def test_agent_forms_endpoint(client):
    """Test /api/agent/forms discovers forms with Mode A."""
    with patch("services.url_fetcher.SafeURLFetcher.fetch") as mock_fetch:
        mock_fetch.return_value = {
            "html_content": '<form id="search" action="/find" method="GET"><input name="q"></form>',
            "final_url": "https://example.com",
            "submitted_url": "https://example.com",
            "status_code": 200,
            "is_https": True,
            "response_time_ms": 100.0,
            "redirect_chain": []
        }
        response = client.post("/api/agent/forms", json={"url": "https://example.com", "mode": "Mode A"})
        assert response.status_code == 200
        data = response.get_json()
        assert data["forms_count"] == 1
        assert data["mode"] == "Mode A"


def test_session_token_generation(client):
    """Test generating action_id and token_id for real URL routing."""
    response = client.post("/api/session/generate-token", json={"url": "https://example.com/blog"})
    assert response.status_code == 200
    data = response.get_json()
    assert "action_id" in data
    assert "token_id" in data
    assert "session_slug" in data
    assert data["action_id"].startswith("act_")
    assert data["token_id"].startswith("tok_")
    assert "/analyzing/" in data["analyzing_path"]
    assert "/reports/" in data["reports_path"]


def test_session_token_anti_embed_protection(client):
    """Test that embedded requests in an iframe are strictly blocked from generating tokens."""
    # Sec-Fetch-Dest: iframe
    response = client.post(
        "/api/session/generate-token",
        json={"url": "https://example.com"},
        headers={"Sec-Fetch-Dest": "iframe"}
    )
    assert response.status_code == 403
    data = response.get_json()
    assert "error" in data
    assert data["error_type"] == "EmbeddedIframeProhibited"


def test_dynamic_routes_analyzing_and_reports(client):
    """Test real single page dynamic routes /analyzing/... and /reports/... with authorization."""
    # 1. Forged / Random manual URL must be rejected with 403 and invalid_key_error
    forged_slug = "w342v5-https://dpgnotes.web.app/-j8d456"
    res_forged = client.get(f"/analyzing/{forged_slug}")
    assert res_forged.status_code == 403
    html_forged = res_forged.get_data(as_text=True)
    assert "Invalid Authorization Key" in html_forged
    assert "Redirecting to homepage" in html_forged

    # 2. Authentic generated session slug must pass with 200
    gen_res = client.post("/api/session/generate-token", json={"url": "https://example.com"})
    assert gen_res.status_code == 200
    valid_slug = gen_res.get_json()["session_slug"]

    res_analyzing = client.get(f"/analyzing/{valid_slug}")
    assert res_analyzing.status_code == 200
    html_a = res_analyzing.get_data(as_text=True)
    assert "Auditing" in html_a or "example.com" in html_a

    # 3. Reports route
    res_reports = client.get(f"/reports/{valid_slug}")
    assert res_reports.status_code == 200
    html_r = res_reports.get_data(as_text=True)
    assert "SEO Audit Report" in html_r or "example.com" in html_r

    # 4. Token validation API endpoint
    val_res = client.post("/api/session/validate-token", json={"session_slug": valid_slug})
    assert val_res.status_code == 200
    assert val_res.get_json()["valid"] is True

    val_res_bad = client.post("/api/session/validate-token", json={"session_slug": forged_slug})
    assert val_res_bad.status_code == 403
    assert val_res_bad.get_json()["valid"] is False


def test_gsc_robots_and_sitemap(client):
    """Test Google Search Console sitemap and robots.txt endpoints."""
    # Robots.txt
    res_robots = client.get("/robots.txt")
    assert res_robots.status_code == 200
    assert "Sitemap:" in res_robots.get_data(as_text=True)

    # Sitemap.xml
    res_sitemap = client.get("/sitemap.xml")
    assert res_sitemap.status_code == 200
    assert "http://www.sitemaps.org/schemas/sitemap/0.9" in res_sitemap.get_data(as_text=True)


def test_favicon_endpoints(client):
    """Test favicon.ico and favicon.png routes."""
    res_ico = client.get("/favicon.ico")
    assert res_ico.status_code == 200
    res_png = client.get("/favicon.png")
    assert res_png.status_code == 200


def test_dom_hides_system_information(client):
    """Ensure internal server versions, hashes, and model IDs are not exposed in HTML DOM."""
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    for sensitive in ["Python 3.14", "Flask 3.1", "Vercel Serverless", "RFC 1918", "gemini-flash-lite-latest", "Merkle DOM Root Hash", "Client &amp; Server Runtime Environment Telemetry"]:
        assert sensitive not in html


@patch("app.LiveSnapshotEngine.can_use_playwright", return_value=False)
@patch("app.validate_url", return_value="https://example.com")
@patch("app.SafeURLFetcher.fetch")
def test_live_audit_15_snapshots_endpoint(mock_fetch, mock_validate, mock_pw, client):
    """Ensure /api/live-audit/snapshots and /api/live-audit/start return 15 snapshots cleanly without 500 error."""
    mock_fetch.return_value = {
        "final_url": "https://example.com",
        "html_content": "<html><head><title>Example Live Page</title></head><body><h1>Hello</h1><p>Test content paragraph.</p></body></html>",
        "status_code": 200,
    }

    res = client.post("/api/live-audit/snapshots", json={"url": "https://example.com"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["expected_snapshots"] == 15
    assert data["interval_seconds"] == 5.0
    assert data["audit_duration_seconds"] == 75
    assert data["captured_snapshots_count"] == 15
    assert len(data["snapshots"]) == 15
    assert data["snapshots"][0]["elapsed_seconds"] == 5.0
    assert data["snapshots"][-1]["elapsed_seconds"] == 75.0
    assert data["snapshots"][-1]["screenshot_b64"].startswith("data:image/jpeg;base64,")

    start_res = client.post("/api/live-audit/start", json={"url": "https://example.com"})
    assert start_res.status_code == 200
    start_data = start_res.get_json()
    assert start_data["status"] == "completed"
    assert len(start_data["snapshots"]) == 15

    # Verify strict 5s-interval one-by-one Virtual Web Loader streaming up to 75s
    stream_res = client.post("/api/live-audit/start", json={"url": "https://example.com", "stream_steps": True})
    assert stream_res.status_code == 200
    stream_data = stream_res.get_json()
    assert stream_data["status"] == "streaming_steps"
    assert len(stream_data["snapshots"]) == 1
    assert stream_data["snapshots"][0]["elapsed_seconds"] == 5.0

    step_15 = client.post("/api/live-audit/step", json={
        "session_id": stream_data["session_id"],
        "url": "https://example.com",
        "step": 15,
    })
    assert step_15.status_code == 200
    s15 = step_15.get_json()
    assert s15["status"] == "completed"
    assert s15["observation_seconds"] == 75
    assert s15["snapshot"]["elapsed_seconds"] == 75.0
    assert s15["snapshot"]["screenshot_b64"].startswith("data:image/jpeg;base64,")


def test_history_route_and_header_button(client):
    """Ensure /history sets auto_open_history and header contains btnNavHistory."""
    res = client.get("/history")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "window.__AUTO_OPEN_HISTORY__ = true;" in html
    assert 'id="btnNavHistory"' in html


def test_info_and_policy_pages(client):
    """Verify User Manual, Privacy, Terms, Cookies Policy, and Code of Conduct render cleanly without technical leaks."""
    paths = [
        ("/user-manual", "User Manual"),
        ("/privacy", "Privacy Policy"),
        ("/terms", "Terms of Use"),
        ("/cookies-policy", "Cookies"),
        ("/code-of-conduct", "Code of Conduct"),
    ]
    forbidden_terms = [
        "Flask", "Python", "Vercel", "IndexedDB", "Playwright",
        "SSRF", "HMAC", "SHA-256", "gemini", "PostgreSQL", "SQLite"
    ]
    for path, expected_text in paths:
        res = client.get(path)
        assert res.status_code == 200, f"Failed route {path}"
        html = res.get_data(as_text=True)
        assert expected_text in html
        assert "skip-to-content" in html
        body_html = html.split("<body>", 1)[1]
        for term in forbidden_terms:
            assert term.lower() not in body_html.lower(), f"Internal term {term} leaked on {path}"


def test_dedicated_http_error_pages(client):
    """Verify dedicated HTML error pages for 404 and malformed /reports/ links."""
    # Browser 404 renders dedicated error.html
    res_404 = client.get("/this-route-does-not-exist", headers={"Accept": "text/html"})
    assert res_404.status_code == 404
    html_404 = res_404.get_data(as_text=True)
    assert "We Could Not Find That Page" in html_404
    assert "404" in html_404

    # API 404 keeps JSON
    api_404 = client.get("/api/nonexistent")
    assert api_404.status_code == 404
    assert api_404.get_json()["error_type"] == "NotFound"

    # Malformed /reports/ renders Audit History Not Found 5s redirect screen
    res_bad_rep = client.get("/reports/invalid-report-slug")
    assert res_bad_rep.status_code == 404
    assert "Audit History Not Found" in res_bad_rep.get_data(as_text=True)

    # Error handlers registered for 401, 403, 500, 503
    from flask import abort
    app_inst = client.application
    for code, expected in [(401, "Authorization Required"), (403, "Restricted"), (500, "Something Went Wrong"), (503, "Temporarily Busy")]:
        with app_inst.test_request_context("/error-preview", headers={"Accept": "text/html"}):
            resp, status = app_inst.error_handler_spec[None][code][next(iter(app_inst.error_handler_spec[None][code]))](None)
            assert status == code
            assert expected in resp


@patch("app.AIService.generate_recommendations", return_value={"seo_strengths": [], "seo_weaknesses": [], "prioritized_recommendations": [], "quick_fixes": [], "long_term_improvements": [], "detailed_page_overview": {}, "is_ai_generated": False})
@patch("app.SafeURLFetcher.fetch")
def test_one_time_token_consumption_and_expiry_ui(mock_fetch, mock_ai, client):
    """Action and token pairs must execute at most one audit and show Action Token Expired on replay."""
    mock_fetch.return_value = {
        "submitted_url": "https://example.com",
        "final_url": "https://example.com/",
        "status_code": 200,
        "response_time_ms": 95.0,
        "content_type": "text/html",
        "html_content": "<html><head><title>Token Test Page</title></head><body><h1>Hello</h1></body></html>",
        "is_https": True,
        "redirect_chain": [],
        "sitemaps": [],
    }
    tok_res = client.post("/api/session/generate-token", json={"url": "https://example.com"})
    assert tok_res.status_code == 200
    tok = tok_res.get_json()

    # First execution succeeds
    first = client.post("/analyze", json={
        "url": "https://example.com",
        "action_id": tok["action_id"],
        "token_id": tok["token_id"],
    })
    assert first.status_code == 200

    # Replay of same action_id/token_id on /analyze is blocked
    replay = client.post("/analyze", json={
        "url": "https://example.com",
        "action_id": tok["action_id"],
        "token_id": tok["token_id"],
    })
    assert replay.status_code == 403
    assert replay.get_json()["error_type"] == "TokenExpiredOrUsed"

    # Revisiting /analyzing/<slug> renders Action Token Expired notice
    revisit = client.get(f"/analyzing/{tok['session_slug']}")
    assert revisit.status_code == 403
    assert b"Action Token Expired" in revisit.data


def test_freemium_guest_quotas_and_dpgnotes_config(client):
    """Verify Freemium guest quotas (3 Quick/mo, 1 Full/mo, 5 Live/mo & 1 Live/day) and config endpoint."""
    from services.dpgnotes_bridge import _GUEST_USAGE_STORE, check_guest_quota
    _GUEST_USAGE_STORE.clear()

    cfg = client.get("/api/dpgnotes/config")
    assert cfg.status_code == 200
    cfg_data = cfg.get_json()
    assert cfg_data["plans"]["go"]["coinCost"] == 79200
    assert cfg_data["plans"]["pro"]["coinCost"] == 159200
    assert cfg_data["plans"]["plus"]["coinCost"] == 319200

    visitor = "ip:test_quota_visitor"
    # 3 Quick checks allowed, 4th blocked
    for _ in range(3):
        ok, _, _ = check_guest_quota(visitor, "quick", consume=True)
        assert ok is True
    ok, _, _ = check_guest_quota(visitor, "quick", consume=True)
    assert ok is False

    # 1 Full site review allowed, 2nd blocked
    ok, _, _ = check_guest_quota(visitor, "deep", consume=True)
    assert ok is True
    ok, _, _ = check_guest_quota(visitor, "deep", consume=True)
    assert ok is False

    # 1 Live Preview per day cap
    ok, _, _ = check_guest_quota(visitor, "live", consume=True)
    assert ok is True
    ok, reason, _ = check_guest_quota(visitor, "live", consume=True)
    assert ok is False
    assert "Daily Live Preview" in reason


def test_responsive_header_buttons_and_modals_present(client):
    """Verify icon-nav buttons, DPGNotes account strip, coins pill, and modals exist cleanly."""
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    for marker in [
        'id="btnDpgAuth"',
        'id="navDpgCoinsPill"',
        'id="dpgAccountStrip"',
        'id="dpgStripCoins"',
        'id="btnQuotaPlan"',
        'id="btnNavHistory"',
        'id="btnScrollAudit"',
        'class="btn-text-nav"',
        'id="dpgAuthModal"',
        'id="planUpgradeModal"',
    ]:
        assert marker in html
    assert "Sign In with DPGNotes (Single Sign-On)" not in html


@patch("services.dpgnotes_bridge.requests.post")
@patch("services.dpgnotes_bridge.requests.request")
def test_dpgnotes_login_and_sso_fallback_when_render_404(mock_req, mock_post, client):
    """If Render returns 404, bridge seamlessly verifies Firebase Auth & exposes DPGCoins cleanly."""
    mock_render_404 = type("Resp", (), {"status_code": 404, "json": lambda self: {"error": "Endpoint not found"}, "text": "404"})()
    mock_req.return_value = mock_render_404

    mock_fb_ok = type("Resp", (), {
        "ok": True,
        "status_code": 200,
        "text": "{}",
        "json": lambda self: {
            "users": [{"localId": "uid_test_123", "email": "akshatpsd2005@gmail.com", "displayName": "Akshat"}]
        }
    })()
    mock_post.return_value = mock_fb_ok

    with patch("services.dpgnotes_bridge._fs_get_doc", return_value=(200, {"name": "Akshat Prasad", "email": "akshatpsd2005@gmail.com", "dpgCoins": 21489})), \
         patch("services.dpgnotes_bridge._fs_query_audits", return_value=[]):
        res = client.post("/api/dpgnotes/proxy/api/url-analyzer/auth/sso-exchange", json={"idToken": "fake_fb_token"})
        assert res.status_code == 200
        body = res.get_json()
        assert body["success"] is True
        assert body["user"]["name"] == "Akshat Prasad"
        assert body["user"]["dpgCoins"] == 21489
        assert body["token"].startswith("ua2.")


def test_strict_cookie_quota_enforcement_and_live_step_guard(client):
    """Verify HMAC-signed quota cookie survives server memory clears and /step enforces live_token."""
    from services.dpgnotes_bridge import _GUEST_USAGE_STORE, _ist_keys, check_guest_quota, decode_quota_cookie, sign_quota_cookie

    _GUEST_USAGE_STORE.clear()
    day_k, mon_k = _ist_keys()
    cookie_val = sign_quota_cookie({
        "guest": {
            "daily": {day_k: {"quick": 3, "deep": 1, "live": 1}},
            "monthly": {mon_k: {"quick": 3, "deep": 1, "live": 1}},
        }
    })
    decoded = decode_quota_cookie(cookie_val)
    assert decoded["guest"]["monthly"][mon_k]["quick"] == 3

    # Even with cleared in-memory store, cookie state strictly blocks 4th quick audit, 2nd deep audit, 2nd live today
    ok_q, _, _ = check_guest_quota("ip:fresh_lambda", "quick", consume=True, cookie_state=decoded)
    ok_d, _, _ = check_guest_quota("ip:fresh_lambda", "deep", consume=True, cookie_state=decoded)
    ok_l, _, _ = check_guest_quota("ip:fresh_lambda", "live", consume=True, cookie_state=decoded)
    assert ok_q is False
    assert ok_d is False
    assert ok_l is False

    # Test /analyze returns 403 QuotaExceeded + quota_kind when cookie already exhausted
    client.set_cookie("aiua_quota_v1", cookie_val)
    res_q = client.post("/analyze", json={"url": "https://example.com", "crawl_mode": "standard", "enforce_quota": True})
    assert res_q.status_code == 403
    q_err = res_q.get_json()
    assert q_err["error_type"] == "QuotaExceeded"
    assert q_err["quota_kind"] == "quick"

    # Verify /api/live-audit/step enforces valid live_token when TESTING is False
    prev_testing = client.application.config.get("TESTING")
    client.application.config["TESTING"] = False
    try:
        res_unauth_step = client.post("/api/live-audit/step", json={"session_id": "forged_sess", "url": "https://example.com", "step": 2})
        assert res_unauth_step.status_code == 403
        assert res_unauth_step.get_json()["error_type"] == "QuotaExceeded"
    finally:
        client.application.config["TESTING"] = prev_testing


def test_runtime_diff_and_metadata_consistency_algorithms():
    """Verify static-vs-runtime script/JSON-LD diffing and Title/Desc/OG/Twitter consistency scoring."""
    from services.runtime_renderer import compute_runtime_diffs
    from services.seo_analyzer import SEOAnalyzer

    static_html = """<!doctype html><html lang="en"><head>
      <title>Loading Document...</title>
      <script src="https://example.com/boot.js"></script>
    </head><body><h1>Loading</h1></body></html>"""

    rendered_html = """<!doctype html><html lang="en"><head>
      <title>Expert Systems Notes — DPGNotes</title>
      <meta name="description" content="Handwritten solutions for Expert Systems architecture and perceptron questions." />
      <link rel="canonical" href="https://example.com/notes/123" />
      <meta property="og:title" content="Expert Systems Notes | DPGNotes" />
      <meta property="og:description" content="Handwritten solutions for Expert Systems architecture and perceptron questions." />
      <meta property="og:url" content="https://example.com/notes/123" />
      <meta property="og:image" content="https://example.com/cover.png" />
      <meta property="twitter:card" content="summary_large_image" />
      <meta name="twitter:title" content="Expert Systems Notes | DPGNotes" />
      <meta name="twitter:description" content="Handwritten solutions for Expert Systems architecture and perceptron questions." />
      <meta name="twitter:image" content="https://example.com/cover.png" />
      <script src="https://example.com/boot.js"></script>
      <script src="https://cdn.example.com/firestore-viewer.js" defer></script>
      <script type="application/ld+json">{"@context":"https://schema.org","@type":"Article","name":"Expert Systems Notes"}</script>
    </head><body><h1>Expert Systems Notes</h1><p>Comprehensive architectural breakdown.</p></body></html>"""

    diffs = compute_runtime_diffs(
        static_html,
        rendered_html,
        "https://example.com/notes/123",
        observer_scripts=[{"src": "https://cdn.example.com/firestore-viewer.js"}],
        observer_ld=[{"raw": '{"@context":"https://schema.org","@type":"Article","name":"Expert Systems Notes"}'}],
    )
    assert diffs["runtime_scripts"]["total_static_scripts"] == 1
    assert diffs["runtime_scripts"]["total_runtime_scripts"] == 2
    assert diffs["runtime_scripts"]["runtime_added_count"] == 1
    assert diffs["runtime_scripts"]["runtime_added_scripts"][0]["added_at_runtime"] is True
    assert diffs["runtime_json_ld"]["total_static_ld"] == 0
    assert diffs["runtime_json_ld"]["total_runtime_ld"] == 1
    assert diffs["runtime_json_ld"]["runtime_added_count"] == 1

    analysis = SEOAnalyzer({
        "submitted_url": "https://example.com/notes/123",
        "final_url": "https://example.com/notes/123",
        "status_code": 200,
        "is_https": True,
        "response_time_ms": 120.0,
        "html_content": rendered_html,
        "static_html_content": static_html,
        "runtime_info": {
            "runtime_rendered": True,
            "capture_engine": "playwright_chromium",
            "static_title": "Loading Document...",
            "runtime_title": "Expert Systems Notes — DPGNotes",
            "title_changed_at_runtime": True,
            "description_changed_at_runtime": True,
            "schemas_added_at_runtime": 1,
            "runtime_scripts": diffs["runtime_scripts"],
            "runtime_json_ld": diffs["runtime_json_ld"],
        },
    }).analyze()

    mc = analysis["metadata_consistency"]
    assert mc["overall_consistency_score"] >= 85
    assert mc["status"] == "Aligned"
    assert mc["static_vs_runtime"]["title_changed"] is True
    assert mc["static_vs_runtime"]["description_changed"] is True
    assert analysis["runtime_rendering"]["runtime_scripts"]["runtime_added_count"] == 1
    assert analysis["runtime_rendering"]["runtime_json_ld"]["runtime_added_count"] == 1


def test_quota_exceeded_modal_and_consistency_markup(client):
    """Ensure Quota Exceeded modal, Consistency Analysis card, and Runtime Scripts/JSON-LD sections are rendered."""
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    for marker in [
        'id="quotaExceededModal"',
        'id="qeUsageGrid"',
        'id="btnQeUpgradePlan"',
        'id="metadataConsistencyCard"',
        'id="metadataConsistencyGrid"',
        'id="runtimeScriptsDiffBox"',
        'id="runtimeJsonLdSummary"',
    ]:
        assert marker in html


def test_modal_stacking_responsive_css_and_multiuser_isolation(client):
    """Verify Sign Out/confirm system modal sits above Account modal, Plans modal CSS is responsive, and history is owner_uid scoped."""
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    pos_auth = html.find('id="dpgAuthModal"')
    pos_plan = html.find('id="planUpgradeModal"')
    pos_qe = html.find('id="quotaExceededModal"')
    pos_sys = html.find('id="appSystemModal"')
    assert pos_auth > 0 and pos_plan > 0 and pos_qe > 0 and pos_sys > 0
    assert pos_sys > pos_auth and pos_sys > pos_plan and pos_sys > pos_qe
    assert "system-modal-backdrop" in html

    css_res = client.get("/static/css/style.css")
    assert css_res.status_code == 200
    css_txt = css_res.get_data(as_text=True)
    assert "z-index: 3000 !important" in css_txt
    assert "@media (max-width: 860px)" in css_txt
    assert "@media (max-width: 600px)" in css_txt
    assert ".plan-modal-dialog" in css_txt

    js_res = client.get("/static/js/app.js")
    assert js_res.status_code == 200
    js_txt = js_res.get_data(as_text=True)
    for js_marker in [
        "getScopedAudits",
        "getAuditForOwner",
        "deleteAuditsByOwner",
        "owner_uid",
        "liveStreamRunId",
        "prev_screenshot_b64",
    ]:
        assert js_marker in js_txt


@patch("services.dpgnotes_bridge.requests.request")
def test_authenticated_cookie_quota_survives_memory_clear(mock_req, client):
    """Verify authenticated user quota is tracked in HMAC cookie aiua_quota_v1 across serverless restarts."""
    from services.dpgnotes_bridge import (
        _AUTH_USAGE_FALLBACK,
        _ist_keys,
        decode_quota_cookie,
        issue_bridge_session_token,
        sign_quota_cookie,
    )

    mock_render_404 = type("Resp", (), {"status_code": 404, "json": lambda self: {"error": "Endpoint not found"}, "text": "404"})()
    mock_req.return_value = mock_render_404

    uid = "uid_quota_isolation_test"
    token = issue_bridge_session_token({"uid": uid, "email": "tester@dpgnotes.web.app", "name": "Tester"})
    day_k, mon_k = _ist_keys()

    _AUTH_USAGE_FALLBACK.clear()
    cookie_val = sign_quota_cookie({
        "guest": {"daily": {}, "monthly": {}},
        "auth": {
            uid: {
                "daily": {day_k: {"quick": 1, "deep": 0, "live": 1}},
                "monthly": {mon_k: {"quick": 2, "deep": 1, "live": 1}},
            }
        },
    })
    client.set_cookie("aiua_quota_v1", cookie_val, domain="localhost")

    with patch("services.dpgnotes_bridge._fs_get_doc", return_value=(200, {"name": "Tester", "email": "tester@dpgnotes.web.app", "dpgCoins": 500})):
        acc = client.get("/api/dpgnotes/proxy/api/url-analyzer/account", headers={"Authorization": f"Bearer {token}"})
        assert acc.status_code == 200
        body = acc.get_json()
        assert body["quota"]["used"]["quickMonth"] == 2
        assert body["quota"]["remaining"]["quick"] == 1
        assert body["quota"]["remaining"]["deep"] == 0
        assert body["quota"]["remaining"]["liveToday"] == 0

        chk = client.post(
            "/api/dpgnotes/proxy/api/url-analyzer/quota/check-and-consume",
            headers={"Authorization": f"Bearer {token}"},
            json={"kind": "deep"},
        )
        assert chk.status_code == 403
        chk_body = chk.get_json()
        assert chk_body["allowed"] is False
        assert "Full Site Review" in chk_body["error"]

        res_an = client.post(
            "/analyze",
            headers={"Authorization": f"Bearer {token}"},
            json={"url": "https://example.com", "crawl_mode": "deep", "enforce_quota": True},
        )
        assert res_an.status_code == 403
        an_body = res_an.get_json()
        assert an_body["error_type"] == "QuotaExceeded"
        assert an_body["quota_kind"] == "deep"

        decoded = decode_quota_cookie(cookie_val)
        assert decoded["auth"][uid]["monthly"][mon_k]["deep"] == 1


def test_live_step_preserves_prev_screenshot_continuity(client):
    """Verify /api/live-audit/step forwards prev_screenshot_b64 and keeps Snapshot 5 visual continuity without wireframe jump."""
    from services.dpgnotes_bridge import sign_live_session_token

    tok = sign_live_session_token("sess_cont_1", "https://example.com")
    fake_prev_b64 = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    with patch("services.runtime_renderer.call_serverless_browser_worker", return_value=None):
        res = client.post(
            "/api/live-audit/step",
            json={
                "session_id": "sess_cont_1",
                "live_token": tok,
                "url": "https://example.com",
                "step": 5,
                "prev_screenshot_b64": fake_prev_b64,
            },
        )
        assert res.status_code == 200
        body = res.get_json()
        assert body["step"] == 5
        assert body["snapshot"]["snapshot_number"] == 5
        assert body["snapshot"]["elapsed_seconds"] == 25.0
        assert body["snapshot"]["screenshot_b64"] == fake_prev_b64
        assert body["snapshot"]["capture_engine"] == "virtual_browser"


@patch("services.dpgnotes_bridge.requests.request")
def test_paid_plan_quota_real_usage_and_exceeded_messages(mock_req, client):
    """Verify paid plans (Go, Pro, Plus) report real used/limit counts and tailored quota-exceeded messages."""
    from services.dpgnotes_bridge import _AUTH_USAGE_FALLBACK, _ist_keys, issue_bridge_session_token

    mock_render_404 = type("Resp", (), {"status_code": 404, "json": lambda self: {"error": "Endpoint not found"}, "text": "404"})()
    mock_req.return_value = mock_render_404

    day_k, _ = _ist_keys()
    future_exp = int(__import__("time").time() * 1000) + 15 * 86400 * 1000

    for plan_id, limits in [("go", (5, 3, 1)), ("pro", (15, 8, 5)), ("plus", (25, 14, 10))]:
        uid = f"uid_{plan_id}_test"
        token = issue_bridge_session_token({"uid": uid, "email": f"{plan_id}@dpgnotes.web.app", "name": plan_id.title()})
        _AUTH_USAGE_FALLBACK.clear()
        ua_doc = {
            "activePlan": {"planId": plan_id, "expiresAt": future_exp, "paymentMethod": "dpg_coins"},
            "usageDaily": {day_k: {"quick": limits[0], "deep": limits[1] - 1, "live": 0}},
        }
        with patch("services.dpgnotes_bridge._fs_get_doc", return_value=(200, ua_doc)):
            chk_q = client.post(
                "/api/dpgnotes/proxy/api/url-analyzer/quota/check-and-consume",
                headers={"Authorization": f"Bearer {token}"},
                json={"kind": "quick"},
            )
            assert chk_q.status_code == 403
            err_body = chk_q.get_json()
            assert f"({limits[0]}/{limits[0]} used today)" in err_body["error"]
            assert "Quick Checks" in err_body["error"]
            if plan_id == "plus":
                assert "Upgrade" not in err_body["error"]
            else:
                assert "Upgrade" in err_body["error"]

    js_res = client.get("/static/js/app.js")
    assert js_res.status_code == 200
    js_txt = js_res.get_data(as_text=True)
    for marker in ["syncGuestQuotaFromServer", "applyQuotaResponse", "PLAN_LIMITS_MAP", "Freemium Used:"]:
        assert marker in js_txt


def test_gsc_html_verification_route(client):
    """Verify Google Search Console HTML verification file in templates/ is served at root /google<token>.html."""
    res = client.get("/googled18820a1f652dbfe.html")
    assert res.status_code == 200
    assert "text/html" in res.content_type
    assert res.get_data(as_text=True).strip() == "google-site-verification: googled18820a1f652dbfe.html"

    missing = client.get("/google0000000000000000.html")
    assert missing.status_code == 404


@patch("services.dpgnotes_bridge.requests.request")
def test_dpgcoins_plan_purchase_proxy_and_method_guard(mock_req, client):
    """Verify GET returns 405 cleanly and POST forwards refreshed Firebase token to DPGNotes purchase-coins."""
    from services.dpgnotes_bridge import issue_bridge_session_token

    tok = issue_bridge_session_token({
        "uid": "uid_coins_buyer",
        "email": "buyer@dpgnotes.web.app",
        "name": "Buyer",
        "fb_id_token": "fb_tok_valid",
    })

    get_res = client.get(
        "/api/dpgnotes/proxy/api/url-analyzer/plans/purchase-coins",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert get_res.status_code == 405
    assert "POST" in get_res.get_json()["error"]

    mock_req.return_value = type("Resp", (), {
        "status_code": 200,
        "text": "{}",
        "json": lambda self: {
            "success": True,
            "message": "Go Plan activated immediately for 30 days using 79,200 DPGCoins.",
            "newCoinsBalance": 120800,
            "quota": {"plan": {"id": "go", "name": "Go Plan", "active": True, "daysRemaining": 30}},
        },
    })()

    with patch("services.dpgnotes_bridge._refresh_fb_id_token", return_value="fresh_fb_id_tok"):
        post_res = client.post(
            "/api/dpgnotes/proxy/api/url-analyzer/plans/purchase-coins",
            headers={"Authorization": f"Bearer {tok}"},
            json={"planId": "go"},
        )
        assert post_res.status_code == 200
        body = post_res.get_json()
        assert body["success"] is True
        assert body["newCoinsBalance"] == 120800
        assert mock_req.call_args.kwargs["headers"]["Authorization"] == "Bearer fresh_fb_id_tok"
        assert mock_req.call_args.kwargs["timeout"] >= 35

