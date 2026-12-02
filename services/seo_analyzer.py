import json
import re
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup


def count_syllables_word(word: str) -> int:
    """Estimates syllable count of an English word using regex rules."""
    word = word.lower().strip()
    if not word:
        return 0
    if len(word) <= 3:
        return 1
    # Remove trailing silent e
    if word.endswith("e") and not word.endswith("le") and not word.endswith("ee"):
        word = word[:-1]
    vowel_groups = re.findall(r"[aeiouy]+", word)
    return max(1, len(vowel_groups))


def calculate_flesch_reading_ease(text: str) -> dict:
    """Calculates Flesch Reading Ease score and interpretation."""
    sentences = re.split(r"[.!?]+", text)
    sentences = [s.strip() for s in sentences if len(s.strip()) > 3]
    words = re.findall(r"\b[a-zA-Z]{2,}\b", text)

    num_sentences = max(1, len(sentences))
    num_words = max(1, len(words))

    total_syllables = sum(count_syllables_word(w) for w in words)

    asl = num_words / num_sentences  # Average Sentence Length
    asw = total_syllables / num_words  # Average Syllables per Word

    score = 206.835 - (1.015 * asl) - (84.6 * asw)
    score = max(0.0, min(100.0, round(score, 1)))

    if score >= 90:
        level = "Very Easy (5th grade)"
    elif score >= 80:
        level = "Easy (6th grade)"
    elif score >= 70:
        level = "Fairly Easy (7th grade)"
    elif score >= 60:
        level = "Standard (8th-9th grade)"
    elif score >= 50:
        level = "Fairly Difficult (10th-12th grade)"
    elif score >= 30:
        level = "Difficult (College)"
    else:
        level = "Very Difficult (Graduate)"

    return {
        "score": score,
        "reading_level": level,
        "sentence_count": num_sentences,
        "word_count": num_words,
        "estimated_reading_time_min": round(num_words / 200, 1)
    }


