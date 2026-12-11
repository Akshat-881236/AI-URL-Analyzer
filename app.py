import logging
import os
import re
import secrets
import sys
import urllib.parse
import uuid

from flask import Flask, jsonify, make_response, render_template, request, Response, send_from_directory
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from config import Config, get_config
from services.agentic_crawler import AgenticSiteCrawler
from services.ai_service import AIService
from services.content_pages import ERROR_PAGES, INFO_PAGES
from services.db_service import DatabaseService
from services.dpgnotes_bridge import (
    DPGNOTES_API_BASE,
    DPGNOTES_WEB_BASE,
    PLAN_CATALOG,
    _ist_keys,
    check_guest_quota,
    decode_quota_cookie,
    proxy_dpgnotes_request,
    sign_live_session_token,
    sign_quota_cookie,
    verify_live_session_token,
)
from services.environment_detector import EnvironmentDetector
from services.form_bot_service import FormBotService
from services.live_snapshot_engine import LiveSnapshotEngine
from services.report_service import ReportService
from services.runtime_renderer import RuntimeRenderer
from services.seo_analyzer import SEOAnalyzer
from services.session_token_service import EmbeddedIframeError, SessionTokenService
from services.source_code_engine import SourceCodeEngine
from services.structured_data_engine import StructuredDataEngine
from services.unified_scoring import UnifiedScorer
from services.url_fetcher import (
    FetchError,
    InvalidContentTypeError,
    ResponseSizeLimitError,
    SafeURLFetcher,
    SSRFError,
    URLValidationError,
    validate_url,
)

