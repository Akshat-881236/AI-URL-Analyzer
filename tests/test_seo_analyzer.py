import pytest
from services.seo_analyzer import SEOAnalyzer, calculate_flesch_reading_ease, count_syllables_word


@pytest.fixture
def perfect_html():
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Complete Production SEO Test Title for Validations</title>
  <meta name="description" content="This is an optimal meta description exceeding seventy characters to ensure proper organic search snippet display on desktop and mobile devices.">
  <link rel="canonical" href="https://example.com/test-page">
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "WebSite",
    "name": "Test Site",
    "url": "https://example.com"
  }
  </script>
</head>
<body>
  <h1>Primary Semantic Topic Heading</h1>
  <h2>Section One: Overview and Introduction</h2>
  <p>Search engine optimization represents a set of practices designed to improve the appearance and positioning of web pages in organic search results. Because organic search is the most prominent way for people to discover and access online content, a good SEO strategy is essential for improving the quality and quantity of traffic to your website.</p>
  <p>Technical aspects include crawlability, indexing, mobile friendliness, structured data, canonicalization, and response timing. On-page elements involve title tags, descriptive meta descriptions, header structure, image alt text, and contextual link architecture.</p>
  <img src="https://example.com/assets/banner.jpg" alt="Comprehensive SEO Analysis Diagram">
  <img src="https://example.com/assets/icon.png" alt="Analytics Icon">
  <a href="https://example.com/internal-guide">Internal SEO Guide</a>
  <a href="https://google.com/search-console">Google Search Console Documentation</a>
</body>
</html>"""


@pytest.fixture
def flawed_html():
    return """<!DOCTYPE html>
<html>
<head>
  <!-- No title tag -->
  <!-- No description -->
  <!-- No viewport -->
  <!-- No canonical -->
</head>
<body>
  <!-- Multiple H1s -->
  <h1>First H1 Heading</h1>
  <h1>Second H1 Heading</h1>
  <h3>Skipped level H3 with no H2</h3>
  <img src="pic1.jpg">
  <img src="pic2.jpg">
  <a href="https://example.com/empty"></a>
</body>
</html>"""


def test_perfect_seo_audit(perfect_html):
    """Ensure well-structured webpage receives high scores across all categories."""
    fetch_data = {
        "html_content": perfect_html,
        "final_url": "https://example.com/test-page",
        "submitted_url": "https://example.com/test-page",
        "status_code": 200,
        "is_https": True,
        "response_time_ms": 115.0,
        "redirect_chain": []
    }
    analyzer = SEOAnalyzer(fetch_data)
    result = analyzer.analyze()

    summary = result["summary"]
    assert summary["overall_score"] >= 85
    assert summary["failed_checks"] == 0

    meta = result["metadata"]
    assert meta["title_length"] >= 30
    assert meta["description_length"] >= 70
    assert meta["language"] == "en"

    headings = result["headings"]
    assert headings["h1_count"] == 1
    assert headings["h2_count"] >= 1

    tech = result["technical"]
    assert tech["has_mobile_viewport"] is True
    assert "WebSite" in tech["schema_types"]

    images = result["images"]
    assert images["total_images"] == 2
    assert images["missing_alt_count"] == 0
    assert images["alt_coverage_percent"] == 100.0


def test_flawed_seo_audit(flawed_html):
    """Ensure flawed webpage detects missing tags and penalizes score accordingly."""
    fetch_data = {
        "html_content": flawed_html,
        "final_url": "http://flawed-site.com",
        "submitted_url": "http://flawed-site.com",
        "status_code": 200,
        "is_https": False,
        "response_time_ms": 400.0,
        "redirect_chain": []
    }
    analyzer = SEOAnalyzer(fetch_data)
    result = analyzer.analyze()

    summary = result["summary"]
    # Flawed site must have low score and failed checks
    assert summary["overall_score"] < 50
    assert summary["failed_checks"] >= 3

    headings = result["headings"]
    assert headings["h1_count"] == 2
    assert "H3 headings exist without any H2 headings (hierarchy skip)." in headings["hierarchy_issues"]

    images = result["images"]
    assert images["missing_alt_count"] == 2
    assert images["alt_coverage_percent"] == 0.0

    content = result["content_and_links"]
    assert content["empty_anchors_count"] == 1


def test_flesch_reading_ease():
    """Verify readability score and word count calculation."""
    text = "The quick brown fox jumps over the lazy dog. It was a sunny and pleasant afternoon."
    readability = calculate_flesch_reading_ease(text)

    assert readability["word_count"] > 10
    assert readability["sentence_count"] == 2
    assert 0.0 <= readability["score"] <= 100.0
    assert isinstance(readability["reading_level"], str)


def test_syllable_counter():
    """Test word syllable counting heuristic."""
    assert count_syllables_word("cat") == 1
    assert count_syllables_word("apple") == 2
    assert count_syllables_word("beautiful") == 3
    assert count_syllables_word("") == 0


def test_deterministic_score_bounds():
    """Ensure scoring is strictly bounded between 0 and 100."""
    empty_data = {
        "html_content": "<html><body></body></html>",
        "final_url": "http://empty.com",
        "is_https": False
    }
    result = SEOAnalyzer(empty_data).analyze()
    score = result["summary"]["overall_score"]
    assert 0 <= score <= 100
