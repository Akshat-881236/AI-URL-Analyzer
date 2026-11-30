"""
services/source_code_engine.py
==============================
Module 3: Source Code Extraction, Static Code Intelligence, and Public Asset Bundler.
Inspects public HTML, embedded JavaScript, stylesheets, and applies multi-language
static quality rules (HTML, JS, Python, PHP, Java, CSS).
Generates downloadable ZIP bundles of audited public frontend assets.
"""

from __future__ import annotations

import io
import json
import logging
import re
import urllib.parse
import zipfile
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup

logger = logging.getLogger("ai_url_analyzer.source_code")


@dataclass
class CodeQualityIssue:
    category: str  # security, performance, accessibility, maintainability
    language: str  # html, javascript, css, php, python, java
    severity: str  # error, warning, info
    rule_id: str
    message: str
    evidence: str
    recommendation: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AssetManifestItem:
    asset_type: str  # html, script, stylesheet, image, font, media
    url: str
    relative_path: str
    size_bytes: int
    is_external: bool
    integrity: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SourceCodeReport:
    url: str
    timestamp: str
    html_metrics: Dict[str, Any]
    javascript_metrics: Dict[str, Any]
    css_metrics: Dict[str, Any]
    security_findings: List[Dict[str, Any]]
    quality_issues: List[Dict[str, Any]]
    assets_discovered: List[Dict[str, Any]]
    summary: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class SourceCodeEngine:
    """
    Analyzes page source code and extracts assets safely without downloading
    disallowed/internal files or executing untrusted code.
    """

    # Secret / credential leak regex patterns
    SECRET_PATTERNS = [
        ("Google API Key", re.compile(r"AIza[0-9A-Za-z-_]{35}")),
        ("Stripe Live Key", re.compile(r"sk_live_[0-9a-zA-Z]{24}")),
        ("Generic Private Key", re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----")),
        ("AWS Access Key ID", re.compile(r"AKIA[0-9A-Z]{16}")),
        ("GitHub Personal Token", re.compile(r"gh[pous]_[0-9a-zA-Z]{36}")),
        ("Generic Password in URL", re.compile(r"://[a-zA-Z0-9_\-]+:([a-zA-Z0-9_@#!$%^&*()-]+)@")),
    ]

    DEPRECATED_HTML_TAGS = {"font", "center", "marquee", "blink", "frame", "frameset", "big", "strike", "tt", "acronym"}
    SEMANTIC_TAGS = {"main", "nav", "header", "footer", "article", "aside", "section", "figure", "figcaption"}

    def __init__(self, target_url: str, html_content: str):
        self.target_url = target_url
        self.html_content = html_content or ""
        self.parsed_url = urllib.parse.urlparse(target_url)
        self.soup = BeautifulSoup(self.html_content, "html.parser")
        self.issues: List[CodeQualityIssue] = []
        self.assets: List[AssetManifestItem] = []

    def analyze(self) -> SourceCodeReport:
        """Runs the complete multi-language static code analysis."""
        from datetime import datetime, timezone

        html_metrics = self._analyze_html()
        js_metrics = self._analyze_javascript()
        css_metrics = self._analyze_css()
        security_findings = self._scan_security_risks()
        multi_lang_findings = self._analyze_multi_language_patterns()

        all_issues = [issue.to_dict() for issue in self.issues]

        # Scoring code quality (0-100)
        penalty = sum(
            15 if item["severity"] == "error" else 5 if item["severity"] == "warning" else 1
            for item in all_issues
        )
        quality_score = max(10, min(100, 100 - penalty))

        summary = {
            "code_quality_score": quality_score,
            "total_issues": len(all_issues),
            "errors": sum(1 for item in all_issues if item["severity"] == "error"),
            "warnings": sum(1 for item in all_issues if item["severity"] == "warning"),
            "info": sum(1 for item in all_issues if item["severity"] == "info"),
            "total_assets_found": len(self.assets),
            "inline_script_count": js_metrics.get("inline_scripts_count", 0),
            "external_script_count": js_metrics.get("external_scripts_count", 0),
            "stylesheet_count": css_metrics.get("external_stylesheets_count", 0),
        }

        return SourceCodeReport(
            url=self.target_url,
            timestamp=datetime.now(timezone.utc).isoformat(),
            html_metrics=html_metrics,
            javascript_metrics=js_metrics,
            css_metrics=css_metrics,
            security_findings=security_findings,
            quality_issues=all_issues,
            assets_discovered=[asset.to_dict() for asset in self.assets],
            summary=summary,
        )

    def _analyze_html(self) -> Dict[str, Any]:
        """Validates HTML structure, semantics, and standards."""
        has_doctype = bool(re.match(r"^\s*<!DOCTYPE\s+html", self.html_content, re.IGNORECASE))
        if not has_doctype:
            self.issues.append(CodeQualityIssue(
                category="maintainability",
                language="html",
                severity="warning",
                rule_id="HTML-NO-DOCTYPE",
                message="Missing standard <!DOCTYPE html> declaration.",
                evidence="Document begins without HTML5 DOCTYPE.",
                recommendation="Add <!DOCTYPE html> at the very beginning of the document to trigger standards mode."
            ))

        # Check deprecated tags
        found_deprecated = []
        for tag in self.DEPRECATED_HTML_TAGS:
            elements = self.soup.find_all(tag)
            if elements:
                found_deprecated.append(tag)
                self.issues.append(CodeQualityIssue(
                    category="maintainability",
                    language="html",
                    severity="warning",
                    rule_id=f"HTML-DEPRECATED-{tag.upper()}",
                    message=f"Usage of deprecated HTML tag <{tag}>.",
                    evidence=f"Found {len(elements)} occurrence(s) of <{tag}>.",
                    recommendation=f"Replace obsolete <{tag}> with modern CSS styling and semantic containers."
                ))

        # Check semantic containers
        present_semantics = [tag for tag in self.SEMANTIC_TAGS if self.soup.find(tag)]
        missing_main = self.soup.find("main") is None
        if missing_main:
            self.issues.append(CodeQualityIssue(
                category="accessibility",
                language="html",
                severity="warning",
                rule_id="HTML-NO-MAIN",
                message="No <main> landmark found in document.",
                evidence="Screen readers cannot jump directly to primary content.",
                recommendation="Wrap the primary page content inside a <main role='main'> element."
            ))

        # Register HTML asset
        self.assets.append(AssetManifestItem(
            asset_type="html",
            url=self.target_url,
            relative_path="index.html",
            size_bytes=len(self.html_content.encode("utf-8")),
            is_external=False,
        ))

        return {
            "has_doctype": has_doctype,
            "html_length_bytes": len(self.html_content.encode("utf-8")),
            "deprecated_tags_found": found_deprecated,
            "semantic_tags_present": present_semantics,
            "has_main_landmark": not missing_main,
            "total_elements": len(self.soup.find_all()),
        }

    def _analyze_javascript(self) -> Dict[str, Any]:
        """Inspects scripts, inline event handlers, and dangerous APIs."""
        scripts = self.soup.find_all("script")
        inline_scripts = []
        external_scripts = []
        dangerous_calls = []

        for idx, s in enumerate(scripts):
            src = s.get("src")
            if src:
                abs_url = urllib.parse.urljoin(self.target_url, src)
                is_ext = urllib.parse.urlparse(abs_url).netloc != self.parsed_url.netloc
                external_scripts.append(abs_url)
                self.assets.append(AssetManifestItem(
                    asset_type="script",
                    url=abs_url,
                    relative_path=f"assets/js/script_{idx}.js",
                    size_bytes=0,
                    is_external=is_ext,
                    integrity=s.get("integrity"),
                ))

                # Check if script is loaded over HTTP on an HTTPS site
                if self.target_url.startswith("https://") and abs_url.startswith("http://"):
                    self.issues.append(CodeQualityIssue(
                        category="security",
                        language="javascript",
                        severity="error",
                        rule_id="SEC-MIXED-CONTENT-SCRIPT",
                        message=f"Mixed Content: External script loaded over insecure HTTP: {abs_url}",
                        evidence=f"<script src='{abs_url}'>",
                        recommendation="Load all external scripts strictly over HTTPS to prevent MITM code injection."
                    ))
            else:
                code = s.string or ""
                inline_scripts.append(code)

                # Scan inline JS for dangerous methods
                if re.search(r"\beval\s*\(", code):
                    dangerous_calls.append("eval()")
                    self.issues.append(CodeQualityIssue(
                        category="security",
                        language="javascript",
                        severity="error",
                        rule_id="SEC-JS-EVAL",
                        message="Direct use of eval() in inline JavaScript.",
                        evidence="eval() execution detected in script block.",
                        recommendation="Avoid eval(); use JSON.parse() or structured logic to prevent arbitrary code execution."
                    ))

                if re.search(r"\bdocument\.write\s*\(", code):
                    dangerous_calls.append("document.write()")
                    self.issues.append(CodeQualityIssue(
                        category="performance",
                        language="javascript",
                        severity="warning",
                        rule_id="PERF-DOCUMENT-WRITE",
                        message="document.write() detected in script.",
                        evidence="document.write() pauses DOM parser and harms LCP/FCP.",
                        recommendation="Use modern DOM manipulation APIs (e.g., textContent, appendChild)."
                    ))

                if re.search(r"\.innerHTML\s*=", code):
                    dangerous_calls.append("innerHTML assignment")
                    self.issues.append(CodeQualityIssue(
                        category="security",
                        language="javascript",
                        severity="warning",
                        rule_id="SEC-INNERHTML-ASSIGNMENT",
                        message="Direct innerHTML assignment in inline script.",
                        evidence=".innerHTML = detected. May be vulnerable to DOM-based XSS if unsanitized.",
                        recommendation="Use textContent or a sanitizer library (e.g., DOMPurify) before injecting HTML."
                    ))

        # Check inline event handlers (onclick, onload, etc.)
        inline_handlers = []
        for tag in self.soup.find_all(True):
            for attr in list(tag.attrs.keys()):
                if attr.lower().startswith("on"):
                    inline_handlers.append(f"{tag.name}[{attr}]")

        if inline_handlers:
            self.issues.append(CodeQualityIssue(
                category="maintainability",
                language="javascript",
                severity="warning",
                rule_id="JS-INLINE-EVENT-HANDLERS",
                message=f"Detected {len(inline_handlers)} inline event handlers (e.g. onclick, onload).",
                evidence=", ".join(inline_handlers[:5]) + ("..." if len(inline_handlers) > 5 else ""),
                recommendation="Separate behavior from markup by using addEventListener() and a strict CSP."
            ))

        return {
            "total_scripts": len(scripts),
            "external_scripts_count": len(external_scripts),
            "inline_scripts_count": len(inline_scripts),
            "external_scripts": external_scripts[:20],
            "dangerous_calls_detected": list(set(dangerous_calls)),
            "inline_event_handler_count": len(inline_handlers),
        }

    def _analyze_css(self) -> Dict[str, Any]:
        """Inspects stylesheets, inline style attributes, and render-blocking resources."""
        link_stylesheets = self.soup.find_all("link", rel=lambda r: r and "stylesheet" in r)
        inline_style_tags = self.soup.find_all("style")
        tags_with_inline_style = self.soup.find_all(style=True)

        stylesheets = []
        for idx, link in enumerate(link_stylesheets):
            href = link.get("href")
            if href:
                abs_url = urllib.parse.urljoin(self.target_url, href)
                is_ext = urllib.parse.urlparse(abs_url).netloc != self.parsed_url.netloc
                stylesheets.append(abs_url)
                self.assets.append(AssetManifestItem(
                    asset_type="stylesheet",
                    url=abs_url,
                    relative_path=f"assets/css/style_{idx}.css",
                    size_bytes=0,
                    is_external=is_ext,
                    integrity=link.get("integrity"),
                ))

        # Excessive inline style tags warning
        if len(inline_style_tags) > 3:
            self.issues.append(CodeQualityIssue(
                category="performance",
                language="css",
                severity="info",
                rule_id="CSS-MULTIPLE-INLINE-STYLES",
                message=f"Page contains {len(inline_style_tags)} separate inline <style> blocks.",
                evidence=f"{len(inline_style_tags)} style blocks in HTML.",
                recommendation="Consolidate inline styles into external cached stylesheets."
            ))

        # Heavy inline style attribute count
        if len(tags_with_inline_style) > 30:
            self.issues.append(CodeQualityIssue(
                category="maintainability",
                language="css",
                severity="warning",
                rule_id="CSS-EXCESSIVE-INLINE-STYLES",
                message=f"Found {len(tags_with_inline_style)} HTML elements with inline 'style' attributes.",
                evidence=f"{len(tags_with_inline_style)} elements use style='...'.",
                recommendation="Extract repeated inline styling into reusable CSS utility classes."
            ))

        return {
            "external_stylesheets_count": len(stylesheets),
            "inline_style_blocks": len(inline_style_tags),
            "elements_with_inline_style": len(tags_with_inline_style),
            "stylesheets": stylesheets[:20],
        }

    def _scan_security_risks(self) -> List[Dict[str, Any]]:
        """Scans the source code for hardcoded API keys, tokens, or plaintext credentials."""
        findings = []
        for name, pattern in self.SECRET_PATTERNS:
            matches = pattern.findall(self.html_content)
            if matches:
                findings.append({
                    "type": name,
                    "count": len(matches),
                    "risk": "CRITICAL" if "Key" in name or "Token" in name else "HIGH",
                    "description": f"Potential exposed {name} detected in public client-side markup."
                })
                self.issues.append(CodeQualityIssue(
                    category="security",
                    language="security",
                    severity="error",
                    rule_id=f"SEC-EXPOSED-{name.upper().replace(' ', '-')}",
                    message=f"High risk: Possible exposed {name} detected in HTML source.",
                    evidence=f"Pattern match for {name}.",
                    recommendation="Immediately rotate the exposed credential and store all secret tokens on the secure backend."
                ))
        return findings

    def _analyze_multi_language_patterns(self) -> List[Dict[str, Any]]:
        """
        Inspects full-stack clues in source and applies static rules
        for modern Python, PHP, Java, and JS stacks.
        """
        findings = []

        # Check for PHP stack indicators or debug logs
        if re.search(r"Fatal error:.*in .*\.php", self.html_content, re.IGNORECASE):
            findings.append({"stack": "PHP", "detail": "PHP stack trace leaked in HTML source."})
            self.issues.append(CodeQualityIssue(
                category="security",
                language="php",
                severity="error",
                rule_id="PHP-LEAKED-STACKTRACE",
                message="PHP runtime error stack trace exposed to users.",
                evidence="Fatal error in PHP file found in response body.",
                recommendation="Disable display_errors in php.ini and log errors securely to server files."
            ))

        # Check for Java stack trace indicators
        if re.search(r"Exception in thread|java\.lang\.[A-Za-z]+Exception", self.html_content):
            findings.append({"stack": "Java", "detail": "Java exception stack trace visible in HTML."})
            self.issues.append(CodeQualityIssue(
                category="security",
                language="java",
                severity="error",
                rule_id="JAVA-LEAKED-STACKTRACE",
                message="Java exception stack trace exposed in response.",
                evidence="java.lang exception signature detected.",
                recommendation="Configure custom error handling in Spring Boot / Servlet web.xml to suppress server traces."
            ))

        # Check for Python traceback indicators
        if re.search(r"Traceback \(most recent call last\):", self.html_content):
            findings.append({"stack": "Python", "detail": "Python Traceback leaked in HTML."})
            self.issues.append(CodeQualityIssue(
                category="security",
                language="python",
                severity="error",
                rule_id="PY-LEAKED-TRACEBACK",
                message="Python traceback leaked to client.",
                evidence="Traceback (most recent call last) detected.",
                recommendation="Ensure FLASK_ENV=production and DEBUG=False so internal traces are never rendered."
            ))

        return findings

    def generate_asset_zip(self) -> io.BytesIO:
        """
        Packages the discovered public frontend markup and asset manifest into
        a secure downloadable ZIP in memory.
        """
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            # 1. Main HTML document
            zf.writestr("source/index.html", self.html_content)

            # 2. Manifest JSON
            manifest_data = {
                "audit_target": self.target_url,
                "domain": self.parsed_url.netloc,
                "exported_files": [a.to_dict() for a in self.assets],
                "issues_detected": [i.to_dict() for i in self.issues],
                "generator": "AI-URL-Analyzer-v4.0",
            }
            zf.writestr("manifest.json", json.dumps(manifest_data, indent=2))

            # 3. Readme instructions
            readme_text = (
                f"# Frontend Source Code Audit Snapshot\n\n"
                f"- **Target URL:** {self.target_url}\n"
                f"- **Generated By:** AI URL Analyzer 4.0\n\n"
                f"This archive contains the inspected public HTML and metadata manifest.\n"
                f"Refer to `manifest.json` for discovered remote assets and static code quality findings.\n"
            )
            zf.writestr("README.md", readme_text)

        zip_buffer.seek(0)
        return zip_buffer
