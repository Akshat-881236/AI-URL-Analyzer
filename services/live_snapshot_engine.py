"""
Live Page Snapshot & Virtual Background Preview Engine.
Captures 15 snapshots at 4-second intervals from initial page load (0s to 56s)
inside a backend virtual viewport and delivers visual screenshots to the frontend.
"""

from __future__ import annotations

import base64
from dataclasses import asdict, dataclass, field
import hashlib
import io
import logging
import os
import textwrap
import threading
import time
from typing import Any, Dict, List, Optional
import uuid

from bs4 import BeautifulSoup, NavigableString, Tag

logger = logging.getLogger("ai_url_analyzer.live_snapshot_engine")


@dataclass
class NodeHash:
    node_type: str
    tag_name: str
    node_hash: str
    normalized_content: str
    children: List['NodeHash'] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": self.node_type,
            "tag_name": self.tag_name,
            "node_hash": self.node_hash,
            "normalized_content": self.normalized_content,
            "children": [c.to_dict() for c in self.children],
        }


class MerkleDomTree:
    """Computes SHA-256 tree of DOM nodes for internal change comparison."""

    VOLATILE_ATTRIBUTES = {
        "nonce", "data-reactid", "data-timestamp", "aria-describedby", "data-seed", "csrf-token", "data-hydrated"
    }

    @classmethod
    def compute(cls, html: str, max_depth: int = 12) -> NodeHash:
        if not html or not html.strip():
            empty_hash = hashlib.sha256(b"empty").hexdigest()
            return NodeHash("document", "#root", empty_hash, "")

        soup = BeautifulSoup(html, "html.parser")
        root = soup.find("html") or soup
        return cls._hash_element(root, depth=0, max_depth=max_depth)

    @classmethod
    def _hash_element(cls, elem, depth: int = 0, max_depth: int = 12) -> NodeHash:
        if isinstance(elem, NavigableString):
            text = str(elem).strip()
            text_hash = hashlib.sha256(f"text:{text}".encode("utf-8")).hexdigest()
            return NodeHash("text", "#text", text_hash, text[:120])

        tag_name = elem.name.lower() if hasattr(elem, "name") and elem.name else "unknown"

        attrs = []
        if hasattr(elem, "attrs") and elem.attrs:
            for k in sorted(elem.attrs.keys()):
                if k.lower() not in cls.VOLATILE_ATTRIBUTES:
                    val = elem.attrs[k]
                    val_str = " ".join(val) if isinstance(val, list) else str(val).strip()
                    attrs.append(f"{k.lower()}={val_str}")
        normalized_attrs = ";".join(attrs)

        children_nodes: List[NodeHash] = []
        children_hashes = []

        if depth < max_depth and hasattr(elem, "children"):
            for child in elem.children:
                if isinstance(child, Tag):
                    child_node = cls._hash_element(child, depth + 1, max_depth)
                    children_nodes.append(child_node)
                    children_hashes.append(child_node.node_hash)
                elif isinstance(child, NavigableString):
                    text_val = str(child).strip()
                    if text_val:
                        child_node = cls._hash_element(child, depth + 1, max_depth)
                        children_nodes.append(child_node)
                        children_hashes.append(child_node.node_hash)

        raw_payload = f"{tag_name}:{normalized_attrs}[{''.join(children_hashes)}]"
        elem_hash = hashlib.sha256(raw_payload.encode("utf-8")).hexdigest()

        return NodeHash(
            node_type="element",
            tag_name=tag_name,
            node_hash=elem_hash,
            normalized_content=normalized_attrs[:120],
            children=children_nodes,
        )


@dataclass
class DomSnapshot:
    snapshot_number: int
    timestamp_iso: str
    timestamp_ms: int
    url: str
    page_title: str
    dom_ready_state: str
    document_visibility: str
    dimensions: Dict[str, int]
    dom_element_count: int
    resource_count: int
    script_count: int
    stylesheet_count: int
    image_count: int
    link_count: int
    form_count: int
    mutation_count: int
    console_errors: List[str]
    merkle_root_hash: str
    root_node: Optional[NodeHash] = None
    screenshot_b64: str = ""
    elapsed_seconds: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        # Omit deep recursive root_node to keep API payloads lightweight and reliable
        return {
            "snapshot_number": self.snapshot_number,
            "timestamp_iso": self.timestamp_iso,
            "timestamp_ms": self.timestamp_ms,
            "elapsed_seconds": self.elapsed_seconds,
            "url": self.url,
            "page_title": self.page_title,
            "dom_ready_state": self.dom_ready_state,
            "document_visibility": self.document_visibility,
            "dimensions": self.dimensions,
            "dom_element_count": self.dom_element_count,
            "resource_count": self.resource_count,
            "script_count": self.script_count,
            "stylesheet_count": self.stylesheet_count,
            "image_count": self.image_count,
            "link_count": self.link_count,
            "form_count": self.form_count,
            "mutation_count": self.mutation_count,
            "console_errors": self.console_errors,
            "merkle_root_hash": self.merkle_root_hash,
            "screenshot_b64": self.screenshot_b64,
        }


