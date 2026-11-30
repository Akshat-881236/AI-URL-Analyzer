<?php

namespace AIUrlAnalyzer;

/**
 * Enterprise PHP JSON-LD & Schema.org Validator.
 * Validates syntax, nested @graph nodes, and Person / Organization schema completeness.
 */
class SchemaValidator
{
    /**
     * Validates an extracted JSON-LD string or associative array.
     *
     * @param string|array $jsonLd Raw JSON or decoded array.
     * @return array Validation status, detected types, errors, and recommendations.
     */
    public function validate($jsonLd): array
    {
        $data = is_string($jsonLd) ? json_decode($jsonLd, true) : $jsonLd;

        if (json_last_error() !== JSON_ERROR_NONE || !is_array($data)) {
            return [
                'is_valid_json' => false,
                'error' => 'Malformed JSON syntax: ' . json_last_error_msg(),
                'detected_types' => []
            ];
        }

        $types = [];
        $issues = [];
        $this->extractTypesAndCheck($data, $types, $issues);

        return [
            'is_valid_json' => true,
            'has_schema_context' => isset($data['@context']) && str_contains($data['@context'], 'schema.org'),
            'detected_types' => array_unique($types),
            'validation_issues' => $issues,
            'is_schema_compliant' => empty($issues)
        ];
    }

    private function extractTypesAndCheck(array $node, array &$types, array &$issues): void
    {
        if (isset($node['@type'])) {
            $type = is_array($node['@type']) ? implode(', ', $node['@type']) : $node['@type'];
            $types[] = $type;

            // Person validation
            if ($type === 'Person' && empty($node['name'])) {
                $issues[] = "Person entity is missing mandatory 'name' property.";
            }

            // Organization validation
            if ($type === 'Organization') {
                if (empty($node['name'])) {
                    $issues[] = "Organization entity is missing mandatory 'name' property.";
                }
                if (empty($node['url'])) {
                    $issues[] = "Organization entity is missing recommended 'url' property.";
                }
            }
        }

        // Recurse @graph or children
        if (isset($node['@graph']) && is_array($node['@graph'])) {
            foreach ($node['@graph'] as $child) {
                if (is_array($child)) {
                    $this->extractTypesAndCheck($child, $types, $issues);
                }
            }
        }
    }
}
