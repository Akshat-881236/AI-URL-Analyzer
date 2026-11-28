"""
Agentic Site Crawler & Multi-Page Architectural Exploration Service.
Follows OOP principles (typed DTOs, single-responsibility, anti-SSRF adherence).
Explores key internal navigation pathways to understand the full website structure.
"""

from dataclasses import asdict, dataclass, field
import logging
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from services.url_fetcher import SafeURLFetcher

logger = logging.getLogger("ai_url_analyzer.agentic_crawler")


@dataclass
class ExploredRoute:
    path: str
    url: str
    title: str
    h1: str
    word_count: int
    status_code: int
    category: str
    snippet: str


@dataclass
class SiteArchitecture:
    root_url: str
    domain: str
    total_internal_links_discovered: int
    explored_routes: List[ExploredRoute] = field(default_factory=list)
    key_sections_found: List[str] = field(default_factory=list)
    navigation_depth: int = 1

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["explored_routes"] = [asdict(r) for r in self.explored_routes]
        return data


class AgenticSiteCrawler:
    """Agentic exploration bot for discovering and inspecting multi-page website architecture."""

    # High-priority architectural routes to explore
    ROUTE_PRIORITIES = [
        ("about", "Company / About", ["about", "story", "team", "who-we-are", "company"]),
        ("features", "Product / Features", ["feature", "service", "solution", "product", "platform", "capability"]),
        ("pricing", "Pricing / Commercial", ["price", "pricing", "plan", "cost", "tier"]),
        ("docs", "Documentation / Resources", ["doc", "guide", "learn", "api", "tutorial", "faq", "wiki"]),
        ("blog", "Editorial / Insights", ["blog", "news", "article", "insight", "post"]),
        ("contact", "Contact / Support", ["contact", "support", "help", "reach"]),
    ]

    EXCLUDE_PATTERNS = [
        "login", "signin", "signup", "register", "logout", "cart", "checkout",
        "account", "auth", "wp-admin", "admin", "cdn-cgi", "#", "mailto:", "tel:"
    ]

    def __init__(self, url_fetcher: SafeURLFetcher, max_subpages_to_explore: int = 3):
        self.fetcher = url_fetcher
        self.max_subpages = max_subpages_to_explore

    def explore(self, root_url: str, root_html: str) -> SiteArchitecture:
        """
        Explores key internal navigation paths from root webpage HTML.
        Returns a structured SiteArchitecture report.
        """
        parsed_root = urlparse(root_url)
        domain = parsed_root.netloc.lower()
        base_origin = f"{parsed_root.scheme}://{parsed_root.netloc}"

        soup = BeautifulSoup(root_html, "html.parser")
        discovered_urls = self._extract_internal_links(soup, base_origin, domain)

        # Categorize and prioritize discovered links
        prioritized_links = self._prioritize_routes(discovered_urls, base_origin)

        # Explore top N routes safely
        explored: List[ExploredRoute] = []
        sections_found: set = set()

        for url, category, path in prioritized_links[: self.max_subpages]:
            try:
                logger.info(f"Agentic bot exploring internal route: {path} ({category})")
                fetch_res = self.fetcher.fetch(url)

                if fetch_res.get("status_code") == 200:
                    sub_soup = BeautifulSoup(fetch_res.get("html_content", ""), "html.parser")
                    title_elem = sub_soup.find("title")
                    title = title_elem.get_text(strip=True) if title_elem else "(No Title)"

                    h1_elem = sub_soup.find("h1")
                    h1 = h1_elem.get_text(" ", strip=True) if h1_elem else "(No H1)"

                    # Extract body text sample
                    for tag in sub_soup(["script", "style", "noscript", "svg"]):
                        tag.decompose()
                    text = sub_soup.get_text(" ", strip=True)
                    words = len(text.split())
                    snippet = text[:280] + "..." if len(text) > 280 else text

                    explored.append(
                        ExploredRoute(
                            path=path,
                            url=url,
                            title=title[:90],
                            h1=h1[:90],
                            word_count=words,
                            status_code=200,
                            category=category,
                            snippet=snippet,
                        )
                    )
                    sections_found.add(category)
            except Exception as err:
                logger.warning(f"Agentic bot skipped route {url}: {err}")
                continue

        return SiteArchitecture(
            root_url=root_url,
            domain=domain,
            total_internal_links_discovered=len(discovered_urls),
            explored_routes=explored,
            key_sections_found=sorted(list(sections_found)),
            navigation_depth=2 if explored else 1,
        )

    def _extract_internal_links(self, soup: BeautifulSoup, base_origin: str, domain: str) -> List[str]:
        """Extracts valid, normalized internal links from page anchor tags."""
        links = set()
        for a in soup.find_all("a", href=True):
            href = a.get("href", "").strip()
            if not href or any(href.lower().startswith(p) for p in ["javascript:", "mailto:", "tel:", "#"]):
                continue

            full_url = urljoin(base_origin, href)
            parsed = urlparse(full_url)

            # Restrict strictly to same domain/host
            if parsed.netloc.lower() == domain:
                # Remove query string and fragment for canonical architectural path
                clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
                if clean_url != base_origin.rstrip("/") and clean_url not in links:
                    # Filter out auth, cart, or asset paths
                    path_lower = parsed.path.lower()
                    if not any(ex in path_lower for ex in self.EXCLUDE_PATTERNS):
                        if not any(parsed.path.endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".svg", ".css", ".js", ".pdf", ".zip"]):
                            links.add(clean_url)

        return sorted(list(links))

    def _prioritize_routes(self, links: List[str], base_origin: str) -> List[tuple]:
        """Ranks links to prioritize high-value architectural pages (About, Features, Docs, etc.)."""
        prioritized = []
        assigned_categories = set()

        for link in links:
            path = urlparse(link).path
            matched = False
            for cat_id, cat_name, keywords in self.ROUTE_PRIORITIES:
                if cat_name not in assigned_categories:
                    if any(kw in path.lower() for kw in keywords):
                        prioritized.append((link, cat_name, path))
                        assigned_categories.add(cat_name)
                        matched = True
                        break

            if not matched and len(prioritized) < 6:
                prioritized.append((link, "Internal Navigation", path))

        return prioritized