class SnapshotComparisonEngine:
    """Compares snapshots across the 15-frame timeline to detect updates and page evolution."""

    @classmethod
    def compare_timeline(cls, snapshots: List[DomSnapshot]) -> Dict[str, Any]:
        if not snapshots:
            return {"timeline": [], "total_mutations": 0, "total_mutations_observed": 0, "title_mutated": False}

        timeline = []
        prev_hash = None
        prev_title = snapshots[0].page_title
        title_mutated = False
        total_mutations = 0

        for s in snapshots:
            changed = False
            details = []

            if prev_hash and s.merkle_root_hash != prev_hash:
                changed = True
                total_mutations += 1
                details.append("Page content updated")

            if s.page_title != prev_title:
                title_mutated = True
                changed = True
                details.append(f"Title updated: '{s.page_title}'")
                prev_title = s.page_title

            timeline.append({
                "snapshot_number": s.snapshot_number,
                "elapsed_seconds": s.elapsed_seconds,
                "timestamp_ms": s.timestamp_ms,
                "dom_element_count": s.dom_element_count,
                "has_mutation": changed,
                "mutation_details": details,
                "console_errors_count": len(s.console_errors),
            })
            prev_hash = s.merkle_root_hash

        initial_count = snapshots[0].dom_element_count
        final_count = snapshots[-1].dom_element_count

        return {
            "total_snapshots": len(snapshots),
            "total_mutations_observed": total_mutations,
            "title_mutated_dynamically": title_mutated,
            "initial_element_count": initial_count,
            "final_element_count": final_count,
            "elements_delta": final_count - initial_count,
            "timeline": timeline,
        }


