<?php

namespace AIUrlAnalyzer;

/**
 * Modern PHP Environment & Browser Telemetry Inspector.
 * Replaces obsolete get_browser() with Client Hints (Sec-CH-UA) and typed diagnostics.
 */
class EnvironmentInspector
{
    /**
     * Inspects current PHP execution environment and client request headers.
     *
     * @param array|null $server Superglobal $_SERVER or custom header array.
     * @return array Standardized telemetry profile.
     */
    public static function inspect(?array $server = null): array
    {
        $s = $server ?? $_SERVER;

        $ua = $s['HTTP_USER_AGENT'] ?? 'Unknown Agent';
        $chUa = $s['HTTP_SEC_CH_UA'] ?? '';
        $chPlatform = trim($s['HTTP_SEC_CH_UA_PLATFORM'] ?? '', '"');
        $chMobile = $s['HTTP_SEC_CH_UA_MOBILE'] ?? '';

        $browser = 'Unknown Browser';
        $layoutEngine = 'Standard';

        if (str_contains($ua, 'Edg/')) {
            $browser = 'Microsoft Edge';
            $layoutEngine = 'Blink';
        } elseif (str_contains($ua, 'Chrome/') && !str_contains($ua, 'Chromium/')) {
            $browser = 'Google Chrome';
            $layoutEngine = 'Blink';
        } elseif (str_contains($ua, 'Firefox/')) {
            $browser = 'Mozilla Firefox';
            $layoutEngine = 'Gecko';
        } elseif (str_contains($ua, 'Safari/') && !str_contains($ua, 'Chrome/')) {
            $browser = 'Apple Safari';
            $layoutEngine = 'WebKit';
        }

        $os = $chPlatform ?: 'Unknown OS';
        if ($os === 'Unknown OS') {
            if (str_contains($ua, 'Windows NT 10.0')) $os = 'Windows 10/11';
            elseif (str_contains($ua, 'Macintosh')) $os = 'macOS';
            elseif (str_contains($ua, 'Linux')) $os = 'Linux';
            elseif (str_contains($ua, 'Android')) $os = 'Android';
            elseif (str_contains($ua, 'iPhone')) $os = 'iOS';
        }

        return [
            'client' => [
                'browser_name' => $browser,
                'layout_engine' => $layoutEngine,
                'os_name' => $os,
                'is_mobile' => ($chMobile === '?1' || preg_match('/mobi|android|iphone/i', $ua)),
                'client_hints_present' => !empty($chUa || $chPlatform)
            ],
            'server' => [
                'php_version' => PHP_VERSION,
                'sapi_name' => PHP_SAPI,
                'os_family' => PHP_OS_FAMILY,
                'curl_available' => extension_loaded('curl'),
                'dom_available' => extension_loaded('dom'),
                'libxml_version' => defined('LIBXML_DOTTED_VERSION') ? LIBXML_DOTTED_VERSION : 'N/A'
            ]
        ];
    }
}
