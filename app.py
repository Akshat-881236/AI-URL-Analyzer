import logging
import os
import sys
import urllib.parse
import uuid

from flask import Flask, jsonify, make_response, render_template, request, Response, send_from_directory
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from config import Config, get_config
from services.agentic_crawler import AgenticSiteCrawler
from services.ai_service import AIService
from services.db_service import DatabaseService
from services.environment_detector import EnvironmentDetector
from services.form_bot_service import FormBotService
from services.live_snapshot_engine import LiveSnapshotEngine
from services.report_service import ReportService
from services.seo_analyzer import SEOAnalyzer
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
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data: https:; "
            "connect-src 'self';"
        )
        return response

    # 429 Rate Limit Handler
    @app.errorhandler(429)
    def ratelimit_handler(e):
        return jsonify({
            "error": "Rate limit exceeded. Please wait a moment before running more website audits.",
            "error_type": "RateLimitExceeded"
        }), 429

    # 404 Handler
    @app.errorhandler(404)
    def not_found_handler(e):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": "Resource not found", "error_type": "NotFound"}), 404
        return render_template("index.html"), 404

    # 500 Handler
    @app.errorhandler(500)
    def internal_error_handler(e):
        logger.error(f"Internal Server Error: {e}", exc_info=True)
        return jsonify({
            "error": "An internal server error occurred while processing the audit. Please try again later.",
            "error_type": "InternalServerError"
        }), 500

    # Routes
    @app.route("/")
    def index():
        """Renders the main SEO analysis dashboard."""
        return render_template("index.html")

    @app.route("/favicon.ico")
    @app.route("/favicon.png")
    def favicon():
        """Serves the brand favicon."""
        return send_from_directory(
            os.path.join(app.root_path, "static", "img"),
            "favicon.png",
            mimetype="image/png"
        )

    @app.route("/health", methods=["GET"])
    def health():
        """Simple health check endpoint."""
        return jsonify({
            "status": "healthy",
            "service": "AI-URL-Analyzer",
            "version": ReportService.VERSION,
            "gemini_configured": bool(app.config.get("GEMINI_API_KEY")),
            "database_connected": os.path.exists(db_service.db_path)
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
        try:
            data = request.get_json(silent=True) or {}
            target_url = data.get("url", "").strip()
            crawl_mode = data.get("crawl_mode", "standard").strip().lower()

            if not target_url:
                return jsonify({
                    "error": "Please provide a valid website URL to analyze.",
                    "error_type": "MissingURL"
                }), 400

            logger.info(f"Initiating audit for: {target_url} (Mode: {crawl_mode})")

            # 1. Fetch root webpage securely
            fetch_result = url_fetcher.fetch(target_url)
            final_url = fetch_result["final_url"]
            html_content = fetch_result.get("html_content", "")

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
            audit_result["structured_data"] = structured_report.to_dict()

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

            # 9. Attach Client & Server Environment Telemetry
            audit_result["environment"] = EnvironmentDetector.detect(request).to_dict()

            # 10. Persist session to SQLite database (Module 11)
            session_id = str(uuid.uuid4())
            audit_result["session_id"] = session_id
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

            logger.info(f"Audit completed successfully for {final_url} (Score: {unified_health.overall_score})")
            return jsonify(audit_result), 200

        except URLValidationError as err:
            logger.warning(f"URL validation error: {err}")
            return jsonify({"error": str(err), "error_type": "URLValidationError"}), 400

        except SSRFError as err:
            logger.warning(f"SSRF block triggered: {err}")
            return jsonify({"error": str(err), "error_type": "SSRFError"}), 403

        except InvalidContentTypeError as err:
            logger.warning(f"Invalid content type: {err}")
            return jsonify({"error": str(err), "error_type": "InvalidContentTypeError"}), 415

        except ResponseSizeLimitError as err:
            logger.warning(f"Response size exceeded: {err}")
            return jsonify({"error": str(err), "error_type": "ResponseSizeLimitError"}), 413

        except FetchError as err:
            logger.warning(f"Fetch failure: {err}")
            return jsonify({"error": str(err), "error_type": "FetchError"}), 502

        except Exception as err:
            logger.error(f"Unexpected error during analysis: {err}", exc_info=True)
            return jsonify({
                "error": "Failed to analyze website due to an unexpected system error.",
                "error_type": "GeneralError"
            }), 500

        finally:
            pass

    @app.route("/api/live-audit/snapshots", methods=["POST"])
    @limiter.limit("10 per minute")
    def live_snapshots():
        """
        Module 2: 45-Second Live URL Testing & Temporal Snapshot Scrubber.
        Captures 90 samples at 500ms intervals with SHA-256 Merkle DOM Hash Trees.
        """
        try:
            data = request.get_json(silent=True) or {}
            target_url = data.get("url", "").strip()
            if not target_url:
                return jsonify({"error": "Missing URL parameter", "error_type": "MissingURL"}), 400

            validated_url = url_fetcher.validate_url(target_url)

            # Initial static HTML for baseline/fallback
            initial_html = ""
            try:
                fetch_res = url_fetcher.fetch(validated_url)
                initial_html = fetch_res.get("html_content", "")
            except Exception as e:
                logger.warning(f"Initial fetch notice for live audit: {e}")

            engine = LiveSnapshotEngine(observation_seconds=45, interval_seconds=0.5)
            session_result = engine.run_temporal_audit(validated_url, initial_html=initial_html)

            # Persist snapshots in SQLite
            session_id = data.get("session_id") or str(uuid.uuid4())
            db_service.save_snapshots_batch(session_id, session_result.get("snapshots", []))
            session_result["session_id"] = session_id

            return jsonify(session_result), 200

        except URLValidationError as err:
            return jsonify({"error": str(err), "error_type": "URLValidationError"}), 400
        except SSRFError as err:
            return jsonify({"error": str(err), "error_type": "SSRFError"}), 403
        except Exception as err:
            logger.error(f"Live snapshot error: {err}", exc_info=True)
            return jsonify({"error": f"Live audit failed: {str(err)}", "error_type": "LiveAuditError"}), 500

    @app.route("/api/export/source-zip", methods=["POST"])
    def export_source_zip():
        """
        Module 3: Packages discovered public HTML markup, manifest, and static code findings into a ZIP archive.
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

    return app


# Application entry point for Gunicorn / Flask CLI
app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug_mode = app.config.get("DEBUG", False)
    logger.info(f"Starting AI URL Analyzer on http://127.0.0.1:{port} (Debug: {debug_mode})")
    app.run(host="127.0.0.1", port=port, debug=debug_mode)
