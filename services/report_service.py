import datetime
import json


class ReportService:
    """
    Handles report generation, data sanitation, and JSON export formatting.
    Guarantees zero exposure of server secrets or environment variables.
    """

    VERSION = "2.0.0"

    @classmethod
    def prepare_export_payload(cls, full_audit_result: dict) -> dict:
        """
        Creates a clean, portable exportable JSON report dictionary.
        Strips any sensitive or large unnecessary data (e.g. raw HTML byte arrays).
        """
        summary = full_audit_result.get("summary", {})
        meta = full_audit_result.get("metadata", {})
        headings = full_audit_result.get("headings", {})
        tech = full_audit_result.get("technical", {})
        images = full_audit_result.get("images", {})
        content = full_audit_result.get("content_and_links", {})
        scores = full_audit_result.get("category_scores", {})
        checks = full_audit_result.get("checks", [])
        ai = full_audit_result.get("ai_recommendations", {})

        return {
            "report_metadata": {
                "tool_name": "AI URL Analyzer - Website SEO Audit & Recommendation Tool",
                "version": cls.VERSION,
                "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "report_format": "JSON",
                "disclaimer": (
                    "This report provides deterministic technical and on-page SEO evaluations along with "
                    "grounded AI recommendations. It does not measure Google rankings, domain authority, "
                    "backlinks, search traffic, or Core Web Vitals."
                )
            },
            "audit_summary": summary,
            "overall_score": summary.get("overall_score", 0),
            "category_scores": scores,
            "page_details": {
                "metadata": meta,
                "headings": {
                    "h1_count": headings.get("h1_count", 0),
                    "h1_list": headings.get("h1_list", []),
                    "h2_count": headings.get("h2_count", 0),
                    "h2_sample": headings.get("h2_list", []),
                    "h3_count": headings.get("h3_count", 0),
                    "duplicate_headings": headings.get("duplicate_headings", []),
                    "hierarchy_issues": headings.get("hierarchy_issues", [])
                },
                "technical": {
                    "has_mobile_viewport": tech.get("has_mobile_viewport", False),
                    "charset": tech.get("charset", ""),
                    "is_utf8": tech.get("is_utf8", False),
                    "json_ld_schemas": tech.get("schema_types", []),
                    "sitemaps_detected": tech.get("sitemaps_detected", [])
                },
                "images": {
                    "total_images": images.get("total_images", 0),
                    "images_with_alt": images.get("images_with_alt", 0),
                    "missing_alt_count": images.get("missing_alt_count", 0),
                    "alt_coverage_percent": images.get("alt_coverage_percent", 100.0)
                },
                "content_and_readability": {
                    "word_count": content.get("word_count", 0),
                    "reading_level": content.get("reading_level", ""),
                    "flesch_score": content.get("flesch_score", 0),
                    "reading_time_min": content.get("reading_time_min", 0),
                    "internal_links_count": content.get("internal_links_count", 0),
                    "external_links_count": content.get("external_links_count", 0),
                    "empty_anchors_count": content.get("empty_anchors_count", 0)
                }
            },
            "audit_checks": checks,
            "ai_insights": ai
        }
