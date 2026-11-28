import logging
import os
import sys

from flask import Flask, jsonify, make_response, render_template, request, Response, send_from_directory
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from config import Config, get_config
from services.agentic_crawler import AgenticSiteCrawler
from services.ai_service import AIService
from services.environment_detector import EnvironmentDetector
from services.report_service import ReportService
from services.seo_analyzer import SEOAnalyzer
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
    """Application factory for AI URL Analyzer."""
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
            "gemini_configured": bool(app.config.get("GEMINI_API_KEY"))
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
        Validates URL, fetches HTML securely, extracts SEO metrics, and runs Gemini AI.
        Supports standard single-page audit and deep multi-page agentic exploration.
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

            # 2. Extract technical & on-page SEO metrics
            analyzer = SEOAnalyzer(fetch_result)
            audit_result = analyzer.analyze()

            # 3. Optional Deep Agentic Crawl for multi-page architecture understanding
            if crawl_mode == "deep":
                logger.info(f"Executing Deep Agentic Crawl for {fetch_result['final_url']}")
                crawler = AgenticSiteCrawler(url_fetcher, max_subpages_to_explore=3)
                site_arch = crawler.explore(fetch_result["final_url"], fetch_result.get("html_content", ""))
                audit_result["site_architecture"] = site_arch.to_dict()
            else:
                audit_result["site_architecture"] = None

            # 4. Generate grounded AI recommendations
            ai_recommendations = ai_service.generate_recommendations(audit_result)
            audit_result["ai_recommendations"] = ai_recommendations

            # 5. Attach Client & Server Environment Telemetry
            audit_result["environment"] = EnvironmentDetector.detect(request).to_dict()

            # Remove raw HTML string from client payload to conserve bandwidth
            audit_result.pop("html_content", None)

            logger.info(f"Audit completed successfully for {fetch_result['final_url']} (Score: {audit_result['summary']['overall_score']})")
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
