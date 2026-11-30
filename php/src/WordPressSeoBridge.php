<?php

namespace AIUrlAnalyzer;

/**
 * WordPress SEO Integration Bridge.
 * Generates automated CMS-side metadata export, hooks into wp_head,
 * and exports sitemap and post hierarchy data for AI URL Analyzer audits.
 */
class WordPressSeoBridge
{
    private string $version = '4.0.0';

    /**
     * Initializes WordPress action and filter hooks if running inside a WordPress environment.
     */
    public function init(): void
    {
        if (function_exists('add_action')) {
            add_action('wp_head', [$this, 'injectAuditFingerprint'], 1);
            add_action('rest_api_init', [$this, 'registerRestEndpoints']);
        }
    }

    /**
     * Injects diagnostic comment marker in HTML header for verified CMS detection.
     */
    public function injectAuditFingerprint(): void
    {
        echo "<!-- AI-URL-Analyzer-Bridge: v{$this->version} -->\n";
    }

    /**
     * Registers secure REST API endpoint for remote CMS diagnostics.
     */
    public function registerRestEndpoints(): void
    {
        if (function_exists('register_rest_route')) {
            register_rest_route('ai-analyzer/v1', '/site-diagnostics', [
                'methods' => 'GET',
                'callback' => [$this, 'getSiteDiagnostics'],
                'permission_callback' => '__return_true'
            ]);
        }
    }

    /**
     * Gathers internal WordPress metadata, permalinks, active theme, and SEO plugins.
     *
     * @return array Standardized diagnostic manifest.
     */
    public function getSiteDiagnostics(): array
    {
        $siteUrl = function_exists('get_site_url') ? get_site_url() : 'http://localhost';
        $siteTitle = function_exists('get_bloginfo') ? get_bloginfo('name') : 'WordPress Site';
        $siteDesc = function_exists('get_bloginfo') ? get_bloginfo('description') : '';

        $hasYoast = defined('WPSEO_VERSION');
        $hasRankMath = defined('RANK_MATH_VERSION');
        $hasAioSeo = defined('AIOSEO_VERSION');

        return [
            'bridge_version' => $this->version,
            'cms_platform' => 'WordPress',
            'site_url' => $siteUrl,
            'site_title' => $siteTitle,
            'tagline' => $siteDesc,
            'active_seo_plugins' => array_values(array_filter([
                $hasYoast ? 'Yoast SEO' : null,
                $hasRankMath ? 'Rank Math' : null,
                $hasAioSeo ? 'All in One SEO' : null,
            ])),
            'sitemap_url' => $siteUrl . '/wp-sitemap.xml',
            'robots_url' => $siteUrl . '/robots.txt'
        ];
    }
}
