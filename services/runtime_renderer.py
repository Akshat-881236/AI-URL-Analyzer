"""
services/runtime_renderer.py
============================
Executes client-side JavaScript in a virtual headless browser (Playwright Chromium,
remote CDP endpoint, or serverless Node Chromium worker) to capture runtime-loaded
metadata (title, meta description, Open Graph, Twitter cards), runtime-added scripts,
and runtime-injected JSON-LD schemas via MutationObserver + static-vs-runtime diffing.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import time
import urllib.parse
from typing import Any, Dict, List, Optional, Set
import requests

from bs4 import BeautifulSoup

logger = logging.getLogger("ai_url_analyzer.runtime_renderer")


PLAYWRIGHT_OBSERVER_INIT_SCRIPT = """(() => {
  if (window.__aiuaRuntimeObserver) return;
  const obsState = {
    startedAt: Date.now(),
    initialCaptured: false,
    staticScriptSigs: new Set(),
    staticLdSigs: new Set(),
    runtimeAddedScripts: [],
    runtimeAddedLd: [],
    mutationsCount: 0
  };
  const sigScript = (el) => {
    const src = el.getAttribute("src") || "";
    if (src) return "src:" + src.trim();
    const txt = (el.textContent || "").trim().slice(0, 120);
    return "inline:" + txt.length + ":" + txt;
  };
  const sigLd = (el) => "ld:" + (el.textContent || "").trim().slice(0, 200);
  const captureBaseline = () => {
    if (obsState.initialCaptured) return;
    obsState.initialCaptured = true;
    document.querySelectorAll("script").forEach((s) => {
      const t = (s.getAttribute("type") || "").toLowerCase();
      if (t.includes("ld+json")) obsState.staticLdSigs.add(sigLd(s));
      else obsState.staticScriptSigs.add(sigScript(s));
    });
  };
  const inspectNode = (node) => {
    if (!node || node.nodeType !== 1) return;
    const tag = (node.tagName || "").toLowerCase();
    if (tag === "script") {
      const t = (node.getAttribute("type") || "").toLowerCase();
      if (t.includes("ld+json")) {
        const key = sigLd(node);
        if (obsState.initialCaptured && !obsState.staticLdSigs.has(key)) {
          obsState.runtimeAddedLd.push({ raw: (node.textContent || "").trim(), added_at_ms: Date.now() - obsState.startedAt });
        }
      } else {
        const key = sigScript(node);
        if (obsState.initialCaptured && !obsState.staticScriptSigs.has(key)) {
          const src = node.getAttribute("src") || "";
          obsState.runtimeAddedScripts.push({
            src: src ? new URL(src, window.location.href).toString() : "",
            is_inline: !src,
            script_type: node.getAttribute("type") || "text/javascript",
            async: node.hasAttribute("async"),
            defer: node.hasAttribute("defer"),
            inline_preview: src ? "" : (node.textContent || "").trim().slice(0, 140),
            added_at_ms: Date.now() - obsState.startedAt
          });
        }
      }
    } else if (node.querySelectorAll) {
      node.querySelectorAll("script").forEach(inspectNode);
    }
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", captureBaseline, { once: true });
  } else {
    captureBaseline();
  }
  try {
    const mo = new MutationObserver((muts) => {
      obsState.mutationsCount += muts.length;
      for (const m of muts) {
        if (m.type === "childList" && m.addedNodes) m.addedNodes.forEach(inspectNode);
      }
    });
    mo.observe(document.documentElement, { childList: true, subtree: true });
  } catch (_) {}
  window.__aiuaRuntimeObserver = obsState;
})();"""


def _browser_worker_secret() -> str:
    return (
        os.getenv("AIUA_BROWSER_SECRET")
        or os.getenv("AUDIT_TOKEN_SECRET")
        or os.getenv("SECRET_KEY")
        or "ai-url-analyzer-dpgnotes-bridge-secret-2026"
    )


def build_worker_auth_headers(url: str) -> Dict[str, str]:
    ts = str(int(time.time()))
    msg = f"{url}|{ts}".encode("utf-8")
    sig = hmac.new(_browser_worker_secret().encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return {
        "Content-Type": "application/json",
        "x-aiua-browser-ts": ts,
        "x-aiua-browser-sig": sig,
    }


def resolve_browser_worker_url(explicit_base: Optional[str] = None) -> Optional[str]:
    direct = (os.getenv("BROWSER_WORKER_URL") or "").strip()
    if direct:
        return direct
    if explicit_base:
        base = explicit_base.rstrip("/")
        if base.startswith("https://") or (base.startswith("http://") and "vercel.app" in base):
            return f"{base}/api/browser"
        if os.getenv("VERCEL") and base.startswith("http"):
            return f"{base}/api/browser"
    prod_host = (os.getenv("VERCEL_PROJECT_PRODUCTION_URL") or os.getenv("VERCEL_URL") or "").strip()
    if prod_host:
        scheme = "https://" if not prod_host.startswith("http") else ""
        return f"{scheme}{prod_host.rstrip('/')}/api/browser"
    return None


def call_serverless_browser_worker(
    action: str,
    url: str,
    worker_base_url: Optional[str] = None,
    step: int = 1,
    wait_ms: int = 4500,
    timeout: int = 18,
) -> Optional[Dict[str, Any]]:
    endpoint = resolve_browser_worker_url(worker_base_url)
    if not endpoint:
        return None
    try:
        headers = build_worker_auth_headers(url)
        resp = requests.post(
            endpoint,
            json={"action": action, "url": url, "step": step, "waitMs": wait_ms},
            headers=headers,
            timeout=timeout,
        )
        if resp.ok:
            data = resp.json()
            if isinstance(data, dict) and data.get("success"):
                return data
    except Exception as exc:
        logger.debug(f"Serverless browser worker ({endpoint}) fallback note: {exc}")
    return None


def _script_signature(tag: Any, base_url: str) -> str:
    src = (tag.get("src") or "").strip()
    if src:
        return f"src:{urllib.parse.urljoin(base_url, src)}"
    txt = (tag.string or tag.get_text() or "").strip()
    digest = hashlib.sha256(txt.encode("utf-8", errors="ignore")).hexdigest()[:16]
    return f"inline:{len(txt)}:{digest}"


def _json_ld_signature(raw_text: str) -> str:
    clean = (raw_text or "").strip()
    if not clean:
        return ""
    try:
        parsed = json.loads(clean)
        norm = json.dumps(parsed, sort_keys=True, separators=(",", ":"))
    except Exception:
        norm = re.sub(r"\s+", " ", clean)
    return hashlib.sha256(norm.encode("utf-8", errors="ignore")).hexdigest()


def extract_meta_snapshot(html: str, base_url: str) -> Dict[str, Any]:
    soup = BeautifulSoup(html or "", "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    desc_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    desc = desc_tag.get("content", "").strip() if desc_tag else ""
    canonical_tag = soup.find("link", attrs={"rel": lambda r: r and any(str(x).lower() == "canonical" for x in (r if isinstance(r, list) else [r]))})
    canonical = urllib.parse.urljoin(base_url, canonical_tag.get("href", "").strip()) if canonical_tag and canonical_tag.get("href") else ""

    og_meta: Dict[str, str] = {}
    twitter_meta: Dict[str, str] = {}
    for m in soup.find_all("meta"):
        prop = (m.get("property") or "").strip().lower()
        name = (m.get("name") or "").strip().lower()
        content = (m.get("content") or "").strip()
        if not content:
            continue
        key = prop or name
        if key.startswith("og:"):
            og_meta[key] = content
        elif key.startswith("twitter:") or (name.startswith("twitter:")):
            twitter_meta[name if name.startswith("twitter:") else key] = content

    return {
        "title": title,
        "description": desc,
        "canonical_url": canonical,
        "og": og_meta,
        "twitter": twitter_meta,
    }


def compute_runtime_diffs(
    static_html: str,
    rendered_html: str,
    base_url: str,
    observer_scripts: Optional[List[Dict[str, Any]]] = None,
    observer_ld: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    r"""
    Standard Static-vs-Runtime Set-Difference Algorithm (S_runtime \ S_static) union Observer log:
    Identifies exact runtime-added <script> elements and runtime-injected JSON-LD blocks.
    """
    base_host = urllib.parse.urlparse(base_url).netloc.lower()
    st_soup = BeautifulSoup(static_html or "", "html.parser")
    rt_soup = BeautifulSoup(rendered_html or static_html or "", "html.parser")

    static_script_sigs: Set[str] = set()
    static_scripts_count = 0
    for s in st_soup.find_all("script"):
        stype = (s.get("type") or "").lower()
        if "ld+json" in stype:
            continue
        static_scripts_count += 1
        static_script_sigs.add(_script_signature(s, base_url))

    observer_src_set = {str(item.get("src") or "").strip() for item in (observer_scripts or []) if item.get("src")}
    observer_inline_previews = [str(item.get("inline_preview") or "").strip() for item in (observer_scripts or []) if item.get("inline_preview")]

    scripts_list: List[Dict[str, Any]] = []
    runtime_added_scripts: List[Dict[str, Any]] = []
    seen_script_keys: Set[str] = set()

    for idx, s in enumerate(rt_soup.find_all("script"), start=1):
        stype = (s.get("type") or "").strip()
        if "ld+json" in stype.lower():
            continue
        sig = _script_signature(s, base_url)
        src_attr = (s.get("src") or "").strip()
        abs_src = urllib.parse.urljoin(base_url, src_attr) if src_attr else ""
        txt = (s.string or s.get_text() or "").strip()
        load_strategy = "async" if s.has_attr("async") else ("defer" if s.has_attr("defer") or stype.lower() == "module" else ("inline" if not abs_src else "sync"))
        origin = "Inline" if not abs_src else ("Same-Origin" if urllib.parse.urlparse(abs_src).netloc.lower() == base_host else "Third-Party")

        added_by_diff = sig not in static_script_sigs
        added_by_obs = bool(
            (abs_src and abs_src in observer_src_set)
            or (not abs_src and txt and any(txt.startswith(p) for p in observer_inline_previews))
        )
        added_at_runtime = added_by_diff or added_by_obs
        entry = {
            "index": idx,
            "src": abs_src,
            "is_inline": not bool(abs_src),
            "script_type": stype or "text/javascript",
            "origin": origin,
            "load_strategy": load_strategy,
            "async": bool(s.has_attr("async")),
            "defer": bool(s.has_attr("defer")),
            "inline_preview": "" if abs_src else txt[:140],
            "added_at_runtime": added_at_runtime,
            "detection_source": "runtime_diff_observer" if (added_by_diff and added_by_obs) else ("mutation_observer" if added_by_obs else ("runtime_diff" if added_by_diff else "static_html")),
        }
        scripts_list.append(entry)
        dedup_k = abs_src or sig
        if added_at_runtime and dedup_k not in seen_script_keys:
            seen_script_keys.add(dedup_k)
            runtime_added_scripts.append(entry)

    # JSON-LD Static vs Runtime Diff
    static_ld_sigs: Set[str] = set()
    static_ld_count = 0
    for ld in st_soup.find_all("script", type=lambda t: t and "ld+json" in t.lower()):
        raw = (ld.string or ld.get_text() or "").strip()
        sig = _json_ld_signature(raw)
        if sig:
            static_ld_count += 1
            static_ld_sigs.add(sig)

    obs_ld_sigs = {_json_ld_signature(str(item.get("raw") or "")) for item in (observer_ld or []) if item.get("raw")}

    ld_blocks: List[Dict[str, Any]] = []
    runtime_added_ld: List[Dict[str, Any]] = []

    for idx, ld in enumerate(rt_soup.find_all("script", type=lambda t: t and "ld+json" in t.lower()), start=1):
        raw = (ld.string or ld.get_text() or "").strip()
        if not raw:
            continue
        sig = _json_ld_signature(raw)
        added_at_runtime = (sig not in static_ld_sigs) or (sig in obs_ld_sigs)
        schema_types: List[str] = []
        names: List[str] = []
        links: List[str] = []
        valid_json = False
        try:
            parsed = json.loads(raw)
            valid_json = True
            items = parsed.get("@graph", []) if isinstance(parsed, dict) and isinstance(parsed.get("@graph"), list) else (parsed if isinstance(parsed, list) else [parsed])
            for ent in items:
                if not isinstance(ent, dict):
                    continue
                t = ent.get("@type")
                if isinstance(t, list):
                    schema_types.extend(str(x) for x in t)
                elif t:
                    schema_types.append(str(t))
                if ent.get("name") or ent.get("headline"):
                    names.append(str(ent.get("name") or ent.get("headline"))[:100])
                for k_url in ("url", "mainEntityOfPage", "sameAs"):
                    v = ent.get(k_url)
                    if isinstance(v, str) and v.startswith("http"):
                        links.append(v)
                    elif isinstance(v, list):
                        links.extend(str(u) for u in v if isinstance(u, str) and u.startswith("http"))
        except Exception:
            pass

        block_info = {
            "index": idx,
            "schema_types": list(dict.fromkeys(schema_types)) or ["StructuredEntity"],
            "names": list(dict.fromkeys(names))[:4],
            "links": list(dict.fromkeys(links))[:6],
            "valid_json": valid_json,
            "byte_length": len(raw.encode("utf-8")),
            "source": "runtime_injected" if added_at_runtime else "static_html",
            "added_at_runtime": added_at_runtime,
        }
        ld_blocks.append(block_info)
        if added_at_runtime:
            runtime_added_ld.append(block_info)

    return {
        "runtime_scripts": {
            "total_static_scripts": static_scripts_count,
            "total_runtime_scripts": len(scripts_list),
            "runtime_added_count": len(runtime_added_scripts),
            "dynamic_external_count": sum(1 for x in runtime_added_scripts if not x["is_inline"]),
            "dynamic_inline_count": sum(1 for x in runtime_added_scripts if x["is_inline"]),
            "runtime_added_scripts": runtime_added_scripts[:40],
            "all_scripts": scripts_list[:60],
        },
        "runtime_json_ld": {
            "total_static_ld": static_ld_count,
            "total_runtime_ld": len(ld_blocks),
            "runtime_added_count": len(runtime_added_ld),
            "blocks": ld_blocks[:25],
            "runtime_added_blocks": runtime_added_ld[:25],
        },
    }


class RuntimeRenderer:
    """Renders dynamic SPAs / Firestore-backed pages in a real virtual browser context."""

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
    def render(
        cls,
        url: str,
        static_html: str = "",
        wait_seconds: float = 4.5,
        worker_base_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Loads the target URL in a headless virtual browser (Playwright locally/CDP
        or Vercel Node Chromium worker), tracks MutationObserver script/JSON-LD injection,
        and returns rendered HTML alongside exact static-vs-runtime diffs.
        """
        static_meta = extract_meta_snapshot(static_html or "", url)
        static_diffs = compute_runtime_diffs(static_html or "", static_html or "", url)

        result: Dict[str, Any] = {
            "runtime_rendered": False,
            "capture_engine": "static_html",
            "rendered_html": static_html,
            "static_html": static_html,
            "static_title": static_meta["title"],
            "runtime_title": static_meta["title"],
            "static_description": static_meta["description"],
            "runtime_description": static_meta["description"],
            "static_meta": static_meta,
            "runtime_meta": static_meta,
            "static_ld_count": static_diffs["runtime_json_ld"]["total_static_ld"],
            "runtime_ld_count": static_diffs["runtime_json_ld"]["total_runtime_ld"],
            "title_changed_at_runtime": False,
            "description_changed_at_runtime": False,
            "schemas_added_at_runtime": 0,
            "runtime_scripts": static_diffs["runtime_scripts"],
            "runtime_json_ld": static_diffs["runtime_json_ld"],
            "render_note": "Analyzed initial HTML response.",
        }

        if not cls.should_render_runtime(url, static_html):
            return result

        rendered_html = ""
        observer_scripts: List[Dict[str, Any]] = []
        observer_ld: List[Dict[str, Any]] = []
        capture_engine = "static_html"

        ws_endpoint = os.getenv("BROWSERLESS_WS_ENDPOINT") or os.getenv("PLAYWRIGHT_WS_ENDPOINT")
        playwright_tried = False

        if not os.getenv("VERCEL") or ws_endpoint:
            try:
                from playwright.sync_api import sync_playwright

                playwright_tried = True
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
                    context.add_init_script(PLAYWRIGHT_OBSERVER_INIT_SCRIPT)
                    page = context.new_page()

                    def _handle_route(route):
                        if route.request.resource_type in ("media",):
                            route.abort()
                        else:
                            route.continue_()

                    page.route("**/*", _handle_route)
                    page.goto(url, timeout=22000, wait_until="domcontentloaded")

                    deadline = time.time() + wait_seconds
                    last_sig = None
                    stable_ticks = 0
                    while time.time() < deadline:
                        time.sleep(0.45)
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

                    obs_dump = page.evaluate("""() => {
                        const o = window.__aiuaRuntimeObserver || {};
                        return {
                            runtimeAddedScripts: Array.isArray(o.runtimeAddedScripts) ? o.runtimeAddedScripts : [],
                            runtimeAddedLd: Array.isArray(o.runtimeAddedLd) ? o.runtimeAddedLd : []
                        };
                    }""")
                    observer_scripts = obs_dump.get("runtimeAddedScripts", [])
                    observer_ld = obs_dump.get("runtimeAddedLd", [])
                    rendered_html = page.content()
                    capture_engine = "playwright_chromium"
                    context.close()
                    browser.close()
            except Exception as exc:
                logger.warning(f"Local Playwright runtime render fallback for {url}: {exc}")

        # Fallback to Vercel Node Chromium Serverless Function (/api/browser) when Python Playwright isn't available
        if not rendered_html:
            worker_data = call_serverless_browser_worker(
                "inspect",
                url,
                worker_base_url=worker_base_url,
                wait_ms=int(wait_seconds * 1000),
                timeout=25,
            )
            if worker_data and worker_data.get("rendered_html"):
                rendered_html = worker_data["rendered_html"]
                observer_scripts = worker_data.get("runtime_added_scripts") or []
                observer_ld = [
                    {"raw": b.get("raw", "")}
                    for b in (worker_data.get("all_json_ld") or [])
                    if b.get("added_at_runtime")
                ]
                capture_engine = "serverless_chromium"

        if rendered_html and len(rendered_html) > 100:
            rt_meta = extract_meta_snapshot(rendered_html, url)
            diffs = compute_runtime_diffs(
                static_html,
                rendered_html,
                url,
                observer_scripts=observer_scripts,
                observer_ld=observer_ld,
            )
            result.update({
                "runtime_rendered": True,
                "capture_engine": capture_engine,
                "rendered_html": rendered_html,
                "runtime_title": rt_meta["title"],
                "runtime_description": rt_meta["description"],
                "runtime_meta": rt_meta,
                "runtime_ld_count": diffs["runtime_json_ld"]["total_runtime_ld"],
                "title_changed_at_runtime": bool(rt_meta["title"] and rt_meta["title"] != static_meta["title"]),
                "description_changed_at_runtime": bool(rt_meta["description"] and rt_meta["description"] != static_meta["description"]),
                "schemas_added_at_runtime": diffs["runtime_json_ld"]["runtime_added_count"],
                "runtime_scripts": diffs["runtime_scripts"],
                "runtime_json_ld": diffs["runtime_json_ld"],
                "render_note": "Captured live DOM after JavaScript execution, runtime metadata updates, and script/schema injection.",
            })
        elif not playwright_tried and not result["render_note"]:
            result["render_note"] = "Analyzed initial HTML response."

        return result