class SEOAnalyzer:
    """
    Comprehensive On-Page & Technical SEO Auditor.
    Extracts metrics, validates against industry best practices,
    and calculates a deterministic score from 0 to 100 across 5 categories.
    """

    def __init__(self, fetch_data: dict):
        self.fetch_data = fetch_data
        self.html = fetch_data.get("html_content", "")
        self.final_url = fetch_data.get("final_url", "")
        self.submitted_url = fetch_data.get("submitted_url", "")
        self.status_code = fetch_data.get("status_code", 200)
        self.is_https = fetch_data.get("is_https", False)
        self.response_time_ms = fetch_data.get("response_time_ms", 0.0)
        self.redirect_chain = fetch_data.get("redirect_chain", [])
        self.sitemaps = fetch_data.get("sitemaps", [])

        # Parse HTML safely
        self.soup = BeautifulSoup(self.html, "html.parser")

    def analyze(self) -> dict:
        """Runs all audits and compiles comprehensive SEO report."""
        metadata = self._extract_metadata()
        headings = self._extract_headings()
        technical = self._extract_technical()
        images = self._extract_images()
        content = self._extract_content_and_links()
        runtime_rendering = self._extract_runtime_rendering()
        metadata_consistency = self._analyze_metadata_consistency(metadata, runtime_rendering)

        # Run deterministic scoring checks
        checks, category_scores, overall_score = self._compute_scores_and_checks(
            metadata, headings, technical, images, content
        )

        passed_count = sum(1 for c in checks if c["status"] == "passed")
        warning_count = sum(1 for c in checks if c["status"] == "warning")
        failed_count = sum(1 for c in checks if c["status"] == "failed")

        return {
            "summary": {
                "submitted_url": self.submitted_url,
                "final_url": self.final_url,
                "status_code": self.status_code,
                "response_time_ms": self.response_time_ms,
                "is_https": self.is_https,
                "redirect_count": len(self.redirect_chain),
                "redirect_chain": self.redirect_chain,
                "overall_score": overall_score,
                "total_checks": len(checks),
                "passed_checks": passed_count,
                "warning_checks": warning_count,
                "failed_checks": failed_count,
            },
            "category_scores": category_scores,
            "metadata": metadata,
            "metadata_consistency": metadata_consistency,
            "headings": headings,
            "technical": technical,
            "images": images,
            "content_and_links": content,
            "runtime_rendering": runtime_rendering,
            "checks": checks,
        }

    @staticmethod
    def _normalize_compare_tokens(text: str) -> list:
        cleaned = re.sub(r"[^\w\s]", " ", (text or "").lower())
        return [tok for tok in cleaned.split() if len(tok) > 1]

    @classmethod
    def _pair_similarity_pct(cls, a: str, b: str) -> int:
        a_s = (a or "").strip()
        b_s = (b or "").strip()
        if not a_s or not b_s:
            return 0
        if a_s.lower() == b_s.lower():
            return 100
        # Containment (e.g. Title has " — SiteName" suffix while og:title strips it)
        a_low, b_low = a_s.lower(), b_s.lower()
        if a_low in b_low or b_low in a_low:
            shorter, longer = min(len(a_low), len(b_low)), max(1, max(len(a_low), len(b_low)))
            return max(75, min(98, int(round(80 + 20 * (shorter / longer)))))
        ta = set(cls._normalize_compare_tokens(a_s))
        tb = set(cls._normalize_compare_tokens(b_s))
        if not ta or not tb:
            return 0
        inter = len(ta & tb)
        union = len(ta | tb)
        jaccard = inter / max(1, union)
        containment = inter / max(1, min(len(ta), len(tb)))
        return int(round(100 * (0.55 * jaccard + 0.45 * containment)))

    def _analyze_metadata_consistency(self, metadata: dict, runtime_rendering: dict) -> dict:
        """
        Standard Metadata Consistency Algorithm comparing runtime <title>, <meta name='description'>,
        Open Graph (og:*), Twitter Cards (twitter:*), and canonical URLs, plus Static vs Runtime shifts.
        """
        static_html = self.fetch_data.get("static_html_content") or self.html
        static_soup = BeautifulSoup(static_html, "html.parser")
        static_meta = self._extract_metadata(soup_override=static_soup)

        rt_title = metadata.get("title", "")
        rt_desc = metadata.get("description", "")
        og = metadata.get("open_graph") or {}
        tw = metadata.get("twitter_card") or {}

        og_title = og.get("og:title", "")
        tw_title = tw.get("twitter:title", "")
        og_desc = og.get("og:description", "")
        tw_desc = tw.get("twitter:description", "")
        og_url = og.get("og:url", "")
        canon = metadata.get("canonical_url", "")
        og_image = og.get("og:image", "")
        tw_image = tw.get("twitter:image", "")
        tw_card = tw.get("twitter:card", "")

        def _row_status(primary: str, og_v: str, tw_v: str) -> tuple:
            if not primary and not og_v and not tw_v:
                return 0, "Missing", "Neither primary meta tag nor social tags are defined."
            pairs = []
            if primary and og_v:
                pairs.append(self._pair_similarity_pct(primary, og_v))
            if primary and tw_v:
                pairs.append(self._pair_similarity_pct(primary, tw_v))
            if og_v and tw_v and not primary:
                pairs.append(self._pair_similarity_pct(og_v, tw_v))
            if not pairs:
                return (55 if primary else 35), "Partial", "Primary tag exists, but matching Open Graph / Twitter tags are not configured."
            avg_sim = int(round(sum(pairs) / len(pairs)))
            if avg_sim >= 80:
                return avg_sim, "Aligned", "Consistent across SEO, Open Graph, and Twitter tags."
            if avg_sim >= 50:
                return avg_sim, "Partial Match", "Minor wording differences across Search, Open Graph, and Twitter metadata."
            return avg_sim, "Mismatch", "Significant discrepancy between standard meta tags and social card tags."

        title_sim, title_status, title_note = _row_status(rt_title, og_title, tw_title)
        desc_sim, desc_status, desc_note = _row_status(rt_desc, og_desc, tw_desc)

        # Canonical / URL consistency
        url_targets = [u.rstrip("/") for u in (self.final_url, canon, og_url) if u]
        if canon and og_url:
            if canon.rstrip("/") == og_url.rstrip("/"):
                url_sim, url_status, url_note = 100, "Aligned", "Canonical URL matches og:url cleanly."
            else:
                url_sim, url_status, url_note = 45, "Mismatch", "Canonical URL and og:url point to different addresses."
        elif canon or og_url:
            url_sim, url_status, url_note = 80, "Partial", f"{'Canonical' if canon else 'og:url'} is set; consider defining both identically."
        else:
            url_sim, url_status, url_note = 30, "Missing", "Neither rel='canonical' nor og:url is declared."

        # Social media card image & card type
        has_img = bool(og_image or tw_image)
        if og_image and tw_image and tw_card:
            social_sim, social_status, social_note = 100, "Aligned", f"Both og:image and twitter:image configured ({tw_card})."
        elif has_img:
            social_sim, social_status, social_note = 70, "Partial", "Preview image found, though either twitter:card or separate twitter:image is missing."
        else:
            social_sim, social_status, social_note = 25, "Missing", "No og:image or twitter:image configured for rich social link cards."

        overall_score = int(round(0.35 * title_sim + 0.30 * desc_sim + 0.20 * url_sim + 0.15 * social_sim))
        overall_label = "Aligned" if overall_score >= 80 else ("Minor Variance" if overall_score >= 55 else "Needs Alignment")

        static_vs_runtime = {
            "static_title": static_meta.get("title", ""),
            "runtime_title": rt_title,
            "title_changed": bool(rt_title and rt_title != static_meta.get("title", "")),
            "static_description": static_meta.get("description", ""),
            "runtime_description": rt_desc,
            "description_changed": bool(rt_desc and rt_desc != static_meta.get("description", "")),
            "og_changed": bool(og != (static_meta.get("open_graph") or {})),
            "twitter_changed": bool(tw != (static_meta.get("twitter_card") or {})),
            "static_og_count": len(static_meta.get("open_graph") or {}),
            "runtime_og_count": len(og),
            "static_twitter_count": len(static_meta.get("twitter_card") or {}),
            "runtime_twitter_count": len(tw),
        }

        return {
            "overall_consistency_score": overall_score,
            "status": overall_label,
            "channels": {
                "title": rt_title,
                "description": rt_desc,
                "canonical_url": canon,
                "open_graph": og,
                "twitter_card": tw,
            },
            "comparisons": [
                {
                    "field": "Page Title",
                    "primary_value": rt_title or "Missing",
                    "og_value": og_title or "Missing",
                    "twitter_value": tw_title or "Missing",
                    "similarity_pct": title_sim,
                    "status": title_status,
                    "changed_at_runtime": static_vs_runtime["title_changed"],
                    "note": title_note,
                },
                {
                    "field": "Meta Description",
                    "primary_value": rt_desc or "Missing",
                    "og_value": og_desc or "Missing",
                    "twitter_value": tw_desc or "Missing",
                    "similarity_pct": desc_sim,
                    "status": desc_status,
                    "changed_at_runtime": static_vs_runtime["description_changed"],
                    "note": desc_note,
                },
                {
                    "field": "Canonical & OG URL",
                    "primary_value": canon or self.final_url or "Missing",
                    "og_value": og_url or "Missing",
                    "twitter_value": tw.get("twitter:site") or "N/A",
                    "similarity_pct": url_sim,
                    "status": url_status,
                    "changed_at_runtime": False,
                    "note": url_note,
                },
                {
                    "field": "Social Image & Card",
                    "primary_value": "Configured" if has_img else "Missing",
                    "og_value": og_image or "Missing",
                    "twitter_value": tw_image or tw_card or "Missing",
                    "similarity_pct": social_sim,
                    "status": social_status,
                    "changed_at_runtime": bool(static_vs_runtime["og_changed"] or static_vs_runtime["twitter_changed"]),
                    "note": social_note,
                },
            ],
            "static_vs_runtime": static_vs_runtime,
        }

    def _extract_metadata(self, soup_override=None) -> dict:
        """Extracts page title, descriptions, open graph, twitter cards, and canonical."""
        soup = soup_override if soup_override is not None else self.soup
        title_tag = soup.find("title")
        title = title_tag.get_text(" ", strip=True) if title_tag else ""

        # Meta description
        desc_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
        description = desc_tag.get("content", "").strip() if desc_tag else ""

        # Canonical tag
        canonical_tag = soup.find("link", attrs={"rel": lambda r: r and any(str(x).lower() == "canonical" for x in (r if isinstance(r, list) else [r]))})
        canonical_url = canonical_tag.get("href", "").strip() if canonical_tag else ""
        if canonical_url:
            canonical_url = urljoin(self.final_url, canonical_url)

        # Meta Robots
        robots_tag = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.I)})
        robots_content = robots_tag.get("content", "").strip() if robots_tag else ""
        robots_directives = [d.strip().lower() for d in robots_content.split(",") if d.strip()]

        # Open Graph & Twitter Card (case-insensitive across property and name)
        og_data = {}
        twitter_data = {}
        for m in soup.find_all("meta"):
            prop = (m.get("property") or "").strip().lower()
            name = (m.get("name") or "").strip().lower()
            content = (m.get("content") or "").strip()
            if not content:
                continue
            key = prop or name
            if key.startswith("og:"):
                og_data[key] = content
            elif name.startswith("twitter:"):
                twitter_data[name] = content
            elif prop.startswith("twitter:"):
                twitter_data[prop] = content

        # HTML language
        html_tag = soup.find("html")
        lang = html_tag.get("lang", "").strip() if html_tag else ""

        return {
            "title": title,
            "title_length": len(title),
            "description": description,
            "description_length": len(description),
            "canonical_url": canonical_url,
            "is_canonical_self": canonical_url.rstrip("/") == self.final_url.rstrip("/") if canonical_url else False,
            "robots_tag": robots_content,
            "robots_directives": robots_directives,
            "is_noindex": "noindex" in robots_directives,
            "is_nofollow": "nofollow" in robots_directives,
            "open_graph": og_data,
            "twitter_card": twitter_data,
            "language": lang
        }

    def _extract_headings(self) -> dict:
        """Analyzes H1, H2, H3 hierarchy, counts, and duplicates."""
        h1_tags = [h.get_text(" ", strip=True) for h in self.soup.find_all("h1") if h.get_text(strip=True)]
        h2_tags = [h.get_text(" ", strip=True) for h in self.soup.find_all("h2") if h.get_text(strip=True)]
        h3_tags = [h.get_text(" ", strip=True) for h in self.soup.find_all("h3") if h.get_text(strip=True)]

        # Find duplicates in headings
        all_headings = h1_tags + h2_tags + h3_tags
        seen = set()
        duplicates = []
        for h in all_headings:
            normalized = h.lower()
            if normalized in seen:
                if h not in duplicates:
                    duplicates.append(h)
            seen.add(normalized)

        # Heading hierarchy flow check
        # Inspect order of headings in document with level jump detection
        ordered_headings = []
        hierarchy_issues = []
        prev_level = 0
        skip_count = 0

        for elem in self.soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
            lvl = int(elem.name[1])
            text = elem.get_text(" ", strip=True)
            has_skip = False
            skip_msg = ""

            # Detect skipped levels (e.g. jumping from H1 directly to H3)
            if prev_level > 0 and lvl > prev_level + 1:
                has_skip = True
                skip_count += 1
                skip_msg = f"Skipped H{prev_level + 1} (H{prev_level} → H{lvl})"

            ordered_headings.append({
                "level": elem.name.upper(),
                "level_num": lvl,
                "text": text if text else "(Empty Heading)",
                "has_skip": has_skip,
                "skip_msg": skip_msg
            })
            prev_level = lvl

        if not h1_tags:
            hierarchy_issues.append("Missing primary H1 tag.")
        elif len(h1_tags) > 1:
            hierarchy_issues.append(f"Multiple H1 tags ({len(h1_tags)}) found. Recommended is exactly 1 H1.")

        if h3_tags and not h2_tags:
            hierarchy_issues.append("H3 headings exist without any H2 headings (hierarchy skip).")

        if skip_count > 0:
            hierarchy_issues.append(f"Found {skip_count} heading level skip(s) breaking standard sequential nesting.")

        return {
            "h1_count": len(h1_tags),
            "h1_list": h1_tags,
            "h2_count": len(h2_tags),
            "h2_list": h2_tags[:20],  # preview
            "h3_count": len(h3_tags),
            "h3_list": h3_tags[:20],
            "total_headings": len(all_headings),
            "duplicate_headings": duplicates,
            "hierarchy_issues": hierarchy_issues,
            "ordered_structure": ordered_headings[:60]  # first 60 for visualization
        }

    def _extract_technical(self) -> dict:
        """Extracts viewport, charset, JSON-LD structured data, and robots/sitemap info."""
        # Viewport meta tag
        viewport_tag = self.soup.find("meta", attrs={"name": re.compile(r"^viewport$", re.I)})
        viewport_content = viewport_tag.get("content", "").strip() if viewport_tag else ""
        has_mobile_viewport = "width=device-width" in viewport_content.lower()

        # Charset declaration
        charset = ""
        charset_tag = self.soup.find("meta", attrs={"charset": True})
        if charset_tag:
            charset = charset_tag.get("charset", "").strip()
        else:
            http_equiv = self.soup.find("meta", attrs={"http-equiv": re.compile(r"^content-type$", re.I)})
            if http_equiv:
                content_val = http_equiv.get("content", "")
                match = re.search(r"charset=([\w\-]+)", content_val, re.I)
                if match:
                    charset = match.group(1).strip()

        # Structured Data / JSON-LD
        json_ld_scripts = self.soup.find_all("script", attrs={"type": re.compile(r"application/ld\+json", re.I)})
        structured_data = []
        invalid_json_ld_count = 0
        detected_schema_types = []

        for script in json_ld_scripts:
            raw_content = script.string or script.get_text() or ""
            raw_content = raw_content.strip()
            if not raw_content:
                continue
            try:
                parsed_json = json.loads(raw_content)
                structured_data.append(parsed_json)

                # Extract @type
                if isinstance(parsed_json, dict):
                    t = parsed_json.get("@type")
                    if t:
                        if isinstance(t, list):
                            detected_schema_types.extend(t)
                        else:
                            detected_schema_types.append(t)
                    # Check for graph
                    graph = parsed_json.get("@graph", [])
                    if isinstance(graph, list):
                        for item in graph:
                            if isinstance(item, dict) and item.get("@type"):
                                detected_schema_types.append(item.get("@type"))
                elif isinstance(parsed_json, list):
                    for item in parsed_json:
                        if isinstance(item, dict) and item.get("@type"):
                            detected_schema_types.append(item.get("@type"))
            except json.JSONDecodeError:
                invalid_json_ld_count += 1

        # Check for legacy problematic tags
        deprecated_tags = [t.name for t in self.soup.find_all(["frameset", "frame", "applet", "embed"])]

        return {
            "has_mobile_viewport": has_mobile_viewport,
            "viewport_content": viewport_content,
            "charset": charset,
            "is_utf8": "utf-8" in charset.lower() if charset else False,
            "json_ld_count": len(json_ld_scripts),
            "invalid_json_ld_count": invalid_json_ld_count,
            "schema_types": list(set(detected_schema_types)),
            "deprecated_tags_found": deprecated_tags,
            "sitemaps_detected": self.sitemaps,
        }

    def _extract_images(self) -> dict:
        """Audits images and identifies missing or empty alt attributes."""
        img_tags = self.soup.find_all("img")
        total_images = len(img_tags)

        missing_alt = []
        with_alt = 0

        for img in img_tags:
            src = img.get("src", "") or img.get("data-src", "")
            alt = img.get("alt")
            if alt is None or not alt.strip():
                # Make relative src absolute if possible
                full_src = urljoin(self.final_url, src) if src else "unspecified src"
                missing_alt.append({
                    "src": full_src,
                    "class": " ".join(img.get("class", [])) if isinstance(img.get("class"), list) else ""
                })
            else:
                with_alt += 1

        alt_coverage_pct = round((with_alt / total_images * 100), 1) if total_images > 0 else 100.0

        return {
            "total_images": total_images,
            "images_with_alt": with_alt,
            "missing_alt_count": len(missing_alt),
            "missing_alt_samples": missing_alt[:10],  # sample up to 10
            "alt_coverage_percent": alt_coverage_pct
        }

    def _extract_content_and_links(self) -> dict:
        """Extracts text content, computes readability, and analyzes internal/external links."""
        # Remove script, style, noscript, svg, template, and head elements for clean text
        clean_soup = BeautifulSoup(self.html, "html.parser")
        for tag in clean_soup(["script", "style", "noscript", "svg", "template", "head"]):
            tag.decompose()

        body_text = clean_soup.get_text(" ", strip=True)
        readability = calculate_flesch_reading_ease(body_text)

        # Links analysis
        final_domain = urlparse(self.final_url).netloc.lower()
        internal_links = []
        external_links = []
        empty_anchors = []

        for a in self.soup.find_all("a", href=True):
            href = a.get("href", "").strip()
            anchor_text = a.get_text(" ", strip=True)

            # Skip javascript: or mailto: or tel:
            if href.startswith(("javascript:", "mailto:", "tel:", "#")):
                continue

            full_href = urljoin(self.final_url, href)
            link_domain = urlparse(full_href).netloc.lower()

            # Check empty anchor text
            has_img_alt = False
            for img in a.find_all("img"):
                if img.get("alt", "").strip():
                    has_img_alt = True
                    break

            if not anchor_text and not has_img_alt and not a.get("aria-label") and not a.get("title"):
                empty_anchors.append(full_href)

            if link_domain == final_domain:
                internal_links.append(full_href)
            else:
                external_links.append(full_href)

        return {
            "word_count": readability["word_count"],
            "sentence_count": readability["sentence_count"],
            "reading_time_min": readability["estimated_reading_time_min"],
            "flesch_score": readability["score"],
            "reading_level": readability["reading_level"],
            "total_links": len(internal_links) + len(external_links),
            "internal_links_count": len(internal_links),
            "external_links_count": len(external_links),
            "empty_anchors_count": len(empty_anchors),
            "empty_anchors_samples": empty_anchors[:10]
        }

    def _extract_runtime_rendering(self) -> dict:
        """
        Inspects runtime content rendering, framework fingerprints, hydration payloads,
        and client-side JavaScript execution dependencies for modern full-stack web applications.
        """
        html_lower = self.html.lower()

        # 1. Framework Fingerprinting
        framework = "Standard / Classic Web"
        framework_type = "Server-Side Traditional"
        spa_container = None

        # Next.js
        next_data_script = self.soup.find("script", id="__NEXT_DATA__")
        has_next_bundle = "/_next/static/" in html_lower or "__next" in html_lower

        # Nuxt.js
        nuxt_script = any("window.__nuxt__" in (s.string or "") for s in self.soup.find_all("script") if s.string)
        has_nuxt_bundle = "/_nuxt/" in html_lower

        # React
        has_react_root = bool(self.soup.find(attrs={"data-reactroot": True})) or bool(self.soup.find(id="root")) or bool(self.soup.find(id="__next"))
        has_react_script = any("react.production" in (s.get("src", "").lower()) or "react-dom" in (s.get("src", "").lower()) for s in self.soup.find_all("script"))

        # Vue
        has_vue_attr = any(any(k.startswith("data-v-") for k in tag.attrs.keys()) for tag in self.soup.find_all(True))
        has_app_root = bool(self.soup.find(id="app"))

        # Angular
        has_ng_version = any("ng-version" in tag.attrs for tag in self.soup.find_all(True)) or bool(self.soup.find("app-root"))

        # Svelte
        has_svelte = any(any("svelte-" in cls for cls in tag.get("class", [])) for tag in self.soup.find_all(class_=True))

        # CMS / Backend
        is_wordpress = "wp-content" in html_lower or "wp-includes" in html_lower

        if next_data_script or has_next_bundle:
            framework = "Next.js (React Full-Stack)"
            framework_type = "Full-Stack React Framework"
            spa_container = "__next"
        elif nuxt_script or has_nuxt_bundle:
            framework = "Nuxt.js (Vue Full-Stack)"
            framework_type = "Full-Stack Vue Framework"
            spa_container = "__nuxt"
        elif has_react_root or has_react_script:
            framework = "React Single-Page Application"
            framework_type = "Client-Side / Hydrated React"
            spa_container = "root" if self.soup.find(id="root") else "__next"
        elif has_vue_attr or has_app_root:
            framework = "Vue.js Application"
            framework_type = "Vue Reactive Runtime"
            spa_container = "app"
        elif has_ng_version:
            framework = "Angular Application"
            framework_type = "Angular Enterprise Runtime"
            spa_container = "app-root"
        elif has_svelte:
            framework = "Svelte / SvelteKit"
            framework_type = "Compiled Reactive UI"
        elif is_wordpress:
            framework = "WordPress CMS"
            framework_type = "Content Management System"

        # 2. Hydration Payload Inspection
        hydration_detected = False
        hydration_details = {}

        if next_data_script and next_data_script.string:
            try:
                nd_json = json.loads(next_data_script.string)
                hydration_detected = True
                hydration_details = {
                    "type": "__NEXT_DATA__",
                    "page_route": nd_json.get("page", "/"),
                    "build_id": nd_json.get("buildId", "N/A"),
                    "is_fallback": nd_json.get("isFallback", False),
                    "server_props_keys": list(nd_json.get("props", {}).get("pageProps", {}).keys())[:8],
                    "query_params": list(nd_json.get("query", {}).keys())
                }
            except Exception:
                hydration_detected = True
                hydration_details = {"type": "__NEXT_DATA__", "note": "Valid Next.js hydration payload present"}

        # 3. Classify Rendering Strategy & Crawlability Risk
        body_clone = self.soup.find("body")
        raw_words = 0
        if body_clone:
            text = body_clone.get_text(" ", strip=True)
            raw_words = len(text.split())

        root_div = None
        if spa_container:
            root_div = self.soup.find(id=spa_container) or self.soup.find(spa_container)

        root_inner_words = len(root_div.get_text(" ", strip=True).split()) if root_div else 0

        insights = []
        if runtime_info := self.fetch_data.get("runtime_info"):
            if runtime_info.get("runtime_rendered"):
                if runtime_info.get("title_changed_at_runtime"):
                    insights.append(
                        f"Page title loaded dynamically in the browser (changed from '{runtime_info.get('static_title') or 'Initial Shell'}' to '{runtime_info.get('runtime_title')}')."
                    )
                if runtime_info.get("description_changed_at_runtime"):
                    insights.append("Meta description was populated dynamically after initial page load.")
                if runtime_info.get("schemas_added_at_runtime", 0) > 0:
                    insights.append(
                        f"Added {runtime_info.get('schemas_added_at_runtime')} dynamic structured data block(s) after page scripts finished running."
                    )

        if hydration_detected:
            strategy = "Pre-rendered with Dynamic Updates"
            verdict = "Search Ready"
            insights.append(f"Built with {framework}; initial page content is ready immediately and updates smoothly in the browser.")
        elif spa_container and root_inner_words < 30 and raw_words < 60:
            strategy = "Loaded in Browser (JavaScript)"
            verdict = "Needs Attention for Search Indexing"
            insights.append("The initial page response contains very little readable text before JavaScript runs.")
            insights.append("Search bots that do not wait for scripts to finish may miss part of the page.")
        elif spa_container and root_inner_words >= 30:
            strategy = "Pre-rendered Page Content"
            verdict = "Search Ready"
            insights.append(f"Main content is already present in the initial response ({root_inner_words} words).")
        else:
            strategy = "Direct Server HTML"
            verdict = "Search Ready"
            insights.append("Page content is delivered directly in the HTML so visitors and search crawlers can read it right away.")

        # 4. Script Execution & Non-Blocking Analysis
        scripts = self.soup.find_all("script")
        total_scripts = len(scripts)
        external_scripts = [s for s in scripts if s.get("src")]
        async_scripts = sum(1 for s in external_scripts if s.has_attr("async"))
        defer_scripts = sum(1 for s in external_scripts if s.has_attr("defer") or s.get("type") == "module")
        blocking_scripts = len(external_scripts) - (async_scripts + defer_scripts)
        if blocking_scripts < 0:
            blocking_scripts = 0

        if blocking_scripts > 3:
            insights.append(f"{blocking_scripts} external script(s) load synchronously and may slow down initial page display.")
        elif len(external_scripts) > 0 and blocking_scripts == 0:
            insights.append("External scripts load asynchronously without delaying the initial view.")

        rt_info = self.fetch_data.get("runtime_info") or {}
        rt_scripts = rt_info.get("runtime_scripts")
        rt_json_ld = rt_info.get("runtime_json_ld")
        if rt_scripts is None or rt_json_ld is None:
            try:
                from services.runtime_renderer import compute_runtime_diffs
                diffs = compute_runtime_diffs(
                    self.fetch_data.get("static_html_content") or self.html,
                    self.html,
                    self.final_url,
                )
                rt_scripts = rt_scripts or diffs.get("runtime_scripts")
                rt_json_ld = rt_json_ld or diffs.get("runtime_json_ld")
            except Exception:
                rt_scripts = rt_scripts or {}
                rt_json_ld = rt_json_ld or {}

        if (rt_scripts or {}).get("runtime_added_count", 0) > 0:
            insights.append(f"Detected {rt_scripts['runtime_added_count']} script(s) dynamically added or injected after initial load.")

        return {
            "framework": framework,
            "framework_type": framework_type,
            "rendering_strategy": strategy,
            "crawlability_verdict": verdict,
            "hydration_payload_detected": hydration_detected,
            "hydration_details": hydration_details,
            "runtime_rendered": bool(rt_info.get("runtime_rendered", False)),
            "capture_engine": rt_info.get("capture_engine", "static_html"),
            "runtime_info": rt_info,
            "runtime_scripts": rt_scripts or {},
            "runtime_json_ld": rt_json_ld or {},
            "script_metrics": {
                "total_scripts": total_scripts,
                "external_scripts": len(external_scripts),
                "async_scripts": async_scripts,
                "defer_scripts": defer_scripts,
                "blocking_scripts": blocking_scripts,
            },
            "spa_container_id": spa_container,
            "initial_dom_words": raw_words,
            "runtime_insights": insights,
        }

    def _compute_scores_and_checks(
        self, metadata: dict, headings: dict, technical: dict, images: dict, content: dict
    ) -> tuple[list, dict, int]:
        """
        Deterministic, rule-based points scoring across 5 key categories:
        1. Metadata (25 pts)
        2. Heading Structure (20 pts)
        3. Technical SEO (25 pts)
        4. Images & Media (15 pts)
        5. Content & Links (15 pts)
        Total Max = 100 pts.
        """
        checks = []

        # --- CATEGORY 1: METADATA (Max 25 points) ---
        meta_score = 0
        meta_max = 25

        # 1.1 Title Tag Presence (10 pts)
        title = metadata["title"]
        title_len = metadata["title_length"]
        if title:
            meta_score += 10
            checks.append({
                "id": "meta_title_present",
                "category": "metadata",
                "name": "Page Title Tag Presence",
                "status": "passed",
                "score": 10,
                "max_score": 10,
                "message": f"Page title tag found: '{title[:65]}{'...' if len(title)>65 else ''}'.",
                "recommendation": ""
            })
        else:
            checks.append({
                "id": "meta_title_present",
                "category": "metadata",
                "name": "Page Title Tag Presence",
                "status": "failed",
                "score": 0,
                "max_score": 10,
                "message": "Missing <title> tag. Search engines rely heavily on title tags to understand page topics.",
                "recommendation": "Add a descriptive <title> tag between 30 and 60 characters."
            })

        # 1.2 Title Tag Length (5 pts)
        if not title:
            checks.append({
                "id": "meta_title_length",
                "category": "metadata",
                "name": "Page Title Length",
                "status": "failed",
                "score": 0,
                "max_score": 5,
                "message": "Title length is 0 characters.",
                "recommendation": "Target 30 to 60 characters for optimal desktop and mobile SERP display."
            })
        elif 30 <= title_len <= 60:
            meta_score += 5
            checks.append({
                "id": "meta_title_length",
                "category": "metadata",
                "name": "Page Title Length",
                "status": "passed",
                "score": 5,
                "max_score": 5,
                "message": f"Optimal title length ({title_len} characters, recommended 30-60).",
                "recommendation": ""
            })
        else:
            earned = 2.5
            meta_score += earned
            status = "warning"
            tip = (
                f"Title is too short ({title_len} chars). Aim for 30-60 characters."
                if title_len < 30
                else f"Title may get truncated on search results ({title_len} chars). Keep under 60 characters."
            )
            checks.append({
                "id": "meta_title_length",
                "category": "metadata",
                "name": "Page Title Length",
                "status": status,
                "score": earned,
                "max_score": 5,
                "message": tip,
                "recommendation": "Adjust your title tag length to between 30 and 60 characters."
            })

        # 1.3 Meta Description Presence (6 pts)
        desc = metadata["description"]
        desc_len = metadata["description_length"]
        if desc:
            meta_score += 6
            checks.append({
                "id": "meta_desc_present",
                "category": "metadata",
                "name": "Meta Description Presence",
                "status": "passed",
                "score": 6,
                "max_score": 6,
                "message": "Meta description tag is present.",
                "recommendation": ""
            })
        else:
            checks.append({
                "id": "meta_desc_present",
                "category": "metadata",
                "name": "Meta Description Presence",
                "status": "failed",
                "score": 0,
                "max_score": 6,
                "message": "No meta description tag found. Search engines may generate random snippets from your page.",
                "recommendation": "Provide an engaging meta description between 70 and 160 characters."
            })

        # 1.4 Meta Description Length (4 pts)
        if not desc:
            checks.append({
                "id": "meta_desc_length",
                "category": "metadata",
                "name": "Meta Description Length",
                "status": "failed",
                "score": 0,
                "max_score": 4,
                "message": "Meta description length is 0 characters.",
                "recommendation": "Write a compelling meta description between 70 and 160 characters."
            })
        elif 70 <= desc_len <= 160:
            meta_score += 4
            checks.append({
                "id": "meta_desc_length",
                "category": "metadata",
                "name": "Meta Description Length",
                "status": "passed",
                "score": 4,
                "max_score": 4,
                "message": f"Optimal description length ({desc_len} characters, recommended 70-160).",
                "recommendation": ""
            })
        else:
            earned = 2
            meta_score += earned
            msg = (
                f"Description is short ({desc_len} chars). Expand to at least 70 characters for rich snippets."
                if desc_len < 70
                else f"Description is lengthy ({desc_len} chars) and may be truncated on SERPs (recommended max 160)."
            )
            checks.append({
                "id": "meta_desc_length",
                "category": "metadata",
                "name": "Meta Description Length",
                "status": "warning",
                "score": earned,
                "max_score": 4,
                "message": msg,
                "recommendation": "Optimize meta description length between 70 and 160 characters."
            })

        # --- CATEGORY 2: HEADING STRUCTURE (Max 20 points) ---
        heading_score = 0
        heading_max = 20

        # 2.1 H1 Tag Presence (10 pts)
        h1_count = headings["h1_count"]
        if h1_count > 0:
            heading_score += 10
            checks.append({
                "id": "heading_h1_present",
                "category": "headings",
                "name": "H1 Heading Presence",
                "status": "passed",
                "score": 10,
                "max_score": 10,
                "message": f"Found {h1_count} H1 heading(s) on the page.",
                "recommendation": ""
            })
        else:
            checks.append({
                "id": "heading_h1_present",
                "category": "headings",
                "name": "H1 Heading Presence",
                "status": "failed",
                "score": 0,
                "max_score": 10,
                "message": "No H1 heading found. An H1 signals the primary topic of the page to search engines and users.",
                "recommendation": "Add a prominent H1 tag that clearly states the main topic of your page."
            })

        # 2.2 Exactly 1 H1 Tag (5 pts)
        if h1_count == 1:
            heading_score += 5
            checks.append({
                "id": "heading_h1_single",
                "category": "headings",
                "name": "Single H1 Tag Best Practice",
                "status": "passed",
                "score": 5,
                "max_score": 5,
                "message": "Exactly one H1 heading found. Good structural hierarchy.",
                "recommendation": ""
            })
        elif h1_count > 1:
            checks.append({
                "id": "heading_h1_single",
                "category": "headings",
                "name": "Single H1 Tag Best Practice",
                "status": "warning",
                "score": 0,
                "max_score": 5,
                "message": f"Multiple ({h1_count}) H1 headings detected. While valid HTML5, a single primary H1 is recommended for clear semantic clarity.",
                "recommendation": "Consider consolidating secondary H1 tags into H2 subheadings."
            })
        else:
            checks.append({
                "id": "heading_h1_single",
                "category": "headings",
                "name": "Single H1 Tag Best Practice",
                "status": "failed",
                "score": 0,
                "max_score": 5,
                "message": "Cannot evaluate single H1 requirement because no H1 exists.",
                "recommendation": "Create a single clear H1 tag."
            })

        # 2.3 Headings Hierarchy & H2 Subheadings (5 pts)
        h2_count = headings["h2_count"]
        hierarchy_issues = headings["hierarchy_issues"]
        if h2_count > 0 and not hierarchy_issues:
            heading_score += 5
            checks.append({
                "id": "heading_hierarchy",
                "category": "headings",
                "name": "Heading Hierarchy & Structure",
                "status": "passed",
                "score": 5,
                "max_score": 5,
                "message": f"Solid heading structure with {h2_count} H2 section subheadings and logical nesting.",
                "recommendation": ""
            })
        elif h2_count > 0:
            heading_score += 2.5
            checks.append({
                "id": "heading_hierarchy",
                "category": "headings",
                "name": "Heading Hierarchy & Structure",
                "status": "warning",
                "score": 2.5,
                "max_score": 5,
                "message": f"Subheadings found ({h2_count} H2s), but potential hierarchy issues detected: {'; '.join(hierarchy_issues)}",
                "recommendation": "Ensure headings follow a logical H1 -> H2 -> H3 tree without skipping levels."
            })
        else:
            checks.append({
                "id": "heading_hierarchy",
                "category": "headings",
                "name": "Heading Hierarchy & Structure",
                "status": "warning",
                "score": 0,
                "max_score": 5,
                "message": "No H2 subheadings found. Content may be hard to scan for readers and crawlers.",
                "recommendation": "Break up long content sections with descriptive H2 headings."
            })

        # --- CATEGORY 3: TECHNICAL SEO (Max 25 points) ---
        tech_score = 0
        tech_max = 25

        # 3.1 HTTPS Security (7 pts)
        if self.is_https:
            tech_score += 7
            checks.append({
                "id": "tech_https",
                "category": "technical",
                "name": "HTTPS Encryption",
                "status": "passed",
                "score": 7,
                "max_score": 7,
                "message": "Website serves content securely over HTTPS (TLS encryption).",
                "recommendation": ""
            })
        else:
            checks.append({
                "id": "tech_https",
                "category": "technical",
                "name": "HTTPS Encryption",
                "status": "failed",
                "score": 0,
                "max_score": 7,
                "message": "Page is served over unencrypted HTTP. Modern browsers flag this as not secure.",
                "recommendation": "Install a TLS/SSL certificate (e.g. Let's Encrypt) and force HTTPS redirects."
            })

        # 3.2 Mobile Viewport Tag (5 pts)
        if technical["has_mobile_viewport"]:
            tech_score += 5
            checks.append({
                "id": "tech_viewport",
                "category": "technical",
                "name": "Mobile-Friendly Viewport",
                "status": "passed",
                "score": 5,
                "max_score": 5,
                "message": "Viewport meta tag is properly configured for responsive mobile rendering.",
                "recommendation": ""
            })
        else:
            checks.append({
                "id": "tech_viewport",
                "category": "technical",
                "name": "Mobile-Friendly Viewport",
                "status": "failed",
                "score": 0,
                "max_score": 5,
                "message": "Missing or incomplete viewport meta tag. Page may render poorly on mobile screens.",
                "recommendation": "Add <meta name='viewport' content='width=device-width, initial-scale=1.0'> to <head>."
            })

        # 3.3 Charset Declaration (3 pts)
        if technical["charset"]:
            tech_score += 3
            checks.append({
                "id": "tech_charset",
                "category": "technical",
                "name": "Character Encoding (Charset)",
                "status": "passed",
                "score": 3,
                "max_score": 3,
                "message": f"Character encoding declared ({technical['charset']}).",
                "recommendation": ""
            })
        else:
            checks.append({
                "id": "tech_charset",
                "category": "technical",
                "name": "Character Encoding (Charset)",
                "status": "warning",
                "score": 0,
                "max_score": 3,
                "message": "No explicit charset declaration found in HTML head.",
                "recommendation": "Add <meta charset='UTF-8'> as the first element in <head>."
            })

        # 3.4 Canonical Tag (5 pts)
        canonical = metadata["canonical_url"]
        if canonical:
            tech_score += 5
            checks.append({
                "id": "tech_canonical",
                "category": "technical",
                "name": "Canonical URL Specification",
                "status": "passed",
                "score": 5,
                "max_score": 5,
                "message": f"Canonical tag configured: {canonical}.",
                "recommendation": ""
            })
        else:
            checks.append({
                "id": "tech_canonical",
                "category": "technical",
                "name": "Canonical URL Specification",
                "status": "warning",
                "score": 0,
                "max_score": 5,
                "message": "No canonical tag specified. May risk duplicate content indexing if parameters or protocols vary.",
                "recommendation": "Add a self-referencing <link rel='canonical' href='...'> tag."
            })

        # 3.5 Structured Data / JSON-LD (3 pts)
        json_ld_count = technical["json_ld_count"]
        schemas = technical["schema_types"]
        if json_ld_count > 0 and technical["invalid_json_ld_count"] == 0:
            tech_score += 3
            checks.append({
                "id": "tech_structured_data",
                "category": "technical",
                "name": "Structured Data (JSON-LD)",
                "status": "passed",
                "score": 3,
                "max_score": 3,
                "message": f"Found valid JSON-LD schema(s): {', '.join(schemas) if schemas else 'Schema detected'}.",
                "recommendation": ""
            })
        elif json_ld_count > 0 and technical["invalid_json_ld_count"] > 0:
            tech_score += 1
            checks.append({
                "id": "tech_structured_data",
                "category": "technical",
                "name": "Structured Data (JSON-LD)",
                "status": "warning",
                "score": 1,
                "max_score": 3,
                "message": f"JSON-LD script found but contained syntax errors ({technical['invalid_json_ld_count']} invalid).",
                "recommendation": "Validate structured data with Google's Rich Results Test tool."
            })
        else:
            checks.append({
                "id": "tech_structured_data",
                "category": "technical",
                "name": "Structured Data (JSON-LD)",
                "status": "warning",
                "score": 0,
                "max_score": 3,
                "message": "No JSON-LD structured data detected. Schema markup enhances rich snippets in search results.",
                "recommendation": "Add relevant Schema.org JSON-LD (e.g. WebSite, Organization, Article)."
            })

        # 3.6 Robots Directives / Indexability (2 pts)
        if metadata["is_noindex"]:
            checks.append({
                "id": "tech_robots_directive",
                "category": "technical",
                "name": "Search Engine Indexability",
                "status": "warning",
                "score": 0,
                "max_score": 2,
                "message": "Warning: 'noindex' directive detected! Search engines are instructed NOT to index this page.",
                "recommendation": "Remove 'noindex' from meta robots tag if this page should be publicly discoverable."
            })
        else:
            tech_score += 2
            checks.append({
                "id": "tech_robots_directive",
                "category": "technical",
                "name": "Search Engine Indexability",
                "status": "passed",
                "score": 2,
                "max_score": 2,
                "message": "Page is indexable (no restricting 'noindex' directives detected).",
                "recommendation": ""
            })

        # --- CATEGORY 4: IMAGES & MEDIA (Max 15 points) ---
        img_score = 0
        img_max = 15
        total_imgs = images["total_images"]
        missing_alt = images["missing_alt_count"]

        if total_imgs == 0:
            img_score = 15
            checks.append({
                "id": "images_alt_tags",
                "category": "images",
                "name": "Image Alt Attributes",
                "status": "passed",
                "score": 15,
                "max_score": 15,
                "message": "No images found on this page (no accessibility or image SEO issues).",
                "recommendation": ""
            })
        elif missing_alt == 0:
            img_score = 15
            checks.append({
                "id": "images_alt_tags",
                "category": "images",
                "name": "Image Alt Attributes",
                "status": "passed",
                "score": 15,
                "max_score": 15,
                "message": f"All {total_imgs} image(s) have descriptive alt attributes. Excellent for accessibility & image SEO.",
                "recommendation": ""
            })
        else:
            ratio = (total_imgs - missing_alt) / total_imgs
            earned = round(15 * ratio, 1)
            img_score = earned
            status = "failed" if ratio < 0.5 else "warning"
            checks.append({
                "id": "images_alt_tags",
                "category": "images",
                "name": "Image Alt Attributes",
                "status": status,
                "score": earned,
                "max_score": 15,
                "message": f"{missing_alt} out of {total_imgs} image(s) are missing alt attributes ({images['alt_coverage_percent']}% coverage).",
                "recommendation": "Add meaningful alt attributes describing image contents for screen readers and search crawlers."
            })

        # --- CATEGORY 5: CONTENT & LINKS (Max 15 points) ---
        content_score = 0
        content_max = 15

        # 5.1 Word Count (5 pts)
        word_count = content["word_count"]
        if word_count >= 300:
            content_score += 5
            checks.append({
                "id": "content_word_count",
                "category": "content",
                "name": "Content Depth & Word Count",
                "status": "passed",
                "score": 5,
                "max_score": 5,
                "message": f"Substantial content depth ({word_count} words). Meets standard threshold (>= 300 words).",
                "recommendation": ""
            })
        elif word_count >= 100:
            content_score += 2.5
            checks.append({
                "id": "content_word_count",
                "category": "content",
                "name": "Content Depth & Word Count",
                "status": "warning",
                "score": 2.5,
                "max_score": 5,
                "message": f"Moderate word count ({word_count} words). Pages under 300 words may be considered thin content.",
                "recommendation": "Expand high-value text content to address user search intent thoroughly."
            })
        else:
            checks.append({
                "id": "content_word_count",
                "category": "content",
                "name": "Content Depth & Word Count",
                "status": "failed",
                "score": 0,
                "max_score": 5,
                "message": f"Very low word count ({word_count} words). Search engines struggle to index pages with thin content.",
                "recommendation": "Add substantive original copy, guides, or product information."
            })

        # 5.2 Internal & External Links (4 pts)
        int_links = content["internal_links_count"]
        ext_links = content["external_links_count"]
        total_links = content["total_links"]
        if int_links > 0:
            content_score += 4
            checks.append({
                "id": "content_links_balance",
                "category": "content",
                "name": "Link Architecture (Internal / External)",
                "status": "passed",
                "score": 4,
                "max_score": 4,
                "message": f"Active link architecture ({int_links} internal links, {ext_links} external links).",
                "recommendation": ""
            })
        elif total_links > 0:
            content_score += 2
            checks.append({
                "id": "content_links_balance",
                "category": "content",
                "name": "Link Architecture (Internal / External)",
                "status": "warning",
                "score": 2,
                "max_score": 4,
                "message": "Only external links found without internal navigation links.",
                "recommendation": "Add internal links to connect this page with other related content on your site."
            })
        else:
            checks.append({
                "id": "content_links_balance",
                "category": "content",
                "name": "Link Architecture (Internal / External)",
                "status": "warning",
                "score": 0,
                "max_score": 4,
                "message": "No links detected on the page. May represent an isolated or dead-end page.",
                "recommendation": "Incorporate internal navigation and contextual links."
            })

        # 5.3 Empty Anchor Texts (3 pts)
        empty_anchors = content["empty_anchors_count"]
        if empty_anchors == 0:
            content_score += 3
            checks.append({
                "id": "content_empty_anchors",
                "category": "content",
                "name": "Anchor Text Quality",
                "status": "passed",
                "score": 3,
                "max_score": 3,
                "message": "All hyperlinks contain descriptive anchor text or accessible labels.",
                "recommendation": ""
            })
        elif empty_anchors <= 3:
            content_score += 1.5
            checks.append({
                "id": "content_empty_anchors",
                "category": "content",
                "name": "Anchor Text Quality",
                "status": "warning",
                "score": 1.5,
                "max_score": 3,
                "message": f"{empty_anchors} link(s) have empty anchor text without text or aria-label.",
                "recommendation": "Ensure every <a> element has descriptive anchor text or aria-label for accessibility."
            })
        else:
            checks.append({
                "id": "content_empty_anchors",
                "category": "content",
                "name": "Anchor Text Quality",
                "status": "failed",
                "score": 0,
                "max_score": 3,
                "message": f"{empty_anchors} links have empty anchor text. This harms both screen reader users and crawler indexing.",
                "recommendation": "Add clear anchor text describing destination pages."
            })

        # 5.4 HTML Lang Attribute (3 pts)
        lang = metadata["language"]
        if lang:
            content_score += 3
            checks.append({
                "id": "content_html_lang",
                "category": "content",
                "name": "HTML Language Declaration",
                "status": "passed",
                "score": 3,
                "max_score": 3,
                "message": f"HTML language attribute is declared ('{lang}').",
                "recommendation": ""
            })
        else:
            checks.append({
                "id": "content_html_lang",
                "category": "content",
                "name": "HTML Language Declaration",
                "status": "warning",
                "score": 0,
                "max_score": 3,
                "message": "Missing 'lang' attribute on <html> element.",
                "recommendation": "Add a lang attribute to the <html> tag (e.g. <html lang='en'>)."
            })

        # Category summaries
        category_scores = {
            "metadata": {
                "name": "Metadata & SERP",
                "score": round(meta_score, 1),
                "max_score": meta_max,
                "percentage": round((meta_score / meta_max) * 100, 1)
            },
            "headings": {
                "name": "Heading Structure",
                "score": round(heading_score, 1),
                "max_score": heading_max,
                "percentage": round((heading_score / heading_max) * 100, 1)
            },
            "technical": {
                "name": "Technical SEO",
                "score": round(tech_score, 1),
                "max_score": tech_max,
                "percentage": round((tech_score / tech_max) * 100, 1)
            },
            "images": {
                "name": "Images & Accessibility",
                "score": round(img_score, 1),
                "max_score": img_max,
                "percentage": round((img_score / img_max) * 100, 1)
            },
            "content": {
                "name": "Content & Links",
                "score": round(content_score, 1),
                "max_score": content_max,
                "percentage": round((content_score / content_max) * 100, 1)
            }
        }

        total_earned = meta_score + heading_score + tech_score + img_score + content_score
        overall_score = int(round(total_earned))
        overall_score = max(0, min(100, overall_score))

        return checks, category_scores, overall_score
