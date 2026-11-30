<?php

namespace AIUrlAnalyzer;

use Exception;

/**
 * Enterprise PHP CMS Audit Client.
 * Inspects remote or local WordPress / CMS endpoints using cURL and DOMDocument.
 * Extracts metadata, canonical tags, heading structure, and asset manifests.
 */
class CmsAuditClient
{
    private int $timeout;
    private string $userAgent;

    public function __construct(int $timeout = 20, string $userAgent = 'AI-URL-Analyzer/4.0 PHP-Client')
    {
        $this->timeout = $timeout;
        $this->userAgent = $userAgent;
    }

    /**
     * Audits a CMS URL and returns structured diagnostics.
     *
     * @param string $url Target webpage URL.
     * @return array Standardized audit dictionary.
     * @throws Exception If fetch fails.
     */
    public function auditUrl(string $url): array
    {
        $startTime = microtime(true);
        $ch = curl_init();
        curl_setopt_array($ch, [
            CURLOPT_URL => $url,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_FOLLOWLOCATION => true,
            CURLOPT_MAXREDIRS => 4,
            CURLOPT_TIMEOUT => $this->timeout,
            CURLOPT_USERAGENT => $this->userAgent,
            CURLOPT_SSL_VERIFYPEER => true,
            CURLOPT_SSL_VERIFYHOST => 2,
            CURLOPT_HEADER => true,
        ]);

        $rawResponse = curl_exec($ch);
        $httpCode = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $headerSize = curl_getinfo($ch, CURLINFO_HEADER_SIZE);
        $effectiveUrl = (string)curl_getinfo($ch, CURLINFO_EFFECTIVE_URL);
        $curlError = curl_error($ch);
        curl_close($ch);

        if ($rawResponse === false) {
            throw new Exception("cURL fetch failed: " . $curlError);
        }

        $headersRaw = substr($rawResponse, 0, $headerSize);
        $html = substr($rawResponse, $headerSize);
        $durationMs = (int)round((microtime(true) - $startTime) * 1000);

        return [
            'status_code' => $httpCode,
            'final_url' => $effectiveUrl,
            'response_time_ms' => $durationMs,
            'is_https' => str_starts_with(strtolower($effectiveUrl), 'https://'),
            'parsed_data' => $this->parseHtml($html, $effectiveUrl),
            'server_headers' => $this->parseHeaders($headersRaw)
        ];
    }

    private function parseHtml(string $html, string $finalUrl): array
    {
        if (empty(trim($html))) {
            return ['error' => 'Empty HTML payload'];
        }

        $dom = new \DOMDocument();
        libxml_use_internal_errors(true);
        @$dom->loadHTML('<?xml encoding="utf-8" ?>' . $html, LIBXML_NOERROR | LIBXML_NOWARNING);
        libxml_clear_errors();

        $xpath = new \DOMXPath($dom);

        // Title
        $titleNode = $xpath->query('//title')->item(0);
        $title = $titleNode ? trim($titleNode->textContent) : '';

        // Meta Description
        $descNode = $xpath->query('//meta[translate(@name, "DESCRIPTION", "description")="description"]/@content')->item(0);
        $description = $descNode ? trim($descNode->textContent) : '';

        // Canonical
        $canonNode = $xpath->query('//link[translate(@rel, "CANONICAL", "canonical")="canonical"]/@href')->item(0);
        $canonical = $canonNode ? trim($canonNode->textContent) : '';

        // Headings H1-H3
        $headings = [];
        for ($i = 1; $i <= 6; $i++) {
            $hNodes = $xpath->query("//h{$i}");
            $headings["h{$i}_count"] = $hNodes ? $hNodes->length : 0;
        }

        // Scripts & Stylesheets
        $scriptNodes = $xpath->query('//script');
        $styleNodes = $xpath->query('//link[@rel="stylesheet"]');
        $imgNodes = $xpath->query('//img');
        $imgWithoutAlt = $xpath->query('//img[not(@alt) or normalize-space(@alt)=""]');

        return [
            'title' => $title,
            'title_length' => mb_strlen($title),
            'meta_description' => $description,
            'meta_description_length' => mb_strlen($description),
            'canonical_url' => $canonical,
            'headings' => $headings,
            'total_scripts' => $scriptNodes ? $scriptNodes->length : 0,
            'total_stylesheets' => $styleNodes ? $styleNodes->length : 0,
            'total_images' => $imgNodes ? $imgNodes->length : 0,
            'images_missing_alt' => $imgWithoutAlt ? $imgWithoutAlt->length : 0
        ];
    }

    private function parseHeaders(string $headersRaw): array
    {
        $headers = [];
        $lines = explode("\r\n", $headersRaw);
        foreach ($lines as $line) {
            if (str_contains($line, ':')) {
                [$k, $v] = explode(':', $line, 2);
                $headers[strtolower(trim($k))] = trim($v);
            }
        }
        return $headers;
    }
}
