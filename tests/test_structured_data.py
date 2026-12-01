import pytest
from services.structured_data_engine import StructuredDataEngine

HTML_WITH_JSON_LD = """
<!DOCTYPE html>
<html>
<head>
    <title>Author Portfolio</title>
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": "Jane Developer",
        "url": "https://example.com/jane",
        "jobTitle": "Lead Architect",
        "worksFor": {
            "@type": "Organization",
            "name": "Acme Corp"
        }
    }
    </script>
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": 1,
                "name": "Home",
                "item": "https://example.com"
            },
            {
                "@type": "ListItem",
                "position": 2,
                "name": "Jane",
                "item": "https://example.com/jane"
            }
        ]
    }
    </script>
</head>
<body>
    <div itemscope itemtype="http://schema.org/Product">
        <span itemprop="name">Widget Pro</span>
    </div>
</body>
</html>
"""


def test_structured_data_validation():
    engine = StructuredDataEngine("https://example.com", HTML_WITH_JSON_LD)
    report = engine.analyze()

    assert report.has_structured_data is True
    assert "Person" in report.schema_types
    assert "BreadcrumbList" in report.schema_types
    assert len(report.syntax_errors) == 0
    assert report.score >= 80

    # Person schema check
    person_entity = next((e for e in report.validated_entities if e["schema_type"] == "Person"), None)
    assert person_entity is not None
    assert person_entity["is_valid"] is True
    assert len(person_entity["missing_required_fields"]) == 0

    # Microdata check
    assert len(report.microdata_items) == 1
    assert report.microdata_items[0]["type"] == "Product"

    # Graph check
    assert len(report.graph_nodes) >= 3
    assert len(report.graph_edges) >= 2

    # Owner & Organization + Hyperlinks summary checks
    assert len(report.owner_and_organization) >= 1
    assert any(o["name"] == "Jane Developer" and o["primary_url"] == "https://example.com/jane" for o in report.owner_and_organization)
    assert any(o["name"] == "Acme Corp" for o in report.owner_and_organization)
    assert len(report.entity_summaries) >= 2
    assert any(len(s.get("links", [])) > 0 for s in report.entity_summaries)
    assert len(report.relationship_summaries) >= 2


def test_structured_data_syntax_error():
    broken_html = '<script type="application/ld+json">{ invalid json, }</script>'
    engine = StructuredDataEngine("https://example.com", broken_html)
    report = engine.analyze()
    assert len(report.syntax_errors) >= 1
