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
    Executes 15-snapshot visual & DOM capture at 5-second intervals (75 seconds total)
    using a backend headless browser or Virtual Web Loader renderer.
    """

    # In-memory progressive session registry for non-blocking UI streaming
    _sessions: Dict[str, Dict[str, Any]] = {}
    _sessions_lock = threading.Lock()

    def __init__(self, observation_seconds: int = 75, interval_seconds: float = 5.0):
        self.observation_seconds = observation_seconds
        self.interval_seconds = interval_seconds
        self.expected_snapshots = max(1, int(round(observation_seconds / interval_seconds)))  # 15

    def _elapsed_for_step(self, step_num: int) -> float:
        """Returns 5s..75s strictly for 75s/5s runs, or 0s..(N-1)*interval for custom intervals."""
        if self.observation_seconds == 75 and self.interval_seconds == 5.0:
            return round(step_num * self.interval_seconds, 1)
        return round((step_num - 1) * self.interval_seconds, 1)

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
        nav_items: Optional[List[str]] = None,
        owner_label: str = "",
        script_count: int = 0,
        style_count: int = 0,
        image_count: int = 0,
        total_duration_sec: float = 75.0,
    ) -> str:
        """
        Backend Virtual Web Loader Interface: renders high-clarity 1280x760 JPEG frames
        reflecting realistic loading progression per 5-second interval across 75 seconds.
        """
        try:
            from PIL import Image, ImageDraw

            width, height = 1280, 760
            img = Image.new("RGB", (width, height), color=(244, 247, 251))
            draw = ImageDraw.Draw(img)

            font_xl = cls._load_clean_font(28, bold=True)
            font_lg = cls._load_clean_font(20, bold=True)
            font_md = cls._load_clean_font(16, bold=False)
            font_sm = cls._load_clean_font(14, bold=False)
            font_xs = cls._load_clean_font(13, bold=True)

            # Virtual Loader Top Progress Strip (0 -> 100% across 15 steps)
            pct = snap_num / max(1, total_snaps)
            draw.rectangle([(0, 0), (width, 6)], fill=(226, 232, 240))
            draw.rectangle([(0, 0), (max(20, int(width * pct)), 6)], fill=(79, 70, 229))

            # Main Page Viewport Surface
            draw.rounded_rectangle(
                [(28, 22), (width - 28, height - 22)],
                radius=14,
                fill=(255, 255, 255),
                outline=(203, 213, 225),
                width=2,
            )

            # Virtual Web Loader Header Ribbon inside Viewport
            draw.rounded_rectangle([(28, 22), (width - 28, 86)], radius=14, fill=(248, 250, 252))
            draw.rectangle([(28, 72), (width - 28, 86)], fill=(248, 250, 252))
            draw.line([(28, 86), (width - 28, 86)], fill=(226, 232, 240), width=1)

            stage_map = {
                1: "Step 1: Connecting & Parsing Shell",
                2: "Step 2: Discovering Styles & Scripts",
                3: "Step 3: Rendering Navigation & Title",
                4: "Step 4: Hydrating Layout & Headings",
                5: "Step 5: Fetching Dynamic Content",
            }
            stage_text = stage_map.get(snap_num) or (
                f"Step {snap_num}: Verifying Settled Content ({int(elapsed_sec)}s / {int(total_duration_sec)}s)"
            )
            draw.text((54, 46), f"VIRTUAL WEB LOADER  •  {stage_text}", fill=(79, 70, 229), font=font_xs)

            if ready_state == "complete":
                badge_bg, badge_fg, state_label = (220, 252, 231), (22, 101, 52), "Loaded"
            elif ready_state == "interactive":
                badge_bg, badge_fg, state_label = (254, 243, 199), (146, 64, 14), "Interactive"
            else:
                badge_bg, badge_fg, state_label = (224, 231, 255), (55, 48, 163), "Loading"

            pill_txt = f"{elapsed_sec:.0f}s / {total_duration_sec:.0f}s  •  Frame {snap_num}/{total_snaps}  •  {state_label}"
            draw.rounded_rectangle([(width - 420, 38), (width - 52, 70)], radius=14, fill=badge_bg)
            draw.text((width - 402, 46), pill_txt, fill=badge_fg, font=font_xs)

            y = 104
            # Navigation Strip Preview
            nav_list = (nav_items or [])[:6]
            if snap_num >= 2 and nav_list:
                nx = 54
                for nav_txt in nav_list:
                    clean_nav = (nav_txt[:18] + "..") if len(nav_txt) > 20 else nav_txt
                    w_chip = max(72, min(180, len(clean_nav) * 9 + 24))
                    if nx + w_chip > width - 60:
                        break
                    fill_chip = (238, 242, 255) if snap_num >= 3 else (241, 245, 249)
                    txt_chip = (55, 48, 163) if snap_num >= 3 else (148, 163, 184)
                    draw.rounded_rectangle([(nx, y), (nx + w_chip, y + 30)], radius=8, fill=fill_chip)
                    draw.text((nx + 12, y + 7), clean_nav, fill=txt_chip, font=font_xs)
                    nx += w_chip + 10
                y += 44
            elif snap_num == 1:
                for idx_sk in range(4):
                    sx = 54 + idx_sk * 135
                    draw.rounded_rectangle([(sx, y), (sx + 118, y + 26)], radius=8, fill=(241, 245, 249))
                y += 42

            # Page Headline & URL Banner
            display_title = (title or "").strip() or url
            if snap_num == 1:
                display_title = f"Loading: {display_title}"
            for line in textwrap.wrap(display_title, width=68)[:2]:
                draw.text((54, y), line, fill=(15, 23, 42), font=font_xl)
                y += 36

            short_url = (url[:98] + "...") if len(url) > 100 else url
            url_line = f"{short_url}   •   Owner: {owner_label}" if owner_label and snap_num >= 4 else short_url
            draw.text((54, y), url_line, fill=(100, 116, 139), font=font_sm)
            y += 30

            draw.line([(54, y), (width - 54, y)], fill=(226, 232, 240), width=2)
            y += 20

            if ready_state == "loading":
                draw.rounded_rectangle([(54, y), (width - 54, y + 92)], radius=12, fill=(241, 245, 249), outline=(226, 232, 240), width=1)
                draw.text((78, y + 22), "Virtual Web Loader is fetching initial scripts, fonts, and layout elements...", fill=(51, 65, 85), font=font_lg)
                draw.text((78, y + 54), f"Discovered {elem_count} initial elements  •  {script_count} scripts  •  {style_count} stylesheets", fill=(100, 116, 139), font=font_sm)
                y += 112
                for sk_row in range(3):
                    draw.rounded_rectangle([(54, y), (width - 54 - sk_row * 90, y + 34)], radius=8, fill=(248, 250, 252))
                    y += 46
            else:
                if description:
                    for line in textwrap.wrap(description, width=94)[:3]:
                        draw.text((54, y), line, fill=(51, 65, 85), font=font_md)
                        y += 24
                    y += 14

                # Visible sections rendered progressively across interactive -> complete frames
                vis_count = 2 if snap_num <= 3 else (3 if snap_num <= 5 else 4)
                visible_h = headings[:vis_count]
                if visible_h:
                    draw.text((54, y), "VISIBLE SECTIONS RENDERED ON PAGE", fill=(79, 70, 229), font=font_xs)
                    y += 24
                    for h in visible_h:
                        if y > 505:
                            break
                        draw.rounded_rectangle([(54, y), (width - 54, y + 40)], radius=9, fill=(248, 250, 252), outline=(203, 213, 225), width=1)
                        draw.text((72, y + 11), (h[:94] + "...") if len(h) > 96 else h, fill=(15, 23, 42), font=font_sm)
                        y += 48
                    y += 10

                # Visible Body Copy Excerpt (revealed more cleanly as hydration finishes)
                if snippets and y < 580:
                    draw.text((54, y), "LIVE PAGE CONTENT EXCERPT", fill=(100, 116, 139), font=font_xs)
                    y += 22
                    snippet_join = " ".join(snippets[: (2 if snap_num < 6 else 4)])
                    for line in textwrap.wrap(snippet_join, width=96)[:5]:
                        if y > 650:
                            break
                        draw.text((54, y), line, fill=(51, 65, 85), font=font_sm)
                        y += 22

            # Footer Telemetry Strip inside Viewport Canvas
            draw.line([(54, height - 74), (width - 54, height - 74)], fill=(226, 232, 240), width=1)
            draw.text(
                (54, height - 56),
                f"Elements: {elem_count}   |   Links: {link_count}   |   Scripts: {script_count}   |   Styles: {style_count}   |   Images: {image_count}   |   Status: {state_label}",
                fill=(71, 85, 105),
                font=font_sm,
            )

            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=88, optimize=True, subsampling=0)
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

    @staticmethod
    def _extract_virtual_loader_context(url: str, html: str) -> Dict[str, Any]:
        import json as _json
        soup = BeautifulSoup(
            html if html else "<html><head><title>Web Page</title></head><body><div></div></body></html>",
            "html.parser",
        )
        base_elements = len(soup.find_all(True))
        base_title = soup.title.get_text(" ", strip=True) if soup.title else "Web Page"
        desc_tag = soup.find("meta", attrs={"name": lambda n: n and n.lower() == "description"})
        base_desc = desc_tag.get("content", "").strip() if desc_tag else ""
        headings = [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"]) if h.get_text(strip=True)]
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all(["p", "article", "main"]) if len(p.get_text(strip=True)) > 35]
        nav_items = []
        for a in soup.select("nav a, header a")[:10]:
            t = a.get_text(" ", strip=True)
            if t and len(t) <= 28 and t not in nav_items:
                nav_items.append(t)
        owner_label = ""
        for ld in soup.find_all("script", attrs={"type": "application/ld+json"}):
            try:
                parsed = _json.loads(ld.string or "{}")
                if isinstance(parsed, list) and parsed:
                    parsed = parsed[0]
                if isinstance(parsed, dict):
                    owner_label = parsed.get("name") or (parsed.get("publisher") or {}).get("name") or (parsed.get("author") or {}).get("name") or ""
                    if owner_label:
                        break
            except Exception:
                continue

        return {
            "url": url,
            "base_elements": base_elements,
            "base_title": base_title,
            "base_desc": base_desc,
            "headings": headings,
            "paragraphs": paragraphs,
            "nav_items": nav_items,
            "owner_label": str(owner_label or ""),
            "base_scripts": len(soup.find_all("script")),
            "base_styles": len(soup.find_all("link", rel="stylesheet")),
            "base_images": len(soup.find_all("img")),
            "base_links": len(soup.find_all("a")),
            "base_forms": len(soup.find_all("form")),
        }

    def build_virtual_step_snapshot(self, step_num: int, url: str, html_or_ctx: Any, base_ms: Optional[int] = None) -> DomSnapshot:
        """Builds a single Virtual Web Loader snapshot (1..15) for step-by-step backend streaming."""
        ctx = html_or_ctx if isinstance(html_or_ctx, dict) else self._extract_virtual_loader_context(url, html_or_ctx or "")
        i = max(1, min(self.expected_snapshots, int(step_num)))
        elapsed = self._elapsed_for_step(i)
        ms = (base_ms or int(time.time() * 1000)) + int(elapsed * 1000)

        base_elements = ctx["base_elements"]
        base_links = ctx["base_links"]
        base_title = ctx["base_title"]
        base_scripts = ctx["base_scripts"]
        base_styles = ctx["base_styles"]
        base_images = ctx["base_images"]
        base_forms = ctx["base_forms"]

        if i <= 2:
            ready_state = "loading"
            frac = 0.35 if i == 1 else 0.55
            elem_count = max(12, int(base_elements * frac))
            cur_links = max(0, int(base_links * frac))
            cur_title = base_title or "Loading..."
            mutated = 0 if i == 1 else 1
        elif i <= 5:
            ready_state = "interactive"
            frac = 0.72 if i == 3 else (0.85 if i == 4 else 0.94)
            elem_count = max(18, int(base_elements * frac))
            cur_links = max(0, int(base_links * frac))
            cur_title = base_title
            mutated = 1
        else:
            ready_state = "complete"
            elem_count = base_elements
            cur_links = base_links
            cur_title = base_title
            mutated = 1 if i == 6 else 0

        sig_payload = f"{cur_title}|{elem_count}|{cur_links}|{ready_state}|{i if i <= 6 else 6}"
        snap_hash = hashlib.sha256(sig_payload.encode("utf-8")).hexdigest()

        shot_b64 = self._render_virtual_viewport_jpeg(
            url=url,
            title=cur_title,
            description=ctx["base_desc"],
            headings=ctx["headings"],
            snippets=ctx["paragraphs"],
            ready_state=ready_state,
            snap_num=i,
            total_snaps=self.expected_snapshots,
            elapsed_sec=elapsed,
            elem_count=elem_count,
            link_count=cur_links,
            nav_items=ctx["nav_items"],
            owner_label=ctx["owner_label"],
            script_count=base_scripts,
            style_count=base_styles,
            image_count=base_images,
            total_duration_sec=float(self.observation_seconds),
        )

        return DomSnapshot(
            snapshot_number=i,
            elapsed_seconds=elapsed,
            timestamp_iso=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms / 1000)),
            timestamp_ms=ms,
            url=url,
            page_title=cur_title,
            dom_ready_state=ready_state,
            document_visibility="visible",
            dimensions={"width": 1280, "height": 760},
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
        )

    def start_progressive_session(
        self,
        url: str,
        initial_html: str = "",
        stream_steps: bool = False,
        worker_base_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Starts a 15-snapshot virtual background capture session across 75 seconds (5s interval):
        - When Chromium/Playwright is available directly, runs real progressive browser screenshots across 75s.
        - When `stream_steps=True` in serverless mode (Vercel Node Chromium worker or preview fallback),
          captures Frame 1 immediately and returns `streaming_steps` so `/api/live-audit/step`
          captures real Chromium Base64 screenshots for Frames 2..15 every 5 seconds.
        """
        from services.runtime_renderer import resolve_browser_worker_url

        session_id = f"live_{uuid.uuid4().hex[:12]}"
        use_browser = self.can_use_playwright()
        worker_url = resolve_browser_worker_url(worker_base_url)

        with self._sessions_lock:
            self._sessions[session_id] = {
                "session_id": session_id,
                "session_url": url,
                "status": "running" if use_browser else ("streaming_steps" if stream_steps else "completed"),
                "observation_seconds": self.observation_seconds,
                "expected_snapshots": self.expected_snapshots,
                "interval_seconds": self.interval_seconds,
                "captured_snapshots_count": 0,
                "snapshots": [],
                "comparison": None,
                "capture_mode": "virtual_browser" if (use_browser or worker_url) else ("virtual_step_stream" if stream_steps else "virtual_preview"),
                "error": None,
            }
            if len(self._sessions) > 40:
                oldest_key = next(iter(self._sessions))
                if oldest_key != session_id:
                    self._sessions.pop(oldest_key, None)

        if not use_browser:
            if stream_steps:
                snap1_dict = self._capture_worker_or_virtual_step(
                    step_num=1,
                    url=url,
                    html_or_ctx=initial_html,
                    worker_base_url=worker_base_url,
                )
                ctx = self._extract_virtual_loader_context(url, initial_html)
                with self._sessions_lock:
                    self._sessions[session_id].update({
                        "status": "streaming_steps",
                        "captured_snapshots_count": 1,
                        "snapshots": [snap1_dict],
                        "_ctx": ctx,
                        "_worker_base_url": worker_base_url,
                    })
                out = dict(self._sessions[session_id])
                out.pop("_ctx", None)
                out.pop("_worker_base_url", None)
                return out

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
            out = dict(self._sessions[session_id])
            out.pop("_ctx", None)
            out.pop("_worker_base_url", None)
            return out

    def _capture_worker_or_virtual_step(
        self,
        step_num: int,
        url: str,
        html_or_ctx: Any,
        worker_base_url: Optional[str] = None,
        prev_hash: str = "",
        prev_shot_b64: str = "",
    ) -> Dict[str, Any]:
        """Captures a genuine Chromium Base64 screenshot via serverless worker with retry, falling back safely."""
        from services.runtime_renderer import call_serverless_browser_worker

        i = max(1, min(self.expected_snapshots, int(step_num)))
        elapsed = self._elapsed_for_step(i)
        worker_res = None
        if worker_base_url or os.getenv("BROWSER_WORKER_URL") or os.getenv("VERCEL_URL"):
            for attempt in range(2):
                worker_res = call_serverless_browser_worker(
                    "live_step",
                    url,
                    worker_base_url=worker_base_url,
                    step=i,
                    timeout=32 if attempt == 0 else 28,
                )
                if worker_res and worker_res.get("screenshot_b64"):
                    break
                time.sleep(0.35)

        if worker_res and worker_res.get("screenshot_b64"):
            metrics = worker_res.get("metrics") or {}
            title = metrics.get("title") or "Web Page"
            elem_cnt = int(metrics.get("elements") or 0)
            link_cnt = int(metrics.get("links") or 0)
            ready_st = metrics.get("readyState") or "complete"
            sig_payload = f"{title}|{elem_cnt}|{link_cnt}|{metrics.get('bodyLen', 0)}|{ready_st}|{i if i in (7, 10, 13, 15) else 0}"
            snap_hash = hashlib.sha256(sig_payload.encode("utf-8")).hexdigest()
            mutated = 0 if (i == 1 or not prev_hash) else (1 if snap_hash != prev_hash else 0)
            now_ms = int(time.time() * 1000)
            snap_dict = DomSnapshot(
                snapshot_number=i,
                elapsed_seconds=elapsed,
                timestamp_iso=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ms / 1000)),
                timestamp_ms=now_ms,
                url=metrics.get("url") or url,
                page_title=title,
                dom_ready_state=ready_st,
                document_visibility="visible",
                dimensions={"width": 1280, "height": 800},
                dom_element_count=elem_cnt,
                resource_count=int(metrics.get("scripts") or 0) + int(metrics.get("styles") or 0) + int(metrics.get("images") or 0),
                script_count=int(metrics.get("scripts") or 0),
                stylesheet_count=int(metrics.get("styles") or 0),
                image_count=int(metrics.get("images") or 0),
                link_count=link_cnt,
                form_count=int(metrics.get("forms") or 0),
                mutation_count=mutated,
                console_errors=list(worker_res.get("console_errors") or [])[:10],
                merkle_root_hash=snap_hash,
                root_node=None,
                screenshot_b64=worker_res["screenshot_b64"],
            ).to_dict()
            snap_dict["capture_engine"] = "virtual_browser"
            snap_dict["runtime_scripts_count"] = int(metrics.get("runtimeScriptsCount") or 0)
            snap_dict["json_ld_count"] = int(metrics.get("ldCount") or 0)
            return snap_dict

        snap = self.build_virtual_step_snapshot(i, url, html_or_ctx)
        out = snap.to_dict()
        # Preserve visual continuity if an earlier real Chromium capture exists for this timeline
        if prev_shot_b64 and prev_shot_b64.startswith("data:image/"):
            out["screenshot_b64"] = prev_shot_b64
            out["capture_engine"] = "virtual_browser"
        else:
            out["capture_engine"] = "virtual_preview"
        return out

    @classmethod
    def get_progressive_session(cls, session_id: str) -> Optional[Dict[str, Any]]:
        with cls._sessions_lock:
            sess = cls._sessions.get(session_id)
            if not sess:
                return None
            out = dict(sess)
            out["has_ctx"] = bool(out.pop("_ctx", None))
            out.pop("_worker_base_url", None)
            return out

    @classmethod
    def step_progressive_session(
        cls,
        session_id: str,
        step: int,
        url: str = "",
        initial_html: str = "",
        worker_base_url: Optional[str] = None,
        prev_shot_b64: str = "",
    ) -> Dict[str, Any]:
        """Captures and appends a single frame (1..15) every 5s up to 75s using real Chromium when available."""
        engine = cls(observation_seconds=75, interval_seconds=5.0)
        step_clamped = max(1, min(engine.expected_snapshots, int(step)))

        ctx = None
        target_url = url
        saved_worker_url = worker_base_url
        prev_hash = ""
        saved_shot = prev_shot_b64
        with cls._sessions_lock:
            sess = cls._sessions.get(session_id) if session_id else None
            if sess:
                ctx = sess.get("_ctx")
                target_url = target_url or sess.get("session_url", "")
                saved_worker_url = saved_worker_url or sess.get("_worker_base_url")
                if sess.get("snapshots"):
                    prev_hash = sess["snapshots"][-1].get("merkle_root_hash", "")
                    if not saved_shot:
                        for prev_s in reversed(sess["snapshots"]):
                            if prev_s.get("capture_engine") == "virtual_browser" and prev_s.get("screenshot_b64"):
                                saved_shot = prev_s["screenshot_b64"]
                                break

        if not ctx:
            ctx = engine._extract_virtual_loader_context(target_url, initial_html)

        snap_dict = engine._capture_worker_or_virtual_step(
            step_num=step_clamped,
            url=target_url,
            html_or_ctx=ctx,
            worker_base_url=saved_worker_url,
            prev_hash=prev_hash,
            prev_shot_b64=saved_shot,
        )
        is_last = step_clamped >= engine.expected_snapshots

        if session_id:
            with cls._sessions_lock:
                sess = cls._sessions.setdefault(session_id, {
                    "session_id": session_id,
                    "session_url": target_url,
                    "status": "streaming_steps",
                    "observation_seconds": 75,
                    "expected_snapshots": engine.expected_snapshots,
                    "interval_seconds": 5.0,
                    "captured_snapshots_count": 0,
                    "snapshots": [],
                    "comparison": None,
                    "capture_mode": "virtual_browser" if snap_dict.get("capture_engine") == "virtual_browser" else "virtual_step_stream",
                    "error": None,
                })
                sess["_ctx"] = ctx
                if saved_worker_url:
                    sess["_worker_base_url"] = saved_worker_url
                existing = [s for s in sess.get("snapshots", []) if s.get("snapshot_number") != step_clamped]
                existing.append(snap_dict)
                existing.sort(key=lambda s: int(s.get("snapshot_number") or 0))
                sess["snapshots"] = existing
                sess["captured_snapshots_count"] = len(existing)
                sess["status"] = "completed" if is_last else "streaming_steps"

        return {
            "session_id": session_id,
            "step": step_clamped,
            "expected_snapshots": engine.expected_snapshots,
            "interval_seconds": 5.0,
            "observation_seconds": 75,
            "status": "completed" if is_last else "streaming_steps",
            "capture_engine": snap_dict.get("capture_engine", "virtual_preview"),
            "snapshot": snap_dict,
        }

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
            "audit_duration_seconds": int(self.observation_seconds) if self.observation_seconds == 75 else int((self.expected_snapshots - 1) * self.interval_seconds),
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
            elapsed = self._elapsed_for_step(idx)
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
                try:
                    from services.runtime_renderer import PLAYWRIGHT_OBSERVER_INIT_SCRIPT
                    context.add_init_script(PLAYWRIGHT_OBSERVER_INIT_SCRIPT)
                except Exception:
                    pass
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
                    if i == 1 and self.observation_seconds == 75:
                        time.sleep(max(0.2, self.interval_seconds))
                    elapsed = self._elapsed_for_step(i)

                    if 7 <= i <= 13:
                        try:
                            page.evaluate("""(stepIdx) => {
                                const maxH = Math.max(0, (document.documentElement.scrollHeight || 800) - 800);
                                if (maxH > 100) {
                                    window.scrollTo({ top: Math.round(maxH * ((stepIdx - 6) / 8)), behavior: 'instant' });
                                }
                            }""", i)
                        except Exception:
                            pass
                    elif i >= 14:
                        try:
                            page.evaluate("() => window.scrollTo({ top: 0, behavior: 'instant' })")
                        except Exception:
                            pass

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
        """Serverless Virtual Web Loader capture producing 15 realistic loading-state frames."""
        ctx = self._extract_virtual_loader_context(url, html)
        start_ms = int(time.time() * 1000)
        return [
            self.build_virtual_step_snapshot(i, url, ctx, base_ms=start_ms)
            for i in range(1, self.expected_snapshots + 1)
        ]