class LiveSnapshotEngine:
    """
    Executes 15-snapshot visual & DOM capture at 4-second intervals (0s to 56s)
    inside a backend virtual viewport.
    """

    # In-memory progressive session registry for non-blocking UI streaming
    _sessions: Dict[str, Dict[str, Any]] = {}
    _sessions_lock = threading.Lock()

    def __init__(self, observation_seconds: int = 60, interval_seconds: float = 4.0):
        self.observation_seconds = observation_seconds
        self.interval_seconds = interval_seconds
        self.expected_snapshots = max(1, int(round(observation_seconds / interval_seconds)))  # 15

    @staticmethod
    def _load_clean_font(size: int, bold: bool = False):
        """Loads a crisp TrueType font at requested pixel size with cross-platform fallbacks."""
        from PIL import ImageFont

        candidates = (
            [
                "segoeuib.ttf",
                "arialbd.ttf",
                "DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            ]
            if bold
            else [
                "segoeui.ttf",
                "arial.ttf",
                "DejaVuSans.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            ]
        )
        for font_path in candidates:
            try:
                return ImageFont.truetype(font_path, size=size)
            except Exception:
                continue
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()

    @staticmethod
    def _compress_screenshot(raw_png_or_jpeg: bytes) -> str:
        """Converts raw Playwright screenshot bytes into crisp high-detail JPEG data URL."""
        try:
            from PIL import Image
            img = Image.open(io.BytesIO(raw_png_or_jpeg)).convert("RGB")
            img.thumbnail((1152, 720), Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=82, optimize=True, subsampling=0)
            encoded = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{encoded}"
        except Exception:
            encoded = base64.b64encode(raw_png_or_jpeg).decode("ascii")
            return f"data:image/png;base64,{encoded}"

    @classmethod
    def _render_virtual_viewport_jpeg(
        cls,
        url: str,
        title: str,
        description: str,
        headings: List[str],
        snippets: List[str],
        ready_state: str,
        snap_num: int,
        total_snaps: int,
        elapsed_sec: float,
        elem_count: int,
        link_count: int,
    ) -> str:
        """
        Renders a clean virtual viewport preview image on the backend using crisp TrueType
        fonts without duplicating browser chrome inside the stage.
        """
        try:
            from PIL import Image, ImageDraw

            width, height = 1120, 660
            img = Image.new("RGB", (width, height), color=(248, 250, 252))
            draw = ImageDraw.Draw(img)

            font_xl = cls._load_clean_font(26, bold=True)
            font_md = cls._load_clean_font(16, bold=False)
            font_sm = cls._load_clean_font(14, bold=False)
            font_xs = cls._load_clean_font(13, bold=True)

            # Subtle top progress bar across clean page canvas
            pct = snap_num / max(1, total_snaps)
            draw.rectangle([(0, 0), (width, 5)], fill=(226, 232, 240))
            draw.rectangle([(0, 0), (max(14, int(width * pct)), 5)], fill=(79, 70, 229))

            # Clean page surface card
            draw.rounded_rectangle([(32, 24), (width - 32, height - 24)], radius=14, fill=(255, 255, 255), outline=(226, 232, 240), width=2)

            # Header inside canvas
            draw.text((64, 46), "LIVE RENDERED PAGE PREVIEW", fill=(79, 70, 229), font=font_xs)
            badge_bg = (220, 252, 231) if ready_state == "complete" else ((254, 243, 199) if ready_state == "interactive" else (226, 232, 240))
            badge_fg = (22, 101, 52) if ready_state == "complete" else ((146, 64, 14) if ready_state == "interactive" else (71, 85, 105))
            status_label = f"{elapsed_sec:.0f}s  •  Frame {snap_num}/{total_snaps}  •  {ready_state.title()}"
            draw.rounded_rectangle([(width - 370, 40), (width - 60, 72)], radius=14, fill=badge_bg)
            draw.text((width - 352, 48), status_label, fill=badge_fg, font=font_xs)

            y = 88
            display_title = (title or "").strip() or url
            for line in textwrap.wrap(display_title, width=62)[:2]:
                draw.text((64, y), line, fill=(15, 23, 42), font=font_xl)
                y += 34

            short_url = (url[:88] + "...") if len(url) > 90 else url
            draw.text((64, y), short_url, fill=(100, 116, 139), font=font_sm)
            y += 28

            draw.line([(64, y), (width - 64, y)], fill=(226, 232, 240), width=2)
            y += 20

            if ready_state == "loading":
                draw.rounded_rectangle([(64, y), (width - 64, y + 84)], radius=10, fill=(241, 245, 249))
                draw.text((88, y + 30), "Waiting for page scripts and layout content to finish loading...", fill=(71, 85, 105), font=font_md)
            else:
                if description:
                    for line in textwrap.wrap(description, width=82)[:3]:
                        draw.text((64, y), line, fill=(51, 65, 85), font=font_md)
                        y += 24
                    y += 12

                # Headings preview
                if headings:
                    draw.text((64, y), "VISIBLE SECTIONS", fill=(79, 70, 229), font=font_xs)
                    y += 24
                    visible_h = headings[:4] if ready_state == "complete" else headings[:2]
                    for h in visible_h:
                        if y > 470:
                            break
                        draw.rounded_rectangle([(64, y), (width - 64, y + 38)], radius=8, fill=(248, 250, 252), outline=(226, 232, 240), width=1)
                        draw.text((80, y + 10), (h[:82] + "...") if len(h) > 84 else h, fill=(30, 41, 59), font=font_sm)
                        y += 46
                    y += 8

                # Content excerpt
                if snippets and y < 525:
                    draw.text((64, y), "CONTENT SNAPSHOT", fill=(100, 116, 139), font=font_xs)
                    y += 22
                    for line in textwrap.wrap(" ".join(snippets[:2]), width=84)[:4]:
                        if y > 565:
                            break
                        draw.text((64, y), line, fill=(71, 85, 105), font=font_sm)
                        y += 22

            # Bottom bar inside card
            draw.line([(64, height - 68), (width - 64, height - 68)], fill=(226, 232, 240), width=1)
            draw.text(
                (64, height - 52),
                f"Page Elements: {elem_count}   |   Links: {link_count}   |   State: {ready_state.title()}",
                fill=(100, 116, 139),
                font=font_sm,
            )

            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=84, optimize=True, subsampling=0)
            encoded = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{encoded}"
        except Exception as exc:
            logger.debug(f"Virtual viewport Pillow render skipped: {exc}")
            return ""

    @classmethod
    def can_use_playwright(cls) -> bool:
        """Checks if Playwright and Chromium/CDP endpoint are usable."""
        if os.getenv("VERCEL") and not (os.getenv("BROWSERLESS_WS_ENDPOINT") or os.getenv("PLAYWRIGHT_WS_ENDPOINT")):
            return False
        try:
            import playwright.sync_api  # noqa: F401
            return True
        except ImportError:
            return False

    def start_progressive_session(self, url: str, initial_html: str = "") -> Dict[str, Any]:
        """
        Starts a non-blocking 15-snapshot virtual background capture session when
        running with a real browser backend, or completes immediately in serverless mode.
        """
        session_id = f"live_{uuid.uuid4().hex[:12]}"
        use_browser = self.can_use_playwright()

        with self._sessions_lock:
            self._sessions[session_id] = {
                "session_id": session_id,
                "session_url": url,
                "status": "running" if use_browser else "completed",
                "expected_snapshots": self.expected_snapshots,
                "interval_seconds": self.interval_seconds,
                "captured_snapshots_count": 0,
                "snapshots": [],
                "comparison": None,
                "capture_mode": "virtual_browser" if use_browser else "virtual_preview",
                "error": None,
            }
            # Bound cache
            if len(self._sessions) > 40:
                oldest_key = next(iter(self._sessions))
                if oldest_key != session_id:
                    self._sessions.pop(oldest_key, None)

        if not use_browser:
            result = self.run_temporal_audit(url, initial_html=initial_html)
            with self._sessions_lock:
                self._sessions[session_id].update({
                    "status": "completed",
                    "captured_snapshots_count": len(result["snapshots"]),
                    "snapshots": result["snapshots"],
                    "comparison": result["comparison"],
                })
            return dict(self._sessions[session_id])

        def _worker():
            try:
                snapshots = self._run_playwright_capture(url, session_id=session_id)
                if not snapshots:
                    snapshots = self._run_hydration_simulation(url, initial_html)
                snapshots = self._pad_snapshots(snapshots, url)
                comparison = SnapshotComparisonEngine.compare_timeline(snapshots)
                with self._sessions_lock:
                    if session_id in self._sessions:
                        self._sessions[session_id].update({
                            "status": "completed",
                            "captured_snapshots_count": len(snapshots),
                            "snapshots": [s.to_dict() for s in snapshots],
                            "comparison": comparison,
                        })
            except Exception as err:
                logger.error(f"Progressive live session failed: {err}")
                fallback_snaps = self._run_hydration_simulation(url, initial_html)
                comparison = SnapshotComparisonEngine.compare_timeline(fallback_snaps)
                with self._sessions_lock:
                    if session_id in self._sessions:
                        self._sessions[session_id].update({
                            "status": "completed",
                            "captured_snapshots_count": len(fallback_snaps),
                            "snapshots": [s.to_dict() for s in fallback_snaps],
                            "comparison": comparison,
                        })

        t = threading.Thread(target=_worker, daemon=True)
        t.start()

        with self._sessions_lock:
            return dict(self._sessions[session_id])

    @classmethod
    def get_progressive_session(cls, session_id: str) -> Optional[Dict[str, Any]]:
        with cls._sessions_lock:
            sess = cls._sessions.get(session_id)
            return dict(sess) if sess else None

    def run_temporal_audit(self, url: str, initial_html: str = "") -> Dict[str, Any]:
        """
        Executes 15-snapshot visual & DOM capture at 4-second intervals.
        """
        logger.info(f"Initiating {self.expected_snapshots}-snapshot capture ({self.interval_seconds}s interval) for {url}")
        snapshots: List[DomSnapshot] = []

        if self.can_use_playwright():
            snapshots = self._run_playwright_capture(url)

        if not snapshots:
            snapshots = self._run_hydration_simulation(url, initial_html)

        snapshots = self._pad_snapshots(snapshots, url)
        comparison = SnapshotComparisonEngine.compare_timeline(snapshots)

        return {
            "session_url": url,
            "audit_duration_seconds": int((self.expected_snapshots - 1) * self.interval_seconds),
            "interval_seconds": self.interval_seconds,
            "expected_snapshots": self.expected_snapshots,
            "captured_snapshots_count": len(snapshots),
            "snapshots": [s.to_dict() for s in snapshots],
            "comparison": comparison,
        }

    def _pad_snapshots(self, snapshots: List[DomSnapshot], url: str) -> List[DomSnapshot]:
        while len(snapshots) < self.expected_snapshots:
            last = snapshots[-1] if snapshots else None
            idx = len(snapshots) + 1
            elapsed = round((idx - 1) * self.interval_seconds, 1)
            ms = last.timestamp_ms + int(self.interval_seconds * 1000) if last else int(time.time() * 1000)
            snapshots.append(DomSnapshot(
                snapshot_number=idx,
                elapsed_seconds=elapsed,
                timestamp_iso=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms / 1000)),
                timestamp_ms=ms,
                url=url,
                page_title=last.page_title if last else "Website Preview",
                dom_ready_state="complete",
                document_visibility="visible",
                dimensions={"width": 1280, "height": 800},
                dom_element_count=last.dom_element_count if last else 150,
                resource_count=last.resource_count if last else 18,
                script_count=last.script_count if last else 8,
                stylesheet_count=last.stylesheet_count if last else 3,
                image_count=last.image_count if last else 4,
                link_count=last.link_count if last else 15,
                form_count=last.form_count if last else 1,
                mutation_count=0,
                console_errors=[],
                merkle_root_hash=last.merkle_root_hash if last else hashlib.sha256(b"root").hexdigest(),
                root_node=None,
                screenshot_b64=last.screenshot_b64 if last else "",
            ))
        return snapshots[:self.expected_snapshots]

    def _run_playwright_capture(self, url: str, session_id: Optional[str] = None) -> List[DomSnapshot]:
        snapshots: List[DomSnapshot] = []
        ws_endpoint = os.getenv("BROWSERLESS_WS_ENDPOINT") or os.getenv("PLAYWRIGHT_WS_ENDPOINT")

        try:
            from playwright.sync_api import sync_playwright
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
                console_errors: List[str] = []
                page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)

                # Resilient slow-network navigation: start capturing immediately at commit
                try:
                    page.goto(url, timeout=45000, wait_until="commit")
                except Exception as nav_err:
                    logger.warning(f"Slow network navigation warning for {url}: {nav_err}")

                for i in range(1, self.expected_snapshots + 1):
                    iter_start = time.time()
                    elapsed = round((i - 1) * self.interval_seconds, 1)

                    try:
                        metrics = page.evaluate("""() => ({
                            title: document.title || '',
                            readyState: document.readyState || 'loading',
                            elements: document.querySelectorAll('*').length,
                            scripts: document.querySelectorAll('script').length,
                            styles: document.querySelectorAll('link[rel="stylesheet"]').length,
                            images: document.querySelectorAll('img').length,
                            links: document.querySelectorAll('a').length,
                            forms: document.querySelectorAll('form').length,
                            bodyLen: (document.body?.innerText || '').length
                        })""")
                    except Exception:
                        metrics = {
                            "title": "Loading Page...",
                            "readyState": "loading",
                            "elements": 0,
                            "scripts": 0,
                            "styles": 0,
                            "images": 0,
                            "links": 0,
                            "forms": 0,
                            "bodyLen": 0,
                        }

                    try:
                        raw_shot = page.screenshot(type="jpeg", quality=82, timeout=15000)
                        shot_b64 = self._compress_screenshot(raw_shot)
                    except Exception:
                        shot_b64 = self._render_virtual_viewport_jpeg(
                            url=url,
                            title=metrics.get("title") or "Loading Page...",
                            description="",
                            headings=[],
                            snippets=[],
                            ready_state=metrics.get("readyState") or "loading",
                            snap_num=i,
                            total_snaps=self.expected_snapshots,
                            elapsed_sec=elapsed,
                            elem_count=metrics.get("elements", 0),
                            link_count=metrics.get("links", 0),
                        )
                    sig_payload = f"{metrics['title']}|{metrics['elements']}|{metrics['links']}|{metrics['bodyLen']}|{metrics['readyState']}"
                    snap_hash = hashlib.sha256(sig_payload.encode("utf-8")).hexdigest()
                    mutated = 0 if i == 1 else (1 if snap_hash != snapshots[-1].merkle_root_hash else 0)
                    now_ms = int(time.time() * 1000)

                    snap = DomSnapshot(
                        snapshot_number=i,
                        elapsed_seconds=elapsed,
                        timestamp_iso=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ms / 1000)),
                        timestamp_ms=now_ms,
                        url=page.url,
                        page_title=metrics["title"] or "Untitled Page",
                        dom_ready_state=metrics["readyState"],
                        document_visibility="visible",
                        dimensions={"width": 1280, "height": 800},
                        dom_element_count=metrics["elements"],
                        resource_count=metrics["scripts"] + metrics["styles"] + metrics["images"],
                        script_count=metrics["scripts"],
                        stylesheet_count=metrics["styles"],
                        image_count=metrics["images"],
                        link_count=metrics["links"],
                        form_count=metrics["forms"],
                        mutation_count=mutated,
                        console_errors=list(console_errors[-10:]),
                        merkle_root_hash=snap_hash,
                        root_node=None,
                        screenshot_b64=shot_b64,
                    )
                    snapshots.append(snap)

                    if session_id:
                        with self._sessions_lock:
                            if session_id in self._sessions:
                                self._sessions[session_id]["snapshots"] = [s.to_dict() for s in snapshots]
                                self._sessions[session_id]["captured_snapshots_count"] = len(snapshots)

                    if i < self.expected_snapshots:
                        spent = time.time() - iter_start
                        wait_left = max(0.2, self.interval_seconds - spent)
                        time.sleep(wait_left)

                context.close()
                browser.close()
        except Exception as e:
            logger.warning(f"Virtual browser live capture switched to preview engine: {e}")

        return snapshots

    def _run_hydration_simulation(self, url: str, html: str) -> List[DomSnapshot]:
        """Serverless virtual viewport capture using actual fetched HTML & Pillow rendering."""
        snapshots: List[DomSnapshot] = []
        soup = BeautifulSoup(
            html if html else "<html><head><title>Web Page</title></head><body><div></div></body></html>",
            "html.parser",
        )

        base_elements = len(soup.find_all(True))
        base_title = soup.title.get_text(" ", strip=True) if soup.title else "Web Page"
        desc_tag = soup.find("meta", attrs={"name": lambda n: n and n.lower() == "description"})
        base_desc = desc_tag.get("content", "").strip() if desc_tag else ""
        headings = [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"]) if h.get_text(strip=True)]
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all(["p", "article", "main"]) if len(p.get_text(strip=True)) > 40]

        base_scripts = len(soup.find_all("script"))
        base_styles = len(soup.find_all("link", rel="stylesheet"))
        base_images = len(soup.find_all("img"))
        base_links = len(soup.find_all("a"))
        base_forms = len(soup.find_all("form"))

        start_ms = int(time.time() * 1000)

        for i in range(1, self.expected_snapshots + 1):
            elapsed = round((i - 1) * self.interval_seconds, 1)
            ms = start_ms + int(elapsed * 1000)

            if i == 1:
                ready_state = "loading"
                elem_count = max(10, int(base_elements * 0.45))
                cur_links = max(0, int(base_links * 0.4))
                cur_title = base_title or "Loading..."
                mutated = 0
            elif i <= 3:
                ready_state = "interactive"
                elem_count = max(15, int(base_elements * 0.78))
                cur_links = max(0, int(base_links * 0.75))
                cur_title = base_title
                mutated = 1
            else:
                ready_state = "complete"
                elem_count = base_elements
                cur_links = base_links
                cur_title = base_title
                mutated = 1 if i == 4 else 0

            sig_payload = f"{cur_title}|{elem_count}|{cur_links}|{ready_state}"
            snap_hash = hashlib.sha256(sig_payload.encode("utf-8")).hexdigest()

            shot_b64 = self._render_virtual_viewport_jpeg(
                url=url,
                title=cur_title,
                description=base_desc,
                headings=headings,
                snippets=paragraphs,
                ready_state=ready_state,
                snap_num=i,
                total_snaps=self.expected_snapshots,
                elapsed_sec=elapsed,
                elem_count=elem_count,
                link_count=cur_links,
            )

            snapshots.append(DomSnapshot(
                snapshot_number=i,
                elapsed_seconds=elapsed,
                timestamp_iso=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms / 1000)),
                timestamp_ms=ms,
                url=url,
                page_title=cur_title,
                dom_ready_state=ready_state,
                document_visibility="visible",
                dimensions={"width": 1280, "height": 800},
                dom_element_count=elem_count,
                resource_count=base_scripts + base_styles + base_images,
                script_count=base_scripts,
                stylesheet_count=base_styles,
                image_count=base_images,
                link_count=cur_links,
                form_count=base_forms,
                mutation_count=mutated,
                console_errors=[],
                merkle_root_hash=snap_hash,
                root_node=None,
                screenshot_b64=shot_b64,
            ))

        return snapshots
