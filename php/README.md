# AI URL Analyzer — PHP CMS & Diagnostic Subsystem

## Overview
This PHP enterprise subsystem provides CMS integration, DOM parsing via `DOMDocument` and `Symfony\Component\DomCrawler`, and WordPress SEO bridge integration for AI URL Analyzer 4.0.

## Modules
- **`CmsAuditClient.php`**: Server-side PHP audit client that fetches and inspects remote or local CMS endpoints via cURL and XPath DOM extraction.
- **`WordPressSeoBridge.php`**: WordPress action/filter bridge that injects diagnostic markers, registers REST API endpoints (`/wp-json/ai-analyzer/v1/site-diagnostics`), and reports active SEO plugins (Yoast, Rank Math, AIOSEO).
- **`EnvironmentInspector.php`**: Modern server & client hints telemetry inspector replacing legacy `get_browser()`.
- **`SchemaValidator.php`**: Comprehensive JSON-LD syntax and Schema.org validator checking Person and Organization entities and `@graph` integrity.

## Installation
```bash
composer install
```
Requirements:
- PHP >= 8.1
- `ext-curl`, `ext-dom`, `ext-libxml`
- `symfony/dom-crawler`
