"""
services/structured_data_engine.py
==================================
Module 4: Advanced Structured Data & JSON-LD Intelligence.
Inspects and validates Schema.org entities (Person, Organization, WebSite,
BreadcrumbList, FAQPage, Article), Microdata, OpenGraph, and XML sitemaps.
Builds an entity relationship graph for interactive dashboard exploration.
"""

from __future__ import annotations

import json
import logging
import re
import urllib.parse
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from bs4 import BeautifulSoup

logger = logging.getLogger("ai_url_analyzer.structured_data")


@dataclass
class SchemaValidationResult:
    schema_type: str
    is_valid: bool
    missing_required_fields: List[str]
    missing_recommended_fields: List[str]
    errors: List[str]
    warnings: List[str]
    raw_data: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SchemaGraphNode:
    id: str
    label: str
    type: str
    properties: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SchemaGraphEdge:
    source: str
    target: str
    relationship: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class StructuredDataReport:
    has_structured_data: bool
    total_schemas_found: int
    schema_types: List[str]
    validated_entities: List[Dict[str, Any]]
    graph_nodes: List[Dict[str, Any]]
    graph_edges: List[Dict[str, Any]]
    microdata_items: List[Dict[str, Any]]
    syntax_errors: List[str]
    sitemap_info: Dict[str, Any]
    score: int  # 0 to 100

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class StructuredDataEngine:
    """Deep Schema.org and JSON-LD structural analyzer."""

    SCHEMA_REQUIREMENTS: Dict[str, Dict[str, List[str]]] = {
        "Person": {
            "required": ["name"],
            "recommended": ["url", "image", "jobTitle", "worksFor", "sameAs"],
        },
        "Organization": {
            "required": ["name"],
            "recommended": ["url", "logo", "contactPoint", "sameAs", "address"],
        },
        "WebSite": {
            "required": ["name", "url"],
            "recommended": ["potentialAction", "description", "publisher"],
        },
        "BreadcrumbList": {
            "required": ["itemListElement"],
            "recommended": ["name"],
        },
        "FAQPage": {
            "required": ["mainEntity"],
            "recommended": [],
        },
        "Article": {
            "required": ["headline", "author", "datePublished"],
            "recommended": ["image", "publisher", "dateModified", "description"],
        },
        "BlogPosting": {
            "required": ["headline", "author", "datePublished"],
            "recommended": ["image", "publisher", "dateModified"],
        },
        "Product": {
            "required": ["name", "image"],
            "recommended": ["description", "offers", "brand", "aggregateRating"],
        },
    }

    def __init__(self, target_url: str, html_content: str):
        self.target_url = target_url
        self.html_content = html_content or ""
        self.soup = BeautifulSoup(self.html_content, "html.parser")
        self.raw_json_ld_blocks: List[Any] = []
        self.syntax_errors: List[str] = []
        self.validated_entities: List[SchemaValidationResult] = []
        self.nodes: List[SchemaGraphNode] = []
        self.edges: List[SchemaGraphEdge] = []
        self.node_ids: Set[str] = set()

    def analyze(self) -> StructuredDataReport:
        """Parses all structured data formats, validates against specs, and builds graph."""
        self._extract_json_ld()
        microdata_items = self._extract_microdata()
        self._validate_all_schemas()
        self._build_graph()
        sitemap_info = self._analyze_sitemap_clues()

        total_found = len(self.validated_entities) + len(microdata_items)
        has_sd = total_found > 0

        # Score calculation: 0 - 100
        score = 0
        if has_sd:
            valid_entities = sum(1 for e in self.validated_entities if e.is_valid)
            ratio = (valid_entities / max(1, len(self.validated_entities))) if self.validated_entities else 0.5
            base = 60 + int(30 * ratio)
            if not self.syntax_errors:
                base += 10
            score = min(100, max(20, base))
        else:
            score = 15  # Minimum baseline for having no schema

        schema_types = list(set([e.schema_type for e in self.validated_entities]))

        return StructuredDataReport(
            has_structured_data=has_sd,
            total_schemas_found=total_found,
            schema_types=schema_types,
            validated_entities=[e.to_dict() for e in self.validated_entities],
            graph_nodes=[n.to_dict() for n in self.nodes],
            graph_edges=[e.to_dict() for e in self.edges],
            microdata_items=microdata_items,
            syntax_errors=self.syntax_errors,
            sitemap_info=sitemap_info,
            score=score,
        )

    def _extract_json_ld(self) -> None:
        """Extracts and parses all JSON-LD script blocks."""
        script_tags = self.soup.find_all("script", type=lambda t: t and "ld+json" in t.lower())
        for idx, tag in enumerate(script_tags):
            raw_text = (tag.string or "").strip()
            if not raw_text:
                continue

            try:
                parsed = json.loads(raw_text)
                if isinstance(parsed, list):
                    self.raw_json_ld_blocks.extend(parsed)
                elif isinstance(parsed, dict):
                    # Handle @graph container
                    if "@graph" in parsed and isinstance(parsed["@graph"], list):
                        self.raw_json_ld_blocks.extend(parsed["@graph"])
                    else:
                        self.raw_json_ld_blocks.append(parsed)
            except Exception as err:
                msg = f"JSON-LD syntax error in script block #{idx + 1}: {str(err)}"
                self.syntax_errors.append(msg)
                logger.warning(msg)

    def _extract_microdata(self) -> List[Dict[str, Any]]:
        """Extracts HTML5 Microdata (itemscope, itemtype, itemprop)."""
        items = []
        for scope in self.soup.find_all(attrs={"itemscope": True}):
            item_type = scope.get("itemtype", "Unknown")
            props = {}
            for prop in scope.find_all(attrs={"itemprop": True}):
                name = prop.get("itemprop")
                val = prop.get("content") or prop.get("href") or prop.get("src") or prop.get_text(strip=True)
                if name:
                    props[name] = val
            items.append({
                "type": item_type.split("/")[-1] if "/" in item_type else item_type,
                "full_type": item_type,
                "properties": props,
            })
        return items

    def _validate_all_schemas(self) -> None:
        """Validates all discovered JSON-LD entities against standard schema specs."""
        for item in self.raw_json_ld_blocks:
            if not isinstance(item, dict):
                continue

            raw_type = item.get("@type", "Thing")
            types = raw_type if isinstance(raw_type, list) else [raw_type]

            for stype in types:
                stype_clean = str(stype).replace("https://schema.org/", "").replace("http://schema.org/", "")
                rule = self.SCHEMA_REQUIREMENTS.get(stype_clean)

                missing_req = []
                missing_rec = []
                warnings = []
                errors = []

                if rule:
                    for req in rule["required"]:
                        if req not in item or not item[req]:
                            missing_req.append(req)
                            errors.append(f"Missing required property '{req}' for Schema type '{stype_clean}'")

                    for rec in rule["recommended"]:
                        if rec not in item or not item[rec]:
                            missing_rec.append(rec)
                            warnings.append(f"Recommended property '{rec}' is missing for '{stype_clean}'")

                # Type-specific nested validations
                if stype_clean == "BreadcrumbList":
                    elems = item.get("itemListElement", [])
                    if not isinstance(elems, list) or len(elems) == 0:
                        errors.append("BreadcrumbList must have at least one itemListElement")
                    else:
                        for elem in elems:
                            if isinstance(elem, dict) and "position" not in elem:
                                warnings.append("Breadcrumb item is missing numerical 'position'")

                if stype_clean == "FAQPage":
                    entities = item.get("mainEntity", [])
                    if not isinstance(entities, list) or len(entities) == 0:
                        errors.append("FAQPage must contain a non-empty 'mainEntity' array of Questions")

                is_valid = len(errors) == 0

                self.validated_entities.append(SchemaValidationResult(
                    schema_type=stype_clean,
                    is_valid=is_valid,
                    missing_required_fields=missing_req,
                    missing_recommended_fields=missing_rec,
                    errors=errors,
                    warnings=warnings,
                    raw_data=item,
                ))

    def _build_graph(self) -> None:
        """Generates nodes and edges for Schema Graph representation."""
        # Root node for the audited WebPage
        page_node_id = "node_webpage_root"
        self.nodes.append(SchemaGraphNode(
            id=page_node_id,
            label=f"WebPage ({self.parsed_url.netloc})",
            type="WebPage",
            properties={"url": self.target_url},
        ))
        self.node_ids.add(page_node_id)

        for idx, entity in enumerate(self.validated_entities):
            node_id = f"node_{entity.schema_type.lower()}_{idx}"
            display_name = entity.raw_data.get("name") or entity.raw_data.get("headline") or entity.schema_type

            self.nodes.append(SchemaGraphNode(
                id=node_id,
                label=f"{entity.schema_type}: {str(display_name)[:30]}",
                type=entity.schema_type,
                properties={
                    "is_valid": entity.is_valid,
                    "error_count": len(entity.errors),
                    "warning_count": len(entity.warnings),
                },
            ))
            self.node_ids.add(node_id)

            # Connect to page root
            self.edges.append(SchemaGraphEdge(
                source=page_node_id,
                target=node_id,
                relationship=f"declares_{entity.schema_type.lower()}",
            ))

            # Detect inter-entity relationships
            if "author" in entity.raw_data and isinstance(entity.raw_data["author"], dict):
                author_name = entity.raw_data["author"].get("name", "Author")
                author_id = f"node_author_{idx}"
                if author_id not in self.node_ids:
                    self.nodes.append(SchemaGraphNode(
                        id=author_id,
                        label=f"Person: {author_name}",
                        type="Person",
                        properties=entity.raw_data["author"],
                    ))
                    self.node_ids.add(author_id)
                self.edges.append(SchemaGraphEdge(
                    source=node_id,
                    target=author_id,
                    relationship="has_author",
                ))

            if "publisher" in entity.raw_data and isinstance(entity.raw_data["publisher"], dict):
                pub_name = entity.raw_data["publisher"].get("name", "Publisher")
                pub_id = f"node_pub_{idx}"
                if pub_id not in self.node_ids:
                    self.nodes.append(SchemaGraphNode(
                        id=pub_id,
                        label=f"Organization: {pub_name}",
                        type="Organization",
                        properties=entity.raw_data["publisher"],
                    ))
                    self.node_ids.add(pub_id)
                self.edges.append(SchemaGraphEdge(
                    source=node_id,
                    target=pub_id,
                    relationship="has_publisher",
                ))

    def _analyze_sitemap_clues(self) -> Dict[str, Any]:
        """Discovers canonical sitemap URLs declared in robots or head link tags."""
        sitemap_links = []
        for link in self.soup.find_all("link", rel=lambda r: r and "sitemap" in r.lower()):
            href = link.get("href")
            if href:
                sitemap_links.append(urllib.parse.urljoin(self.target_url, href))

        domain = self.parsed_url.netloc
        scheme = self.parsed_url.scheme or "https"
        potential_sitemaps = [
            f"{scheme}://{domain}/sitemap.xml",
            f"{scheme}://{domain}/sitemap_index.xml",
        ]

        return {
            "declared_sitemaps": sitemap_links,
            "standard_locations": potential_sitemaps,
            "has_declared_sitemap": len(sitemap_links) > 0,
        }

    @property
    def parsed_url(self) -> urllib.parse.ParseResult:
        return urllib.parse.urlparse(self.target_url)