# Setup logging
logging.basicConfig(
    level=getattr(logging, Config.LOG_LEVEL, logging.INFO),
    format="[%(asctime)s] %(levelname)s in %(module)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("ai_url_analyzer")


def create_app(config_class=None):
    """Application factory for AI URL Analyzer 4.0."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    app = Flask(
        __name__,
        template_folder=os.path.join(base_dir, "templates"),
        static_folder=os.path.join(base_dir, "static"),
    )
    
    if config_class is None:
        config_class = get_config()
    app.config.from_object(config_class)

    # Initialize Rate Limiter
    limiter = Limiter(
        key_func=get_remote_address,
        app=app,
        default_limits=["100 per hour"],
        storage_uri="memory://",
    )

    # Services
    url_fetcher = SafeURLFetcher(
        fetch_timeout=app.config.get("FETCH_TIMEOUT", 20),
        max_response_size=app.config.get("MAX_RESPONSE_SIZE", 2 * 1024 * 1024),
        max_redirects=app.config.get("MAX_REDIRECTS", 3),
    )

    ai_service = AIService(
        api_key=app.config.get("GEMINI_API_KEY", ""),
        model=app.config.get("GEMINI_MODEL", "gemini-2.5-flash"),
        timeout=app.config.get("AI_REQUEST_TIMEOUT", 30),
        max_retries=app.config.get("AI_MAX_RETRIES", 2),
    )

    db_service = DatabaseService()

    # Security Headers Middleware
    @app.after_request
    def set_security_headers(response: Response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://pagead2.googlesyndication.com https://partner.googleadservices.com https://tpc.googlesyndication.com https://www.googletagservices.com https://www.google.com https://adservice.google.com https://ep1.adtrafficquality.google https://ep2.adtrafficquality.google https://fundingchoicesmessages.google.com; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "img-src 'self' data: blob: https:; "
            "frame-src 'self' https://googleads.g.doubleclick.net https://tpc.googlesyndication.com https://ep1.adtrafficquality.google https://ep2.adtrafficquality.google https://www.google.com https://fundingchoicesmessages.google.com; "
            "connect-src 'self' https://pagead2.googlesyndication.com https://googleads.g.doubleclick.net https://ep1.adtrafficquality.google https://ep2.adtrafficquality.google https://fundingchoicesmessages.google.com https://csi.gstatic.com;"
        )
        if request.path.startswith("/api/dpgnotes/") or request.path.startswith("/api/live-audit/") or request.path == "/analyze":
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
        return response

    def _wants_json_error() -> bool:
        return (
            request.path.startswith("/api/")
            or request.path == "/analyze"
            or request.is_json
            or "application/json" in (request.headers.get("Accept") or "").lower()
        )

    def _render_http_error(code: int, message: str, error_type: str):
        if _wants_json_error():
            return jsonify({"error": message, "error_type": error_type}), code
        info = ERROR_PAGES.get(code, ERROR_PAGES[500])
        return render_template("error.html", error_info=info), code

    @app.errorhandler(400)
    def bad_request_handler(e):
        return _render_http_error(400, "Invalid request parameters.", "BadRequest")

    @app.errorhandler(401)
    def unauthorized_handler(e):
        return _render_http_error(401, "Authorization required.", "Unauthorized")

    @app.errorhandler(403)
    def forbidden_handler(e):
        return _render_http_error(403, "Access restricted.", "Forbidden")

    @app.errorhandler(404)
    def not_found_handler(e):
        return _render_http_error(404, "Resource not found", "NotFound")

    @app.errorhandler(429)
    def ratelimit_handler(e):
        return _render_http_error(
            429,
            "Rate limit exceeded. Please wait a moment before running more website audits.",
            "RateLimitExceeded",
        )

    @app.errorhandler(500)
    def internal_error_handler(e):
        logger.error(f"Internal Server Error: {e}", exc_info=True)
        return _render_http_error(
            500,
            "An internal server error occurred while processing the audit. Please try again later.",
            "InternalServerError",
        )

    @app.errorhandler(503)
    def service_unavailable_handler(e):
        return _render_http_error(
            503,
            "Service is temporarily unavailable. Please try again shortly.",
            "ServiceUnavailable",
        )

    # Routes
    @app.route("/")
    def index():
        """Renders the main SEO analysis dashboard with clean plain-English copy."""
        return render_template(
            "index.html",
            page_title="AI URL Analyzer | Free Website SEO Audit & Optimization Tool",
            page_description="Free and instant website SEO audit tool. Check on-page signals, technical health, mobile readiness, and clear optimization tips.",
            canonical_url="https://ai-advance-url-analyzer.vercel.app/",
            is_report=False,
            auto_open_history=False,
            invalid_key_error=False,
            session_slug="",
        )

    @app.route("/history")
    def history_route():
        """Renders the homepage and automatically toggles the saved Audit History panel."""
        return render_template(
            "index.html",
            page_title="Audit History & Saved Reports | AI URL Analyzer",
            page_description="Browse, reopen, or clear your saved website audit reports stored in your browser.",
            canonical_url="https://ai-advance-url-analyzer.vercel.app/history",
            is_report=False,
            auto_open_history=True,
            invalid_key_error=False,
            session_slug="",
        )

    @app.route("/user-manual")
    @app.route("/privacy")
    @app.route("/terms")
    @app.route("/cookies-policy")
    @app.route("/code-of-conduct")
    def info_page_route():
        """Renders clean, accessible, human-written documentation and policy pages."""
        slug = request.path.strip("/")
        page_data = INFO_PAGES.get(slug)
        if not page_data:
            return _render_http_error(404, "Page not found", "NotFound")
        return render_template("info_page.html", page=page_data), 200

    @app.route("/analyzing/<path:session_slug>")
    def analyzing_route(session_slug):
        """
        Active live audit progress route with dynamic crawlable SEO metadata.
        Strictly rejects random, forged, or previously used single-use action tokens.
        """
        is_valid, reason, _ = SessionTokenService.verify_session_slug(session_slug, check_single_use=True)
        if not is_valid:
            logger.warning(f"Blocked unauthorized/expired audit attempt at /analyzing/{session_slug}: {reason}")
            is_used_or_expired = "already been used" in reason.lower() or "expired" in reason.lower()
            error_badge = "Action Token Expired" if is_used_or_expired else "Security Check"
            error_title = "Action Token Expired" if is_used_or_expired else "Invalid Authorization Key"
            error_msg = (
                "This audit action link has already been used for a completed scan or has expired. Each authorization key works for one audit only. Returning to the homepage so you can start a fresh scan."
                if is_used_or_expired
                else f"Access Denied: {reason} Direct URL manipulation or forged action keys are strictly prohibited. You will be redirected to the homepage."
            )
            page_t = "Action Token Expired | AI URL Analyzer" if is_used_or_expired else "Invalid Key Error | AI URL Analyzer"
            return render_template(
                "index.html",
                invalid_key_error=True,
                error_badge=error_badge,
                error_title=error_title,
                error_message=error_msg,
                redirect_to_home=True,
                redirect_delay=5,
                page_title=page_t,
                page_description="Authorization notice: Each action link can be used for a single audit only. Redirecting to home.",
                canonical_url="https://ai-advance-url-analyzer.vercel.app/",
                is_report=False,
                session_slug=session_slug,
            ), 403

        act_id, slug, tok_id = SessionTokenService.parse_session_slug(session_slug)
        domain = slug.replace("_", ".") if slug else "Website"
        title = f"Auditing {domain} in Real-Time | AI URL Analyzer"
        desc = f"Live on-page and technical website audit in progress for {domain}. Extracting performance metrics and search health signals."
        return render_template(
            "index.html",
            invalid_key_error=False,
            page_title=title,
            page_description=desc,
            canonical_url=f"https://ai-advance-url-analyzer.vercel.app/analyzing/{session_slug}",
            is_report=False,
            session_slug=session_slug,
        )

    @app.route("/reports/<path:session_slug>")
    def report_route(session_slug):
        """Historical / completed audit report route with permanent dynamic SEO metadata."""
        act_id, slug, tok_id = SessionTokenService.parse_session_slug(session_slug)
        if not act_id or not slug or not tok_id:
            logger.warning(f"Malformed report identifier requested: /reports/{session_slug}")
            return render_template(
                "index.html",
                invalid_key_error=True,
                error_badge="Saved Record Missing",
                error_title="Audit History Not Found",
                error_message="We could not find a saved report matching this web address. Saved reports are stored privately in the browser where the scan ran, or your history may have been cleared.",
                redirect_to_home=True,
                redirect_delay=5,
                page_title="Audit History Not Found | AI URL Analyzer",
                page_description="The requested saved audit record was not found. Redirecting to home.",
                canonical_url="https://ai-advance-url-analyzer.vercel.app/",
                is_report=True,
                session_slug=session_slug,
            ), 404

        domain = slug.replace("_", ".") if slug else "Website"
        title = f"SEO Audit Report for {domain} | AI URL Analyzer"
        desc = f"Saved website SEO report for {domain}. Review overall health scores, heading outline, and actionable fixes."
        return render_template(
            "index.html",
            invalid_key_error=False,
            page_title=title,
            page_description=desc,
            canonical_url=f"https://ai-advance-url-analyzer.vercel.app/reports/{session_slug}",
            is_report=True,
            session_slug=session_slug,
        )

    @app.route("/favicon.ico")
    def favicon_ico():
        """Serves favicon.ico from templates/ (or static/ fallback)."""
        templates_dir = os.path.join(app.root_path, "templates")
        if os.path.exists(os.path.join(templates_dir, "favicon.ico")):
            return send_from_directory(templates_dir, "favicon.ico", mimetype="image/x-icon")
        return send_from_directory(os.path.join(app.root_path, "static"), "favicon.ico", mimetype="image/x-icon")

    @app.route("/favicon.png")
    def favicon_png():
        """Serves favicon.png from templates/ (or static/ fallback)."""
        templates_dir = os.path.join(app.root_path, "templates")
        if os.path.exists(os.path.join(templates_dir, "favicon.png")):
            return send_from_directory(templates_dir, "favicon.png", mimetype="image/png")
        return send_from_directory(os.path.join(app.root_path, "static"), "favicon.png", mimetype="image/png")

    @app.route("/google<token>.html")
    @limiter.exempt
    def google_site_verification(token: str):
        """Serves Google Search Console HTML verification files from templates/, static/, or root."""
        if not re.fullmatch(r"[a-fA-F0-9]{10,40}", token or ""):
            return _render_http_error(404, "Resource not found", "NotFound")
        filename = f"google{token}.html"
        for folder in (
            os.path.join(app.root_path, "templates"),
            os.path.join(app.root_path, "static"),
            app.root_path,
        ):
            candidate = os.path.join(folder, filename)
            if os.path.isfile(candidate):
                return send_from_directory(folder, filename, mimetype="text/html")
        return _render_http_error(404, "Resource not found", "NotFound")

    @app.route("/ads.txt")
    @limiter.exempt
    def ads_txt():
        """Authorized Digital Sellers declaration for Google AdSense."""
        for candidate in (
            os.path.join(app.root_path, "ads.txt"),
            os.path.join(app.root_path, "static", "ads.txt"),
        ):
            if os.path.isfile(candidate):
                with open(candidate, "r", encoding="utf-8") as fh:
                    return Response(fh.read().strip() + "\n", mimetype="text/plain")
        return Response(
            "google.com, pub-5515547448097504, DIRECT, f08c47fec0942fa0\n",
            mimetype="text/plain",
        )

    @app.route("/robots.txt")
    @limiter.exempt
    def robots_txt():
        """Search engine and AdSense crawler instructions."""
        content = (
            "User-agent: Google-adstxt\n"
            "Allow: /\n\n"
            "User-agent: Mediapartners-Google\n"
            "Allow: /\n\n"
            "User-agent: *\n"
            "Allow: /\n"
            "Allow: /ads.txt\n"
            "Disallow: /api/\n"
            "Sitemap: https://ai-advance-url-analyzer.vercel.app/sitemap.xml\n"
        )
        return Response(content, mimetype="text/plain")

    @app.route("/sitemap.xml")
    def sitemap_xml():
        """Dynamic XML sitemap for Google Search Console indexing."""
        urls = [
            ("https://ai-advance-url-analyzer.vercel.app/", "daily", "1.0"),
            ("https://ai-advance-url-analyzer.vercel.app/user-manual", "weekly", "0.8"),
            ("https://ai-advance-url-analyzer.vercel.app/privacy", "monthly", "0.6"),
            ("https://ai-advance-url-analyzer.vercel.app/terms", "monthly", "0.6"),
            ("https://ai-advance-url-analyzer.vercel.app/cookies-policy", "monthly", "0.5"),
            ("https://ai-advance-url-analyzer.vercel.app/code-of-conduct", "monthly", "0.5"),
        ]
        entries = "\n".join(
            f"  <url>\n    <loc>{loc}</loc>\n    <changefreq>{freq}</changefreq>\n    <priority>{prio}</priority>\n  </url>"
            for loc, freq, prio in urls
        )
        content = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{entries}\n"
            "</urlset>"
        )
        return Response(content, mimetype="application/xml")

    @app.route("/api/session/generate-token", methods=["POST"])
    def generate_session_token():
        """
        Generates backend action-id and token-id required for an audit operation.
        Strictly rejects embedded iframe requests.
        """
        try:
            data = request.get_json(silent=True) or {}
            target_url = data.get("url", "").strip()
            if not target_url:
                return jsonify({"error": "Missing URL parameter", "error_type": "MissingURL"}), 400

            token_data = SessionTokenService.generate_token(target_url, request)
            return jsonify(token_data), 200

        except EmbeddedIframeError as err:
            logger.warning(f"IFrame block triggered: {err}")
            return jsonify({
                "error": str(err),
                "error_type": "EmbeddedIframeProhibited"
            }), 403
        except Exception as err:
            logger.error(f"Token generation error: {err}")
            return jsonify({"error": "Failed to generate authorization token.", "error_type": "TokenError"}), 500

    @app.route("/api/session/validate-token", methods=["POST"])
    def validate_session_token():
        """
        Validates whether a session slug or action_id/token_id is authentic and unexpired.
        Returns 200 with { valid: true } or 403 with { valid: false, reason: ... }.
        """
        data = request.get_json(silent=True) or {}
        session_slug = data.get("session_slug", "").strip()
        action_id = data.get("action_id", "").strip()
        token_id = data.get("token_id", "").strip()
        slug = data.get("slug", "").strip()
        single_use = bool(data.get("check_single_use", True))

        if session_slug:
            is_valid, reason, meta = SessionTokenService.verify_session_slug(session_slug, check_single_use=single_use)
        elif action_id and token_id and slug:
            is_valid, reason, meta = SessionTokenService.verify_token(action_id, token_id, slug, check_single_use=single_use)
        else:
            return jsonify({
                "valid": False,
                "reason": "Missing required authorization parameters (session_slug or action_id/token_id/slug)."
            }), 400

        if not is_valid:
            is_used = "already been used" in reason.lower() or "expired" in reason.lower()
            return jsonify({
                "valid": False,
                "reason": reason,
                "error_type": "TokenExpiredOrUsed" if is_used else "InvalidToken",
            }), 403

        return jsonify({"valid": True, "reason": reason, "meta": meta or {}}), 200

    @app.route("/health", methods=["GET"])
    def health():
        """Simple health check endpoint."""
        return jsonify({
            "status": "healthy",
            "service": "AI-URL-Analyzer",
            "version": ReportService.VERSION,
            "gemini_configured": bool(app.config.get("GEMINI_API_KEY")),
            "database_connected": True,
            "storage_mode": "IndexedDB-Persistent (Zero-Config Serverless)"
        }), 200

    @app.route("/api/environment", methods=["GET"])
    def get_environment():
        """Returns client and server runtime environment telemetry."""
        profile = EnvironmentDetector.detect(request)
        return jsonify(profile.to_dict()), 200

    @app.route("/analyze", methods=["POST"])
    @limiter.limit(lambda: f"{app.config.get('RATE_LIMIT_PER_MINUTE', 20)} per minute")
    def analyze():
        """
        Main website audit API endpoint.
        Validates URL, fetches HTML securely, extracts SEO metrics, runs static source
        code analysis, structured data validation, unified 9-category scoring, and Gemini AI.
        """
        quota_info = None
        guest_consumed = False
        try:
            data = request.get_json(silent=True) or {}
            target_url = data.get("url", "").strip()
            crawl_mode = data.get("crawl_mode", "standard").strip().lower()

            if not target_url:
                return jsonify({
                    "error": "Please provide a valid website URL to analyze.",
                    "error_type": "MissingURL"
                }), 400

            # Strict Anti-Embed Protection
            if SessionTokenService.is_embedded_request(request):
                return jsonify({
                    "error": "Embedding this tool inside an external iframe is prohibited for security compliance.",
                    "error_type": "EmbeddedIframeProhibited"
                }), 403

            # Single-use action/token check & consumption if client supplies token keys
            supplied_action_id = (data.get("action_id") or "").strip()
            supplied_token_id = (data.get("token_id") or "").strip()
            if supplied_action_id and supplied_token_id:
                req_slug = SessionTokenService.sanitize_slug(target_url)
                tok_ok, tok_reason, _ = SessionTokenService.verify_token(
                    supplied_action_id, supplied_token_id, req_slug, check_single_use=True
                )
                if not tok_ok:
                    return jsonify({
                        "error": tok_reason,
                        "error_type": "TokenExpiredOrUsed"
                    }), 403

            # Quota Enforcement (Authenticated DPGNotes Plan OR Guest Freemium Limits)
            quota_kind = "deep" if crawl_mode == "deep" else "quick"
            err_resp, quota_info, guest_consumed = _enforce_action_quota(quota_kind, data)
            if err_resp is not None:
                return err_resp

            # Mark action_id as consumed so this action/token pair cannot be replayed
            if supplied_action_id and supplied_token_id:
                SessionTokenService.consume_token(supplied_action_id)

            logger.info(f"Initiating audit for: {target_url} (Mode: {crawl_mode})")

            # 1. Fetch root webpage securely
            fetch_result = url_fetcher.fetch(target_url)
            final_url = fetch_result["final_url"]
            static_html = fetch_result.get("html_content", "")
            html_content = static_html
            worker_base_url = request.host_url.rstrip("/")

            # 1b. Capture runtime-rendered DOM/metadata (Firestore, SPA hydration, runtime scripts & dynamic JSON-LD)
            runtime_res = None
            if not app.config.get("TESTING", False):
                runtime_res = RuntimeRenderer.render(
                    final_url,
                    static_html=static_html,
                    worker_base_url=worker_base_url,
                )
                if runtime_res.get("runtime_rendered") and runtime_res.get("rendered_html"):
                    html_content = runtime_res["rendered_html"]
                    fetch_result["html_content"] = html_content
                fetch_result["static_html_content"] = static_html
                fetch_result["runtime_info"] = {
                    "runtime_rendered": runtime_res.get("runtime_rendered", False),
                    "capture_engine": runtime_res.get("capture_engine", "static_html"),
                    "static_title": runtime_res.get("static_title", ""),
                    "runtime_title": runtime_res.get("runtime_title", ""),
                    "title_changed_at_runtime": runtime_res.get("title_changed_at_runtime", False),
                    "description_changed_at_runtime": runtime_res.get("description_changed_at_runtime", False),
                    "schemas_added_at_runtime": runtime_res.get("schemas_added_at_runtime", 0),
                    "runtime_scripts": runtime_res.get("runtime_scripts", {}),
                    "runtime_json_ld": runtime_res.get("runtime_json_ld", {}),
                    "render_note": runtime_res.get("render_note", ""),
                }

            # 2. Extract technical & on-page SEO metrics
            analyzer = SEOAnalyzer(fetch_result)
            audit_result = analyzer.analyze()

            # 3. Static Source Code & Assets Analysis (Module 3)
            source_engine = SourceCodeEngine(final_url, html_content)
            source_report = source_engine.analyze()
            audit_result["source_code_analysis"] = source_report.to_dict()

            # 4. Structured Data & JSON-LD Validation (Module 4)
            structured_engine = StructuredDataEngine(final_url, html_content)
            structured_report = structured_engine.analyze()
            sd_dict = structured_report.to_dict()
            if runtime_res and runtime_res.get("runtime_json_ld"):
                sd_dict["runtime_json_ld"] = runtime_res["runtime_json_ld"]
            elif (audit_result.get("runtime_rendering") or {}).get("runtime_json_ld"):
                sd_dict["runtime_json_ld"] = audit_result["runtime_rendering"]["runtime_json_ld"]
            audit_result["structured_data"] = sd_dict

            # 5. Form Bot Discovery (Module 5 - Passive Mode A)
            form_bot = FormBotService(final_url, html_content, mode="Mode A")
            form_report = form_bot.audit()
            audit_result["form_bot_analysis"] = form_report.to_dict()

            # 6. Unified 0-100 Health Score across 9 categories (Module 10)
            unified_health = UnifiedScorer.calculate(
                audit_result,
                source_code_report=source_report.to_dict(),
                structured_data_report=structured_report.to_dict()
            )
            audit_result["unified_health_score"] = unified_health.to_dict()

            # 7. Optional Deep Agentic Crawl for multi-page architecture understanding (Module 6)
            if crawl_mode == "deep":
                logger.info(f"Executing Deep Agentic Crawl for {final_url}")
                crawler = AgenticSiteCrawler(url_fetcher, max_subpages_to_explore=3)
                site_arch = crawler.explore(final_url, html_content)
                audit_result["site_architecture"] = site_arch.to_dict()
            else:
                audit_result["site_architecture"] = None

            # 8. Generate grounded AI recommendations
            ai_recommendations = ai_service.generate_recommendations(audit_result)
            audit_result["ai_recommendations"] = ai_recommendations

            # 9. Attach Viewing Environment Info (Client-facing only in UI; keep safe metadata)
            env_profile = EnvironmentDetector.detect(request).to_dict()
            audit_result["environment"] = env_profile

            # 10. Generate routing slug & session info
            action_id = data.get("action_id") or f"act_{secrets.token_hex(6)}"
            token_id = data.get("token_id") or f"tok_{secrets.token_hex(6)}"
            slug = SessionTokenService.sanitize_slug(final_url)
            session_slug = f"{action_id}-{slug}-{token_id}"

            session_id = action_id
            audit_result["session_id"] = session_id
            audit_result["routing"] = {
                "action_id": action_id,
                "token_id": token_id,
                "slug": slug,
                "session_slug": session_slug,
                "analyzing_path": f"/analyzing/{session_slug}",
                "reports_path": f"/reports/{session_slug}",
            }
            db_service.create_session(
                session_id=session_id,
                submitted_url=target_url,
                final_url=final_url,
                status_code=fetch_result.get("status_code", 200),
                overall_score=unified_health.overall_score,
                audit_mode=crawl_mode,
                summary=audit_result["summary"],
            )

            # Remove raw HTML string from client payload to conserve bandwidth
            audit_result.pop("html_content", None)
            if quota_info:
                audit_result["quota_status"] = quota_info

            logger.info(f"Audit completed successfully for {final_url} (Score: {unified_health.overall_score})")
            return _respond_with_quota_cookie(audit_result, guest_consumed, quota_info)

        except URLValidationError as err:
            logger.warning(f"URL validation error: {err}")
            return jsonify({"error": str(err), "error_type": "URLValidationError"}), 400

        except SSRFError as err:
            logger.warning(f"SSRF block triggered: {err}")
            return jsonify({"error": str(err), "error_type": "SSRFError"}), 403

        except InvalidContentTypeError as err:
            logger.warning(f"Invalid content type: {err}")
            err_body = {"error": str(err), "error_type": "InvalidContentTypeError"}
            if quota_info:
                err_body["quota_status"] = quota_info
            return _respond_with_quota_cookie(err_body, guest_consumed, quota_info, status_code=415)

        except ResponseSizeLimitError as err:
            logger.warning(f"Response size exceeded: {err}")
            err_body = {"error": str(err), "error_type": "ResponseSizeLimitError"}
            if quota_info:
                err_body["quota_status"] = quota_info
            return _respond_with_quota_cookie(err_body, guest_consumed, quota_info, status_code=413)

        except FetchError as err:
            logger.warning(f"Fetch failure: {err}")
            err_body = {"error": str(err), "error_type": "FetchError"}
            if quota_info:
                err_body["quota_status"] = quota_info
            return _respond_with_quota_cookie(err_body, guest_consumed, quota_info, status_code=502)

        except Exception as err:
            logger.error(f"Unexpected error during analysis: {err}", exc_info=True)
            err_body = {
                "error": "Failed to analyze website due to an unexpected system error.",
                "error_type": "GeneralError"
            }
            if quota_info:
                err_body["quota_status"] = quota_info
            return _respond_with_quota_cookie(err_body, guest_consumed, quota_info, status_code=500)

        finally:
            pass

    def _get_guest_visitor_key() -> str:
        xff = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        return f"ip:{xff or request.remote_addr or 'unknown'}"

    def _enforce_action_quota(quota_kind: str, req_data: dict):
        """Returns (error_response_tuple_or_None, quota_info, guest_consumed)."""
        auth_header = request.headers.get("Authorization", "").strip()
        if app.config.get("TESTING", False) and not req_data.get("enforce_quota"):
            return None, None, False
        cookie_state = decode_quota_cookie(request.cookies.get("aiua_quota_v1"))
        if auth_header.startswith("Bearer "):
            q_status, q_body = proxy_dpgnotes_request(
                "POST",
                "/api/url-analyzer/quota/check-and-consume",
                {"kind": quota_kind, "consume": True},
                auth_header=auth_header,
                cookie_state=cookie_state,
            )
            if q_status >= 400 or not q_body.get("allowed"):
                q_snap_err = q_body.get("quota")
                err_payload = {
                    "error": q_body.get("error") or "Daily or monthly quota limit reached for your active plan.",
                    "error_type": "QuotaExceeded",
                    "quota_kind": quota_kind,
                    "quota": q_snap_err,
                }
                if isinstance(q_snap_err, dict) and q_snap_err.get("uid"):
                    return _respond_with_quota_cookie(err_payload, False, q_snap_err, status_code=403), None, False
                return (jsonify(err_payload), 403), None, False
            return None, q_body.get("quota"), False

        visitor_key = _get_guest_visitor_key()
        q_ok, q_reason, q_snap = check_guest_quota(visitor_key, quota_kind, consume=True, cookie_state=cookie_state)
        if not q_ok:
            return (
                _respond_with_quota_cookie(
                    {
                        "error": q_reason,
                        "error_type": "QuotaExceeded",
                        "quota_kind": quota_kind,
                        "quota": q_snap,
                    },
                    True,
                    q_snap,
                    status_code=403,
                ),
                None,
                False,
            )
        return None, q_snap, True

    def _merge_quota_cookie_state(quota_info: dict, is_guest: bool) -> dict:
        existing = decode_quota_cookie(request.cookies.get("aiua_quota_v1"))
        if not isinstance(existing, dict):
            existing = {}
        used = quota_info.get("used") or {}
        d_key, m_key = _ist_keys()
        if is_guest:
            g = dict(existing.get("guest") or {})
            g["daily"] = {d_key: {"quick": int(used.get("quickToday", 0)), "deep": int(used.get("deepToday", 0)), "live": int(used.get("liveToday", 0))}}
            g["monthly"] = {m_key: {"quick": int(used.get("quickMonth", 0)), "deep": int(used.get("deepMonth", 0)), "live": int(used.get("liveMonth", 0))}}
            existing["guest"] = g
        elif quota_info.get("uid"):
            uid = str(quota_info["uid"])
            auth_map = dict(existing.get("auth") or {})
            u_rec = dict(auth_map.get(uid) or {})
            u_rec["daily"] = {d_key: {"quick": int(used.get("quickToday", 0)), "deep": int(used.get("deepToday", 0)), "live": int(used.get("liveToday", 0))}}
            u_rec["monthly"] = {m_key: {"quick": int(used.get("quickMonth", 0)), "deep": int(used.get("deepMonth", 0)), "live": int(used.get("liveMonth", 0))}}
            auth_map[uid] = u_rec
            # Keep cookie compact (max 5 recent accounts)
            if len(auth_map) > 5:
                oldest_u = next(iter(auth_map))
                if oldest_u != uid:
                    auth_map.pop(oldest_u, None)
            existing["auth"] = auth_map
        return existing

    def _respond_with_quota_cookie(body: dict, guest_consumed: bool, quota_info: dict | None, status_code: int = 200):
        resp = make_response(jsonify(body), status_code)
        if quota_info:
            merged = _merge_quota_cookie_state(quota_info, is_guest=guest_consumed)
            resp.set_cookie("aiua_quota_v1", sign_quota_cookie(merged), max_age=35 * 86400, httponly=True, samesite="Lax")
        return resp

    @app.route("/api/live-audit/snapshots", methods=["POST"])
    @limiter.limit("10 per minute")
    def live_snapshots():
        """
        Live Page Load Preview: 15 snapshots captured at 5-second intervals (75s total)
        with real backend headless Chromium or Virtual Web Loader fallback.
        """
        try:
            data = request.get_json(silent=True) or {}
            target_url = data.get("url", "").strip()
            if not target_url:
                return jsonify({"error": "Missing URL parameter", "error_type": "MissingURL"}), 400

            validated_url = validate_url(target_url)

            err_resp, quota_info, guest_consumed = _enforce_action_quota("live", data)
            if err_resp is not None:
                return err_resp

            worker_base_url = request.host_url.rstrip("/")
            initial_html = (data.get("rendered_html") or "").strip()
            if not initial_html:
                try:
                    fetch_res = url_fetcher.fetch(validated_url)
                    initial_html = fetch_res.get("html_content", "")
                    if not app.config.get("TESTING", False):
                        rt_res = RuntimeRenderer.render(validated_url, static_html=initial_html, worker_base_url=worker_base_url)
                        if rt_res.get("runtime_rendered") and rt_res.get("rendered_html"):
                            initial_html = rt_res["rendered_html"]
                except Exception as e:
                    logger.warning(f"Initial fetch notice for live preview: {e}")

            engine = LiveSnapshotEngine(observation_seconds=75, interval_seconds=5.0)
            session_result = engine.run_temporal_audit(validated_url, initial_html=initial_html)

            session_id = data.get("session_id") or str(uuid.uuid4())
            db_service.save_snapshots_batch(session_id, session_result.get("snapshots", []))
            session_result["session_id"] = session_id
            if quota_info:
                session_result["quota_status"] = quota_info

            return _respond_with_quota_cookie(session_result, guest_consumed, quota_info)

        except URLValidationError as err:
            return jsonify({"error": str(err), "error_type": "URLValidationError"}), 400
        except SSRFError as err:
            return jsonify({"error": str(err), "error_type": "SSRFError"}), 403
        except Exception as err:
            logger.error(f"Live snapshot error: {err}", exc_info=True)
            return jsonify({"error": "Unable to capture live page snapshots right now.", "error_type": "LiveAuditError"}), 500

    @app.route("/api/live-audit/start", methods=["POST"])
    @limiter.limit("10 per minute")
    def start_live_audit():
        """Starts a progressive 15-snapshot virtual browser session for real-time Base64 screenshot streaming."""
        try:
            data = request.get_json(silent=True) or {}
            target_url = data.get("url", "").strip()
            if not target_url:
                return jsonify({"error": "Missing URL parameter", "error_type": "MissingURL"}), 400

            validated_url = validate_url(target_url)

            err_resp, quota_info, guest_consumed = _enforce_action_quota("live", data)
            if err_resp is not None:
                return err_resp

            worker_base_url = request.host_url.rstrip("/")
            initial_html = (data.get("rendered_html") or "").strip()
            if not initial_html and not app.config.get("TESTING", False):
                try:
                    fetch_res = url_fetcher.fetch(validated_url)
                    initial_html = fetch_res.get("html_content", "")
                except Exception as e:
                    logger.warning(f"Initial fetch notice for progressive preview: {e}")

            stream_steps = bool(data.get("stream_steps", False))
            engine = LiveSnapshotEngine(observation_seconds=75, interval_seconds=5.0)
            session_info = engine.start_progressive_session(
                validated_url,
                initial_html=initial_html,
                stream_steps=stream_steps,
                worker_base_url=worker_base_url,
            )
            session_info["live_token"] = sign_live_session_token(session_info["session_id"], validated_url)
            if quota_info:
                session_info["quota_status"] = quota_info
            return _respond_with_quota_cookie(session_info, guest_consumed, quota_info)

        except URLValidationError as err:
            return jsonify({"error": str(err), "error_type": "URLValidationError"}), 400
        except SSRFError as err:
            return jsonify({"error": str(err), "error_type": "SSRFError"}), 403
        except Exception as err:
            logger.error(f"Live audit start error: {err}", exc_info=True)
            return jsonify({"error": "Unable to start live preview session.", "error_type": "LiveAuditError"}), 500

    @app.route("/api/live-audit/step", methods=["POST"])
    @limiter.limit("45 per minute")
    def step_live_audit():
        """Renders a single virtual browser Base64 snapshot (1..15) every 5 seconds for 75s streaming."""
        try:
            data = request.get_json(silent=True) or {}
            session_id = str(data.get("session_id") or "").strip()
            live_token = str(data.get("live_token") or "").strip()
            target_url = str(data.get("url") or "").strip()
            step = int(data.get("step") or 1)
            rendered_html = (data.get("rendered_html") or "").strip()
            if not target_url:
                return jsonify({"error": "Missing URL parameter", "error_type": "MissingURL"}), 400
            validated_url = validate_url(target_url)

            sess = LiveSnapshotEngine.get_progressive_session(session_id) if session_id else None
            if not app.config.get("TESTING", False):
                token_valid = verify_live_session_token(live_token, session_id, validated_url)
                if not token_valid and not sess:
                    return jsonify({
                        "error": "A valid live preview session started with quota verification is required.",
                        "error_type": "QuotaExceeded",
                        "quota_kind": "live",
                    }), 403

            worker_base_url = request.host_url.rstrip("/")
            initial_html = rendered_html
            if not initial_html and (not sess or not sess.get("has_ctx")):
                try:
                    fetch_res = url_fetcher.fetch(validated_url)
                    initial_html = fetch_res.get("html_content", "")
                except Exception:
                    initial_html = ""

            engine = LiveSnapshotEngine(observation_seconds=75, interval_seconds=5.0)
            step_res = engine.step_progressive_session(
                session_id,
                step=step,
                url=validated_url,
                initial_html=initial_html,
                worker_base_url=worker_base_url,
                prev_shot_b64=str(data.get("prev_screenshot_b64") or ""),
            )
            return jsonify(step_res), 200
        except URLValidationError as err:
            return jsonify({"error": str(err), "error_type": "URLValidationError"}), 400
        except SSRFError as err:
            return jsonify({"error": str(err), "error_type": "SSRFError"}), 403
        except Exception as err:
            logger.error(f"Live step error: {err}", exc_info=True)
            return jsonify({"error": "Unable to capture live step.", "error_type": "LiveStepError"}), 500

    @app.route("/api/live-audit/status/<session_id>", methods=["GET"])
    def live_audit_status(session_id):
        """Returns latest captured snapshots and screenshots for an active live preview session."""
        sess = LiveSnapshotEngine.get_progressive_session(session_id)
        if not sess:
            return jsonify({"error": "Live preview session not found or expired."}), 404
        return jsonify(sess), 200

    @app.route("/api/export/source-zip", methods=["POST"])
    def export_source_zip():
        """
        Packages discovered public HTML markup (including runtime rendered markup)
        and code review findings into a ZIP archive.
        """
        try:
            data = request.get_json(silent=True) or {}
            target_url = data.get("url", "").strip()
            html_content = data.get("html_content", "")

            if not target_url:
                return jsonify({"error": "Missing URL", "error_type": "MissingURL"}), 400

            if not html_content:
                fetch_res = url_fetcher.fetch(target_url)
                html_content = fetch_res.get("html_content", "")
                if not app.config.get("TESTING", False):
                    rt_res = RuntimeRenderer.render(fetch_res["final_url"], static_html=html_content)
                    if rt_res.get("runtime_rendered") and rt_res.get("rendered_html"):
                        html_content = rt_res["rendered_html"]

            engine = SourceCodeEngine(target_url, html_content)
            engine.analyze()
            zip_buf = engine.generate_asset_zip()

            domain = urllib.parse.urlparse(target_url).netloc.replace(":", "_") or "site"
            return Response(
                zip_buf.getvalue(),
                mimetype="application/zip",
                headers={
                    "Content-Disposition": f'attachment; filename="source-bundle-{domain}.zip"',
                    "Content-Type": "application/zip",
                }
            )
        except Exception as err:
            logger.error(f"ZIP export error: {err}")
            return jsonify({"error": "Failed to create source ZIP bundle."}), 500

    @app.route("/api/agent/forms", methods=["POST"])
    def audit_forms():
        """
        Module 5: Discovers forms and performs synthetic mock validation.
        Modes: Mode A (Passive), Mode B (Authorized Interactive), Mode C (Supervised).
        """
        try:
            data = request.get_json(silent=True) or {}
            target_url = data.get("url", "").strip()
            mode = data.get("mode", "Mode A").strip()
            if not target_url:
                return jsonify({"error": "Missing URL"}), 400

            fetch_res = url_fetcher.fetch(target_url)
            bot = FormBotService(fetch_res["final_url"], fetch_res.get("html_content", ""), mode=mode)
            report = bot.audit()
            return jsonify(report.to_dict()), 200
        except Exception as err:
            logger.error(f"Form bot audit error: {err}")
            return jsonify({"error": str(err)}), 500

    @app.route("/api/audit/history", methods=["GET"])
    def audit_history():
        """
        Module 11: Retrieves recent audit session history from local SQLite.
        """
        try:
            limit = int(request.args.get("limit", 15))
            sessions = db_service.get_recent_sessions(limit=limit)
            return jsonify({"sessions": sessions, "count": len(sessions)}), 200
        except Exception as err:
            logger.error(f"History query error: {err}")
            return jsonify({"error": "Failed to load audit history."}), 500

    @app.route("/api/export/json", methods=["POST"])
    def export_json():
        """Formats and prepares full audit payload as downloadable JSON report."""
        try:
            data = request.get_json(silent=True) or {}
            if not data or "summary" not in data:
                return jsonify({"error": "Invalid audit data provided for export."}), 400

            export_data = ReportService.prepare_export_payload(data)
            
            # Format filename safely
            final_url = data.get("summary", {}).get("final_url", "report")
            domain_slug = final_url.replace("https://", "").replace("http://", "").split("/")[0].replace(":", "_")
            filename = f"seo-audit-{domain_slug}.json"

            response = make_response(jsonify(export_data))
            response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
            response.headers["Content-Type"] = "application/json"
            return response

        except Exception as err:
            logger.error(f"Export error: {err}")
            return jsonify({"error": "Failed to export audit report."}), 500

    @app.route("/api/dpgnotes/config", methods=["GET"])
    def dpgnotes_config():
        """Returns plan catalog, DPGNotes integration URLs, and current guest quota snapshot."""
        visitor_key = _get_guest_visitor_key()
        cookie_state = decode_quota_cookie(request.cookies.get("aiua_quota_v1"))
        _, _, guest_quota = check_guest_quota(visitor_key, "peek_none", consume=False, cookie_state=cookie_state)
        return jsonify({
            "dpgnotes_api_base": DPGNOTES_API_BASE,
            "dpgnotes_web_base": DPGNOTES_WEB_BASE,
            "anh_dashboard_url": os.getenv("ANH_DASHBOARD_URL", "https://anh-dashboard-881238.web.app").rstrip("/"),
            "plans": PLAN_CATALOG,
            "guest_quota": guest_quota,
            "manual_payment": {
                "phone": "9953854901",
                "upi_id": "9953854901@ybl",
                "emails": ["akshatpsd2005@gmail.com", "its.akshatnetworkhub23@gmail.com"],
                "coins_per_inr": 800,
            },
        }), 200

    @app.route("/api/dpgnotes/proxy/<path:subpath>", methods=["GET", "POST", "DELETE"])
    def dpgnotes_proxy(subpath):
        """Zero-CORS bridge forwarding strictly allowlisted DPGNotes auth, history & plan routes."""
        clean_path = subpath.lstrip("/")
        if not (clean_path.startswith("api/url-analyzer/") or clean_path.startswith("api/auth/")):
            return jsonify({"success": False, "error": "Restricted integration route."}), 403

        payload = request.get_json(silent=True) if request.method in ("POST", "PUT", "PATCH") else None
        auth_header = request.headers.get("Authorization")
        query_params = request.args.to_dict() if request.args else None
        cookie_state = decode_quota_cookie(request.cookies.get("aiua_quota_v1"))
        status_code, body = proxy_dpgnotes_request(
            request.method,
            clean_path,
            payload=payload,
            auth_header=auth_header,
            query_params=query_params,
            cookie_state=cookie_state,
        )
        quota_obj = body.get("quota") if isinstance(body, dict) else None
        if isinstance(quota_obj, dict):
            if not quota_obj.get("uid") and isinstance(body.get("user"), dict) and body["user"].get("uid"):
                quota_obj = {**quota_obj, "uid": body["user"]["uid"]}
            if quota_obj.get("uid"):
                return _respond_with_quota_cookie(body, False, quota_obj, status_code=status_code)
        return jsonify(body), status_code

    return app


# Application entry point for Gunicorn / Flask CLI
app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug_mode = app.config.get("DEBUG", False)
    logger.info(f"Starting AI URL Analyzer on http://127.0.0.1:{port} (Debug: {debug_mode})")
    app.run(host="127.0.0.1", port=port, debug=debug_mode)
