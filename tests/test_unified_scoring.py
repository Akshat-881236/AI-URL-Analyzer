import pytest
from services.unified_scoring import UnifiedScorer

MOCK_AUDIT_DATA = {
    "summary": {
        "status_code": 200,
        "response_time_ms": 320,
    },
    "technical_seo": {
        "is_https": True,
        "canonical_url": "https://example.com/",
        "viewport": "width=device-width, initial-scale=1.0",
        "headers": {
            "strict-transport-security": "max-age=31536000",
            "content-security-policy": "default-src 'self'",
        }
    },
    "on_page_seo": {},
    "metadata": {
        "title": "Comprehensive SEO Platform for Web Auditing",
        "meta_description": "A high-precision auditing tool designed for modern websites to extract technical signals and actionable recommendations accurately.",
        "html_lang": "en",
    },
    "headings": {
        "h1_count": 1,
        "h2_count": 4,
    },
    "content": {
        "word_count": 850,
        "readability": {
            "flesch_kincaid_grade": 8.5
        }
    },
    "images": {
        "total_images": 5,
        "missing_alt_count": 0,
    },
    "links": {
        "total_links": 25,
        "internal_links_count": 18,
        "empty_anchor_count": 0,
    }
}

MOCK_SOURCE_REPORT = {
    "html_metrics": {
        "has_doctype": True,
        "has_main_landmark": True,
        "deprecated_tags_found": [],
    },
    "javascript_metrics": {
        "external_scripts_count": 4,
        "dangerous_calls_detected": [],
    },
    "security_findings": [],
}

MOCK_STRUCTURED_REPORT = {
    "has_structured_data": True,
    "schema_types": ["Organization", "WebSite"],
    "validated_entities": [
        {"schema_type": "Organization", "is_valid": True, "errors": []}
    ],
    "syntax_errors": [],
}


def test_unified_scoring_high_score():
    score_res = UnifiedScorer.calculate(MOCK_AUDIT_DATA, MOCK_SOURCE_REPORT, MOCK_STRUCTURED_REPORT)

    assert 85 <= score_res.overall_score <= 100
    assert score_res.overall_rating in ["Excellent", "Good"]
    assert len(score_res.categories) == 9
    assert score_res.total_passed > score_res.total_critical


def test_unified_scoring_penalties():
    bad_data = {
        "summary": {"status_code": 500, "response_time_ms": 3500},
        "technical_seo": {"is_https": False, "canonical_url": None, "viewport": None, "headers": {}},
        "metadata": {"title": "", "meta_description": "", "html_lang": None},
        "headings": {"h1_count": 0},
        "content": {"word_count": 25},
        "images": {"total_images": 10, "missing_alt_count": 10},
        "links": {"total_links": 0, "internal_links_count": 0, "empty_anchor_count": 0},
    }

    score_res = UnifiedScorer.calculate(bad_data, None, None)
    assert score_res.overall_score < 40
    assert score_res.overall_rating in ["Poor", "Critical"]
