import pytest
from unittest.mock import MagicMock
from bs4 import BeautifulSoup
from services.agentic_crawler import AgenticSiteCrawler


def test_agentic_crawler_link_prioritization():
    mock_fetcher = MagicMock()
    crawler = AgenticSiteCrawler(mock_fetcher, max_subpages_to_explore=3)

    sample_html = """
    <!DOCTYPE html>
    <html>
    <body>
      <nav>
        <a href="/about">About Us</a>
        <a href="/features">Our Features</a>
        <a href="/pricing">Pricing Plans</a>
        <a href="/docs/guide">Documentation</a>
        <a href="https://external.com/blog">External</a>
        <a href="mailto:info@example.com">Email</a>
        <a href="/cart">Cart Checkout</a>
      </nav>
      <h1>Landing Page</h1>
    </body>
    </html>
    """

    mock_fetcher.fetch.return_value = {
        "status_code": 200,
        "html_content": "<html><head><title>Subpage</title></head><body><h1>Subpage Title</h1><p>Sample content with enough words to analyze.</p></body></html>",
        "final_url": "https://example.com/about"
    }

    report = crawler.explore("https://example.com", sample_html)
    assert report.total_internal_links_discovered >= 3
    assert len(report.explored_routes) <= 3
    assert any(r.category == "Company / About" for r in report.explored_routes)
