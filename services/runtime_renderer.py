"""
services/runtime_renderer.py
============================
Executes client-side JavaScript in a virtual headless browser (when available)
to capture runtime-loaded metadata (titles, meta descriptions, JSON-LD schemas,
and dynamic DOM content fetched from APIs or Firestore after initial load).
"""

from __future__ import annotations

import logging
import os
import re
import time
from typing import Any, Dict, Optional

from bs4 import BeautifulSoup

logger = logging.getLogger("ai_url_analyzer.runtime_renderer")


class RuntimeRenderer:
    """Renders dynamic SPAs / Firestore-backed pages in a virtual browser context."""

    DYNAMIC_HINT_PATTERNS = (
        "firebase",
        "firestore",
        "__next_data__",
        "__nuxt__",
        "react",
        "vue",
        "ng-version",
        "app-root",
        "loading",
    )

    @classmethod
    def should_render_runtime(cls, url: str, static_html: str) -> bool:
        """Determines whether a page likely loads or updates content at runtime."""
        if not static_html:
            return True

        html_lower = static_html.lower()
        if any(pat in html_lower for pat in cls.DYNAMIC_HINT_PATTERNS):
            return True

        # Check if query params exist (common for dynamic viewers/documents) or thin static body
        if "?" in url:
            return True

        soup = BeautifulSoup(static_html, "html.parser")
        title_text = soup.title.get_text(" ", strip=True).lower() if soup.title else ""
        if "loading" in title_text or not title_text:
            return True

        body = soup.find("body")
        body_words = len(body.get_text(" ", strip=True).split()) if body else 0
        if body_words < 120:
            return True

        return False

    @classmethod
    def render(cls, url: str, static_html: str = "", wait_seconds: float = 4.5) -> Dict[str, Any]:
        """
        Loads the target URL in a headless virtual browser, waits for runtime scripts
        (e.g., Firestore, REST APIs, React/Vue hydration) to populate the DOM, and
        returns the live rendered HTML along with static-vs-runtime deltas.
        """
        static_soup = BeautifulSoup(static_html or "", "html.parser")
        static_title = static_soup.title.get_text(" ", strip=True) if static_soup.title else ""
        static_desc_tag = static_soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
        static_desc = static_desc_tag.get("content", "").strip() if static_desc_tag else ""
        static_ld_count = len(static_soup.find_all("script", type=lambda t: t and "ld+json" in t.lower()))

        result: Dict[str, Any] = {
            "runtime_rendered": False,
            "rendered_html": static_html,
            "static_html": static_html,
            "static_title": static_title,
            "runtime_title": static_title,
            "static_description": static_desc,
            "runtime_description": static_desc,
            "static_ld_count": static_ld_count,
            "runtime_ld_count": static_ld_count,
            "title_changed_at_runtime": False,
            "description_changed_at_runtime": False,
            "schemas_added_at_runtime": 0,
            "render_note": "Analyzed initial HTML response.",
        }

        if not cls.should_render_runtime(url, static_html):
            return result

        ws_endpoint = os.getenv("BROWSERLESS_WS_ENDPOINT") or os.getenv("PLAYWRIGHT_WS_ENDPOINT")

        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            result["render_note"] = "Runtime browser engine is unavailable in this environment; analyzed initial page source."
            return result

        try:
            with sync_playwright() as p:
                if ws_endpoint:
                    browser = p.chromium.connect_over_cdp(ws_endpoint)
                else:
                    browser = p.chromium.launch(
                        headless=True,
                        args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"],
                    )

                context = browser.new_context(
                    viewport={"width": 1280, "height": 800},
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                )
                page = context.new_page()

                # Block heavy binary/media downloads not needed for DOM hydration
                def _handle_route(route):
                    req = route.request
                    if req.resource_type in ("media", "font"):
                        route.abort()
                    else:
                        route.continue_()

                page.route("**/*", _handle_route)
                page.goto(url, timeout=20000, wait_until="domcontentloaded")

                # Wait up to wait_seconds for async data (Firestore/API) to settle
                deadline = time.time() + wait_seconds
                last_sig = None
                stable_ticks = 0
                while time.time() < deadline:
                    time.sleep(0.5)
                    state = page.evaluate("""() => {
                        const t = document.title || '';
                        const d = document.querySelector('meta[name="description"]')?.getAttribute('content') || '';
                        const ld = document.querySelectorAll('script[type*="ld+json"]').length;
                        const wc = (document.body?.innerText || '').trim().length;
                        return {t, d, ld, wc, rs: document.readyState};
                    }""")
                    sig = (state["t"], state["d"], state["ld"], state["wc"] // 40)
                    title_still_loading = "loading" in state["t"].lower() or not state["t"].strip()
                    if not title_still_loading and sig == last_sig and state["rs"] == "complete":
                        stable_ticks += 1
                        if stable_ticks >= 2:
                            break
                    else:
                        stable_ticks = 0
                    last_sig = sig

                rendered_html = page.content()
                context.close()
                browser.close()

            if rendered_html and len(rendered_html) > 100:
                rt_soup = BeautifulSoup(rendered_html, "html.parser")
                rt_title = rt_soup.title.get_text(" ", strip=True) if rt_soup.title else ""
                rt_desc_tag = rt_soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
                rt_desc = rt_desc_tag.get("content", "").strip() if rt_desc_tag else ""
                rt_ld_count = len(rt_soup.find_all("script", type=lambda t: t and "ld+json" in t.lower()))

                result.update({
                    "runtime_rendered": True,
                    "rendered_html": rendered_html,
                    "runtime_title": rt_title,
                    "runtime_description": rt_desc,
                    "runtime_ld_count": rt_ld_count,
                    "title_changed_at_runtime": bool(rt_title and rt_title != static_title),
                    "description_changed_at_runtime": bool(rt_desc and rt_desc != static_desc),
                    "schemas_added_at_runtime": max(0, rt_ld_count - static_ld_count),
                    "render_note": "Captured live page content after client-side data and metadata finished loading.",
                })
                logger.info(
                    f"Runtime rendering succeeded for {url}: title_changed={result['title_changed_at_runtime']}, "
                    f"ld_added={result['schemas_added_at_runtime']}"
                )
        except Exception as exc:
            logger.warning(f"Runtime browser render fallback for {url}: {exc}")
            result["render_note"] = "Analyzed initial HTML response (live browser rendering unavailable in current host)."

        return result
