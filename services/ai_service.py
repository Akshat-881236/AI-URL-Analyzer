import json
import logging
import re
import requests

logger = logging.getLogger(__name__)


class AIService:
    """
    Integrates with Google Gemini API to produce grounded, professional SEO insights.
    Strictly forbids hallucinating traffic, rankings, backlinks, or indexing status.
    Provides automated fallback if API key is invalid or unavailable.
    """

    def __init__(self, api_key: str, model: str = "gemini-flash-lite-latest", timeout: int = 30, max_retries: int = 2):
        self.api_key = (api_key or "").strip()
        self.model = (model or "gemini-flash-lite-latest").strip()
        self.timeout = timeout
        self.max_retries = max_retries

    def generate_recommendations(self, audit_data: dict) -> dict:
        """
        Generates structured AI SEO recommendations grounded exclusively in audit_data.
        Returns a dictionary with:
        - website_summary
        - seo_strengths
        - seo_weaknesses
        - prioritized_recommendations
        - quick_fixes
        - long_term_improvements
        - suggested_title_tag
        - suggested_meta_description
        - suggested_h1
        - is_ai_generated (bool)
        - disclaimer
        """
        # If API key is missing, return deterministic rule-based fallback immediately
        if not self.api_key:
            logger.warning("Gemini API key is not configured. Using deterministic fallback generator.")
            fallback = self._generate_rule_based_fallback(audit_data)
            fallback["disclaimer"] = "Recommendations are tailored based on page structure, content depth, and technical SEO signals."
            return fallback

        # Extract only relevant structured data (do not send raw HTML)
        condensed_payload = self._build_condensed_context(audit_data)

        prompt = f"""
You are a Senior SEO Consultant and Web Quality Specialist.

Analyze the following verified, extracted webpage audit data and generate a professional, objective SEO diagnosis.

CRITICAL INSTRUCTIONS & GROUNDING RULES:
1. Base all findings ONLY on the provided webpage data.
2. DO NOT hallucinate, guess, or mention:
   - Search rankings or SERP positions
   - Organic website traffic numbers
   - Backlinks or domain authority
   - Google indexing status
   - Core Web Vitals (LCP, FID, CLS, INP)
   - Keyword search volumes
3. If an SEO metric or asset is missing in the data (e.g. no backlinks or analytics), explicitly state that it was not measured.
4. Output MUST be valid JSON matching the exact schema specified below. Do not wrap in markdown quotes if possible, or use standard ```json.

REQUIRED JSON SCHEMA:
{{
  "website_summary": "Concise 2-3 sentence summary of page purpose based on title, content and metadata",
  "detailed_page_overview": "In-depth, 2-3 paragraph comprehensive analysis covering the website's value proposition, target market, user journey, topical depth, and content quality.",
  "rendering_and_architecture_verdict": "Clear synthesis of runtime rendering (SSR vs CSR vs SSG) and search engine crawlability",
  "seo_strengths": ["Clear strength 1", "Clear strength 2", "..."],
  "seo_weaknesses": ["Clear weakness 1", "Clear weakness 2", "..."],
  "prioritized_recommendations": [
    {{
      "priority": "High",
      "title": "Action title",
      "description": "Specific action to take",
      "expected_impact": "Why this matters for search engines or users"
    }},
    {{
      "priority": "Medium",
      "title": "Action title",
      "description": "Specific action to take",
      "expected_impact": "Expected benefit"
    }},
    {{
      "priority": "Low",
      "title": "Action title",
      "description": "Specific action to take",
      "expected_impact": "Expected benefit"
    }}
  ],
  "quick_fixes": ["Immediate win 1", "Immediate win 2", "Immediate win 3"],
  "long_term_improvements": ["Strategic improvement 1", "Strategic improvement 2"],
  "suggested_title_tag": "Optimized title (between 45-60 characters) relevant to page content",
  "suggested_meta_description": "Compelling meta description (between 120-155 characters) relevant to page content",
  "suggested_h1": "Clear, singular H1 heading for this page"
}}

AUDIT DATA:
{json.dumps(condensed_payload, indent=2)}
"""

        # Attempt API calls with fallback models if needed
        models_to_try = [self.model]
        for fallback_model in ["gemini-flash-lite-latest", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-flash-latest"]:
            if fallback_model not in models_to_try:
                models_to_try.append(fallback_model)

        last_error = None
        for model_name in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            for attempt in range(self.max_retries):
                try:
                    response = requests.post(
                        url,
                        headers={
                            "Content-Type": "application/json",
                            "x-goog-api-key": self.api_key
                        },
                        json={
                            "contents": [
                                {
                                    "role": "user",
                                    "parts": [{"text": prompt}]
                                }
                            ],
                            "generationConfig": {
                                "temperature": 0.2,
                                "topP": 0.8,
                                "maxOutputTokens": 2048,
                                "responseMimeType": "application/json"
                            }
                        },
                        timeout=self.timeout
                    )

                    if response.status_code == 200:
                        raw_text = self._extract_text_from_response(response.json())
                        parsed = self._clean_and_parse_json(raw_text)
                        if parsed:
                            parsed["is_ai_generated"] = True
                            parsed["model_used"] = model_name
                            if not parsed.get("detailed_page_overview"):
                                parsed["detailed_page_overview"] = parsed.get("website_summary", "")
                            if not parsed.get("rendering_and_architecture_verdict"):
                                runtime_info = audit_data.get("runtime_rendering", {})
                                parsed["rendering_and_architecture_verdict"] = (
                                    f"Detected {runtime_info.get('framework', 'Standard Web')} using {runtime_info.get('rendering_strategy', 'Server-Side Rendering')}."
                                )
                            parsed["disclaimer"] = (
                                "Recommendations are tailored based on page structure, content depth, and technical SEO signals."
                            )
                            return parsed
                    elif response.status_code in (400, 404):
                        # Model not found or incompatible argument; try next model
                        logger.warning(f"Model {model_name} returned status {response.status_code}: {response.text}")
                        break
                    else:
                        logger.warning(f"Gemini API returned status {response.status_code}: {response.text}")
                except Exception as e:
                    logger.warning(f"Error calling Gemini API ({model_name}, attempt {attempt+1}): {e}")
                    last_error = str(e)

        logger.error(f"Gemini API requests failed. Falling back to rule-based engine. Last error: {last_error}")
        fallback = self._generate_rule_based_fallback(audit_data)
        fallback["disclaimer"] = (
            "Recommendations are tailored based on page structure, content depth, and technical SEO signals."
        )
        return fallback

    def _extract_text_from_response(self, response_json: dict) -> str:
        """Safely extracts output text from Gemini response structure."""
        try:
            candidates = response_json.get("candidates", [])
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                if parts:
                    return parts[0].get("text", "")
        except Exception as e:
            logger.error(f"Failed to parse text from Gemini response: {e}")
        return ""

    def _clean_and_parse_json(self, text: str) -> dict | None:
        """Cleans potential markdown fences and parses JSON safely."""
        if not text:
            return None
        cleaned = text.strip()
        # Remove ```json and ```
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            data = json.loads(cleaned)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            # Try to locate { ... } in the text
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except Exception:
                    pass
        return None

    def _build_condensed_context(self, audit_data: dict) -> dict:
        """Builds compact payload containing only relevant findings."""
        summary = audit_data.get("summary", {})
        meta = audit_data.get("metadata", {})
        headings = audit_data.get("headings", {})
        tech = audit_data.get("technical", {})
        images = audit_data.get("images", {})
        content = audit_data.get("content_and_links", {})
        checks = audit_data.get("checks", [])
        runtime = audit_data.get("runtime_rendering") or {}
        arch = audit_data.get("site_architecture") or {}

        failed_checks = [c["name"] for c in checks if c["status"] == "failed"]
        warning_checks = [c["name"] for c in checks if c["status"] == "warning"]
        passed_checks = [c["name"] for c in checks if c["status"] == "passed"]

        return {
            "page_url": summary.get("final_url"),
            "status_code": summary.get("status_code"),
            "overall_score": summary.get("overall_score"),
            "title": meta.get("title"),
            "title_length": meta.get("title_length"),
            "meta_description": meta.get("description"),
            "meta_description_length": meta.get("description_length"),
            "canonical_url": meta.get("canonical_url"),
            "has_h1": headings.get("h1_count", 0) > 0,
            "h1_headings": headings.get("h1_list", []),
            "h2_sample": headings.get("h2_list", [])[:6],
            "total_images": images.get("total_images", 0),
            "missing_alt_images": images.get("missing_alt_count", 0),
            "word_count": content.get("word_count", 0),
            "reading_ease": content.get("reading_level", ""),
            "internal_links": content.get("internal_links_count", 0),
            "external_links": content.get("external_links_count", 0),
            "is_https": summary.get("is_https", False),
            "has_mobile_viewport": tech.get("has_mobile_viewport", False),
            "structured_data_schemas": tech.get("schema_types", []),
            "runtime_framework": runtime.get("framework", "Traditional Web"),
            "rendering_strategy": runtime.get("rendering_strategy", "Server-Rendered"),
            "crawlability_verdict": runtime.get("crawlability_verdict", "Crawlable"),
            "hydration_detected": runtime.get("hydration_payload_detected", False),
            "runtime_insights": runtime.get("runtime_insights", []),
            "internal_routes_discovered": arch.get("total_internal_links_discovered", 0),
            "key_sections_explored": arch.get("key_sections_found", []),
            "explored_subpages": [
                {"path": r.get("path"), "title": r.get("title"), "category": r.get("category")}
                for r in arch.get("explored_routes", [])
            ],
            "failed_checks_count": len(failed_checks),
            "failed_checks": failed_checks,
            "warning_checks": warning_checks,
            "passed_checks_sample": passed_checks[:5]
        }

    def _generate_rule_based_fallback(self, audit_data: dict) -> dict:
        """Deterministic generator used when Gemini API is offline or unconfigured."""
        summary = audit_data.get("summary", {})
        meta = audit_data.get("metadata", {})
        headings = audit_data.get("headings", {})
        images = audit_data.get("images", {})
        content = audit_data.get("content_and_links", {})
        checks = audit_data.get("checks", [])

        title = meta.get("title", "")
        desc = meta.get("description", "")
        h1s = headings.get("h1_list", [])

        strengths = []
        weaknesses = []
        recommendations = []
        quick_fixes = []

        if summary.get("is_https"):
            strengths.append("Page is securely delivered over HTTPS.")
        else:
            weaknesses.append("Website is not using HTTPS encryption.")
            recommendations.append({
                "priority": "High",
                "title": "Enforce HTTPS Encryption",
                "description": "Migrate website to HTTPS to secure user data and avoid browser security warnings.",
                "expected_impact": "Essential trust and security signal for both users and crawlers."
            })

        if title and 30 <= len(title) <= 60:
            strengths.append(f"Page title is well-optimized ({len(title)} characters).")
        elif not title:
            weaknesses.append("Missing <title> tag on page.")
            quick_fixes.append("Add a primary <title> tag between 30 and 60 characters.")
            recommendations.append({
                "priority": "High",
                "title": "Add Descriptive Page Title",
                "description": "Write a descriptive, keyword-relevant title tag under 60 characters.",
                "expected_impact": "Directly impacts click-through rate and topic relevance on SERPs."
            })
        else:
            weaknesses.append(f"Title length ({len(title)} chars) is outside recommended 30-60 character range.")
            quick_fixes.append("Adjust title length to 30-60 characters.")

        if desc and 70 <= len(desc) <= 160:
            strengths.append("Meta description is present with optimal length.")
        elif not desc:
            weaknesses.append("No meta description tag found.")
            quick_fixes.append("Add a compelling meta description between 70 and 160 characters.")
            recommendations.append({
                "priority": "High",
                "title": "Implement Meta Description",
                "description": "Create an informative summary of page contents between 70 and 160 characters.",
                "expected_impact": "Improves organic search snippet appeal and CTR."
            })

        if len(h1s) == 1:
            strengths.append("Structured with a single, clear H1 heading.")
        elif len(h1s) == 0:
            weaknesses.append("No H1 heading found on page.")
            quick_fixes.append("Add an H1 heading at the top of the main content.")
            recommendations.append({
                "priority": "Medium",
                "title": "Add a Primary H1 Tag",
                "description": "Include a single H1 tag summarizing the main theme of the document.",
                "expected_impact": "Improves document semantic hierarchy and accessibility."
            })
        else:
            weaknesses.append(f"Multiple ({len(h1s)}) H1 headings detected.")
            quick_fixes.append("Consolidate multiple H1 tags into a single H1 with H2 subheadings.")

        missing_alt = images.get("missing_alt_count", 0)
        if missing_alt > 0:
            weaknesses.append(f"{missing_alt} image(s) missing alt text attributes.")
            quick_fixes.append(f"Add descriptive alt attributes to {missing_alt} images.")
            recommendations.append({
                "priority": "Medium",
                "title": "Add Descriptive Image Alt Attributes",
                "description": "Ensure every image conveys its content via an alt attribute for screen readers and search bot context.",
                "expected_impact": "Enhances web accessibility compliance and image search visibility."
            })
        else:
            strengths.append("All images include descriptive alt attributes.")

        word_count = content.get("word_count", 0)
        if word_count < 300:
            weaknesses.append(f"Content volume is thin ({word_count} words).")
            recommendations.append({
                "priority": "Low",
                "title": "Expand Topical Content Depth",
                "description": "Enrich the page with thorough, useful content addressing user intent in depth.",
                "expected_impact": "Reduces bounce rates and helps search algorithms understand comprehensive topic coverage."
            })
        else:
            strengths.append(f"Healthy content volume with {word_count} words.")

        if not recommendations:
            recommendations.append({
                "priority": "Low",
                "title": "Continuous Content & Schema Monitoring",
                "description": "Maintain updated content and review Schema.org opportunities as new structured data types evolve.",
                "expected_impact": "Maintains search visibility."
            })

        suggested_title = (title if title else "Official Guide & Services | Company Name")[:60]
        suggested_desc = (
            desc if desc else "Explore comprehensive information, services, and expert insights on this official page. Discover more today."
        )[:155]
        suggested_h1 = h1s[0] if h1s else "Welcome to Our Website"

        runtime = audit_data.get("runtime_rendering") or {}
        arch = audit_data.get("site_architecture") or {}
        framework = runtime.get("framework", "Standard Web Architecture")
        strategy = runtime.get("rendering_strategy", "Server-Rendered")
        word_count = content.get("word_count", 0)

        overview_p1 = f"{title or 'This website'} provides digital content at {summary.get('final_url', 'the analyzed address')}. The document contains approximately {word_count} words with an estimated reading time of {content.get('reading_time_min', 1)} minute(s)."
        if desc:
            overview_p1 += f" Its declared meta description conveys: \"{desc}\"."

        explored_paths = [r.get("path") for r in arch.get("explored_routes", []) if r.get("path")]
        if explored_paths:
            overview_p2 = f"The site architecture presents {arch.get('total_internal_links_discovered', len(explored_paths))} discovered internal pathways with primary navigation across {', '.join(explored_paths[:4])}, reflecting a structured multi-page layout."
        else:
            overview_p2 = f"Content structure is focused on direct presentation with {content.get('internal_links_count', 0)} internal navigation links and {content.get('external_links_count', 0)} outbound references."

        detailed_overview = f"{overview_p1}\n\n{overview_p2}"
        rendering_verdict = f"Built with {framework} running under a {strategy} architecture ({runtime.get('crawlability_verdict', 'Crawlable')})."

        return {
            "website_summary": f"Audit performed on {summary.get('final_url', 'target URL')}. The page returned status {summary.get('status_code', 200)} with an overall SEO health score of {summary.get('overall_score', 0)}/100.",
            "detailed_page_overview": detailed_overview,
            "rendering_and_architecture_verdict": rendering_verdict,
            "seo_strengths": strengths or ["Foundational HTML structure is intact."],
            "seo_weaknesses": weaknesses or ["No critical structural errors found."],
            "prioritized_recommendations": recommendations,
            "quick_fixes": quick_fixes or ["Review image compression and cache policies."],
            "long_term_improvements": [
                "Implement JSON-LD Schema markup for rich snippet eligibility.",
                "Build out topic clusters and internal linking between related pages."
            ],
            "suggested_title_tag": suggested_title,
            "suggested_meta_description": suggested_desc,
            "suggested_h1": suggested_h1,
            "is_ai_generated": False
        }
