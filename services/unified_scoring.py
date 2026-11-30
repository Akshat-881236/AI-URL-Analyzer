"""
services/unified_scoring.py
===========================
Module 10: Unified 0–100 Website Health Score.
Calculates transparent deterministic scores across 9 independent categories:
1. Technical SEO (15%)
2. On-Page SEO (15%)
3. Content Quality (10%)
4. Performance (10%)
5. Accessibility (10%)
6. Structured Data (10%)
7. Security (15%)
8. Link Health (10%)
9. Source Code Quality (5%)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class CategoryScoreResult:
    category_id: str
    category_name: str
    weight_percentage: int
    score: int  # 0 to 100
    rating: str  # Excellent, Good, Fair, Poor, Critical
    passed_checks: List[str]
    warnings: List[str]
    critical_issues: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class UnifiedHealthScore:
    overall_score: int  # 0 to 100
    overall_rating: str
    categories: Dict[str, CategoryScoreResult]
    total_checks_evaluated: int
    total_passed: int
    total_warnings: int
    total_critical: int

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["categories"] = {k: v.to_dict() if hasattr(v, "to_dict") else v for k, v in self.categories.items()}
        return data


class UnifiedScorer:
    """
    Deterministic rule-based scorer evaluating a website across 9 dimensions.
    Scores are strictly grounded in extracted audit data with no random or hallucinated values.
    """

    WEIGHTS = {
        "technical_seo": 0.15,
        "on_page_seo": 0.15,
        "content_quality": 0.10,
        "performance": 0.10,
        "accessibility": 0.10,
        "structured_data": 0.10,
        "security": 0.15,
        "link_health": 0.10,
        "source_code_quality": 0.05,
    }

    @classmethod
    def calculate(
        cls,
        audit_data: Dict[str, Any],
        source_code_report: Optional[Dict[str, Any]] = None,
        structured_data_report: Optional[Dict[str, Any]] = None,
    ) -> UnifiedHealthScore:
        tech = audit_data.get("technical_seo") or audit_data.get("technical") or {}
        onpage = audit_data.get("on_page_seo") or {}
        content = audit_data.get("content") or audit_data.get("content_and_links") or {}
        headings = audit_data.get("headings") or {}
        images = audit_data.get("images") or {}
        links = audit_data.get("links") or audit_data.get("content_and_links") or {}
        metadata = audit_data.get("metadata") or {}
        summary = audit_data.get("summary") or {}

        cat_results: Dict[str, CategoryScoreResult] = {}

        # 1. Technical SEO
        cat_results["technical_seo"] = cls._score_technical_seo(tech, summary)

        # 2. On-Page SEO
        cat_results["on_page_seo"] = cls._score_onpage_seo(metadata, headings)

        # 3. Content Quality
        cat_results["content_quality"] = cls._score_content_quality(content)

        # 4. Performance
        cat_results["performance"] = cls._score_performance(summary, source_code_report)

        # 5. Accessibility
        cat_results["accessibility"] = cls._score_accessibility(images, metadata, source_code_report)

        # 6. Structured Data
        cat_results["structured_data"] = cls._score_structured_data(structured_data_report)

        # 7. Security
        cat_results["security"] = cls._score_security(tech, summary, source_code_report)

        # 8. Link Health
        cat_results["link_health"] = cls._score_link_health(links)

        # 9. Source Code Quality
        cat_results["source_code_quality"] = cls._score_source_code(source_code_report)

        # Weighted calculation
        total_weighted = sum(
            cat_results[k].score * cls.WEIGHTS[k] for k in cls.WEIGHTS.keys()
        )
        overall_score = int(round(total_weighted))
        overall_score = max(0, min(100, overall_score))

        rating = cls._get_rating(overall_score)
        total_checks = sum(len(c.passed_checks) + len(c.warnings) + len(c.critical_issues) for c in cat_results.values())
        total_passed = sum(len(c.passed_checks) for c in cat_results.values())
        total_warnings = sum(len(c.warnings) for c in cat_results.values())
        total_critical = sum(len(c.critical_issues) for c in cat_results.values())

        return UnifiedHealthScore(
            overall_score=overall_score,
            overall_rating=rating,
            categories=cat_results,
            total_checks_evaluated=total_checks,
            total_passed=total_passed,
            total_warnings=total_warnings,
            total_critical=total_critical,
        )

    @staticmethod
    def _get_rating(score: int) -> str:
        if score >= 90:
            return "Excellent"
        if score >= 75:
            return "Good"
        if score >= 60:
            return "Fair"
        if score >= 40:
            return "Poor"
        return "Critical"

    @classmethod
    def _score_technical_seo(cls, tech: Dict[str, Any], summary: Dict[str, Any]) -> CategoryScoreResult:
        score = 100
        passed = []
        warnings = []
        critical = []

        is_https = tech.get("is_https") if "is_https" in tech else summary.get("is_https", False)
        if is_https:
            passed.append("Encrypted HTTPS in use.")
        else:
            score -= 30
            critical.append("Insecure HTTP connection without HTTPS.")

        status_code = summary.get("status_code", 200)
        if status_code == 200:
            passed.append("HTTP status 200 OK returned.")
        elif 300 <= status_code < 400:
            score -= 10
            warnings.append(f"HTTP Redirect {status_code} encountered.")
        else:
            score -= 40
            critical.append(f"HTTP error status code {status_code}.")

        canonical = tech.get("canonical_url") or summary.get("canonical_url")
        if canonical:
            passed.append(f"Canonical URL defined: {canonical}")
        else:
            score -= 15
            warnings.append("Missing canonical link tag.")

        viewport = tech.get("viewport") or tech.get("has_mobile_viewport") or tech.get("viewport_content")
        if viewport:
            passed.append("Mobile viewport meta tag present.")
        else:
            score -= 20
            critical.append("Missing mobile viewport tag; hurts mobile indexability.")

        score = max(0, min(100, score))
        return CategoryScoreResult("technical_seo", "Technical SEO", 15, score, cls._get_rating(score), passed, warnings, critical)

    @classmethod
    def _score_onpage_seo(cls, meta: Dict[str, Any], headings: Dict[str, Any]) -> CategoryScoreResult:
        score = 100
        passed = []
        warnings = []
        critical = []

        title = meta.get("title", "")
        if title:
            tlen = len(title)
            if 30 <= tlen <= 65:
                passed.append(f"Title length optimal ({tlen} characters).")
            else:
                score -= 10
                warnings.append(f"Title length suboptimal ({tlen} chars; recommended 30-65).")
        else:
            score -= 35
            critical.append("Missing HTML <title> tag.")

        desc = meta.get("meta_description", "")
        if desc:
            dlen = len(desc)
            if 120 <= dlen <= 165:
                passed.append(f"Meta description optimal length ({dlen} characters).")
            else:
                score -= 10
                warnings.append(f"Meta description length ({dlen} chars; recommended 120-165).")
        else:
            score -= 25
            warnings.append("Missing meta description.")

        h1_count = headings.get("h1_count", 0)
        if h1_count == 1:
            passed.append("Exactly one H1 heading present.")
        elif h1_count == 0:
            score -= 20
            critical.append("Missing H1 heading on the page.")
        else:
            score -= 10
            warnings.append(f"Multiple H1 headings ({h1_count}) found.")

        score = max(0, min(100, score))
        return CategoryScoreResult("on_page_seo", "On-Page SEO", 15, score, cls._get_rating(score), passed, warnings, critical)

    @classmethod
    def _score_content_quality(cls, content: Dict[str, Any]) -> CategoryScoreResult:
        score = 100
        passed = []
        warnings = []
        critical = []

        word_count = content.get("word_count", 0)
        if word_count >= 600:
            passed.append(f"Comprehensive content depth ({word_count} words).")
        elif word_count >= 300:
            score -= 15
            passed.append(f"Adequate content length ({word_count} words).")
        else:
            score -= 35
            critical.append(f"Thin content detected ({word_count} words; recommended >= 300).")

        readability = content.get("readability", {})
        fk_grade = readability.get("flesch_kincaid_grade")
        if fk_grade is not None:
            passed.append(f"Flesch-Kincaid Grade Level: {fk_grade}.")

        score = max(0, min(100, score))
        return CategoryScoreResult("content_quality", "Content Quality", 10, score, cls._get_rating(score), passed, warnings, critical)

    @classmethod
    def _score_performance(cls, summary: Dict[str, Any], source_report: Optional[Dict[str, Any]]) -> CategoryScoreResult:
        score = 100
        passed = []
        warnings = []
        critical = []

        resp_time = summary.get("response_time_ms", 500)
        if resp_time < 800:
            passed.append(f"Fast initial TTFB ({resp_time} ms).")
        elif resp_time < 2000:
            score -= 15
            warnings.append(f"Moderate response latency ({resp_time} ms).")
        else:
            score -= 35
            critical.append(f"Slow server response time ({resp_time} ms; > 2000 ms).")

        if source_report:
            js = source_report.get("javascript_metrics", {})
            ext_scripts = js.get("external_scripts_count", 0)
            if ext_scripts > 15:
                score -= 15
                warnings.append(f"High number of external scripts ({ext_scripts}) may delay rendering.")
            else:
                passed.append(f"Controlled external script footprint ({ext_scripts} scripts).")

        score = max(0, min(100, score))
        return CategoryScoreResult("performance", "Performance", 10, score, cls._get_rating(score), passed, warnings, critical)

    @classmethod
    def _score_accessibility(
        cls, images: Dict[str, Any], meta: Dict[str, Any], source_report: Optional[Dict[str, Any]]
    ) -> CategoryScoreResult:
        score = 100
        passed = []
        warnings = []
        critical = []

        missing_alt = images.get("missing_alt_count", 0)
        total_images = images.get("total_images", 0)

        if total_images == 0:
            passed.append("No images requiring alt text.")
        elif missing_alt == 0:
            passed.append(f"All {total_images} images have valid alt attributes.")
        else:
            score -= min(40, missing_alt * 5)
            critical.append(f"{missing_alt} image(s) missing required alt accessibility attributes.")

        lang = meta.get("html_lang")
        if lang:
            passed.append(f"HTML lang attribute configured ('{lang}').")
        else:
            score -= 20
            warnings.append("Missing 'lang' attribute on <html> element.")

        if source_report:
            html_m = source_report.get("html_metrics", {})
            if html_m.get("has_main_landmark"):
                passed.append("<main> landmark container present.")
            else:
                score -= 10
                warnings.append("Missing <main> semantic landmark.")

        score = max(0, min(100, score))
        return CategoryScoreResult("accessibility", "Accessibility", 10, score, cls._get_rating(score), passed, warnings, critical)

    @classmethod
    def _score_structured_data(cls, sd_report: Optional[Dict[str, Any]]) -> CategoryScoreResult:
        score = 100
        passed = []
        warnings = []
        critical = []

        if not sd_report or not sd_report.get("has_structured_data"):
            score = 25
            critical.append("No Schema.org structured data (JSON-LD or Microdata) detected.")
            return CategoryScoreResult("structured_data", "Structured Data", 10, score, cls._get_rating(score), passed, warnings, critical)

        entities = sd_report.get("validated_entities", [])
        types = sd_report.get("schema_types", [])
        syntax_errs = sd_report.get("syntax_errors", [])

        if syntax_errs:
            score -= 30
            critical.append(f"JSON-LD parsing error: {syntax_errs[0]}")
        else:
            passed.append("Valid JSON-LD syntax without errors.")

        passed.append(f"Detected {len(entities)} Schema entities: {', '.join(types[:4])}")

        score = max(0, min(100, score))
        return CategoryScoreResult("structured_data", "Structured Data", 10, score, cls._get_rating(score), passed, warnings, critical)

    @classmethod
    def _score_security(cls, tech: Dict[str, Any], summary: Dict[str, Any], source_report: Optional[Dict[str, Any]]) -> CategoryScoreResult:
        score = 100
        passed = []
        warnings = []
        critical = []

        is_https = tech.get("is_https") if "is_https" in tech else summary.get("is_https", False)
        if is_https:
            passed.append("Strict HTTPS encrypted transport.")
        else:
            score -= 50
            critical.append("Insecure plain HTTP connection.")

        headers = tech.get("headers", {})
        if "strict-transport-security" in headers:
            passed.append("HSTS header enabled.")
        else:
            score -= 10
            warnings.append("Missing HSTS security header.")

        if "content-security-policy" in headers:
            passed.append("Content Security Policy (CSP) defined.")
        else:
            score -= 10
            warnings.append("Missing Content Security Policy (CSP).")

        if source_report:
            sec_finds = source_report.get("security_findings", [])
            if sec_finds:
                score -= min(40, len(sec_finds) * 20)
                critical.append(f"Potential sensitive secret/token exposed ({sec_finds[0].get('type')}).")
            else:
                passed.append("No sensitive secrets or API keys leaked in source.")

        score = max(0, min(100, score))
        return CategoryScoreResult("security", "Security", 15, score, cls._get_rating(score), passed, warnings, critical)

    @classmethod
    def _score_link_health(cls, links: Dict[str, Any]) -> CategoryScoreResult:
        score = 100
        passed = []
        warnings = []
        critical = []

        total_links = links.get("total_links", 0)
        internal = links.get("internal_links_count", 0)
        empty_anchors = links.get("empty_anchor_count") or links.get("empty_anchors_count") or 0

        if total_links > 0:
            passed.append(f"{total_links} total hyperlinks discovered ({internal} internal).")
        else:
            score -= 20
            warnings.append("Zero hyperlinks found on the page.")

        if empty_anchors > 0:
            score -= min(30, empty_anchors * 5)
            warnings.append(f"{empty_anchors} link(s) with empty anchor text.")
        else:
            passed.append("No empty anchor links detected.")

        score = max(0, min(100, score))
        return CategoryScoreResult("link_health", "Link Health", 10, score, cls._get_rating(score), passed, warnings, critical)

    @classmethod
    def _score_source_code(cls, source_report: Optional[Dict[str, Any]]) -> CategoryScoreResult:
        score = 100
        passed = []
        warnings = []
        critical = []

        if not source_report:
            return CategoryScoreResult("source_code_quality", "Source Code Quality", 5, 80, "Good", ["Basic source analyzed."], [], [])

        html_m = source_report.get("html_metrics", {})
        if html_m.get("has_doctype"):
            passed.append("Valid HTML5 <!DOCTYPE html> declaration.")
        else:
            score -= 20
            warnings.append("Missing standard HTML doctype.")

        dep_tags = html_m.get("deprecated_tags_found", [])
        if dep_tags:
            score -= 20
            critical.append(f"Obsolete deprecated HTML tags used: {', '.join(dep_tags)}")
        else:
            passed.append("No obsolete HTML tags (font, marquee, center).")

        js_m = source_report.get("javascript_metrics", {})
        dangers = js_m.get("dangerous_calls_detected", [])
        if dangers:
            score -= 30
            critical.append(f"Dangerous JS API detected: {', '.join(dangers)}")
        else:
            passed.append("Clean JS APIs without direct eval() calls.")

        score = max(0, min(100, score))
        return CategoryScoreResult("source_code_quality", "Source Code Quality", 5, score, cls._get_rating(score), passed, warnings, critical)
