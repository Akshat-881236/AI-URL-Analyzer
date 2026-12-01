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
    owner_and_organization: List[Dict[str, Any]] = field(default_factory=list)
    entity_summaries: List[Dict[str, Any]] = field(default_factory=list)
    relationship_summaries: List[Dict[str, Any]] = field(default_factory=list)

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
        owner_and_org = self._build_owner_and_org_summary()
        entity_summaries = self._build_entity_summaries()
        relationship_summaries = self._build_relationship_summaries()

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
            owner_and_organization=owner_and_org,
            entity_summaries=entity_summaries,
            relationship_summaries=relationship_summaries,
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

    @staticmethod
    def _is_http_url(val: Any) -> bool:
        return isinstance(val, str) and (val.startswith("http://") or val.startswith("https://"))

    @classmethod
    def _extract_links_from_dict(cls, obj: Any, prefix: str = "") -> List[Dict[str, str]]:
        """Recursively extracts clean clickable hyperlink references from a JSON-LD object."""
        links: List[Dict[str, str]] = []
        seen: Set[str] = set()

        def _add(label: str, url: str) -> None:
            clean_url = url.strip()
            if not cls._is_http_url(clean_url) or clean_url in seen:
                return
            seen.add(clean_url)
            links.append({"label": label, "url": clean_url})

        def _walk(node: Any, cur_label: str) -> None:
            if isinstance(node, dict):
                node_name = node.get("name") or node.get("headline")
                for k, v in node.items():
                    if k in ("url", "item", "mainEntityOfPage", "logo", "image", "contentUrl", "embedUrl"):
                        if cls._is_http_url(v):
                            lbl = str(node_name or k.replace("_", " ").title())
                            _add(lbl[:60], v)
                        elif isinstance(v, dict) and cls._is_http_url(v.get("url")):
                            _add(str(node_name or k.title())[:60], v["url"])
                    elif k == "sameAs":
                        items = v if isinstance(v, list) else [v]
                        for item in items:
                            if cls._is_http_url(item):
                                _add(f"{node_name or 'Profile'} Reference"[:60], item)
                    elif k == "target":
                        if cls._is_http_url(v):
                            _add("Search Action URL", v)
                        elif isinstance(v, dict) and cls._is_http_url(v.get("urlTemplate")):
                            _add("Search Template", v["urlTemplate"])
                    elif k == "@id" and cls._is_http_url(v) and "#" not in v:
                        _add(str(node_name or "Reference ID")[:60], v)
                    elif isinstance(v, (dict, list)):
                        _walk(v, str(node_name or k))
            elif isinstance(node, list):
                for el in node[:30]:
                    _walk(el, cur_label)

        _walk(obj, prefix)
        return links

    @classmethod
    def _format_human_value(cls, key: str, val: Any) -> str:
        """Converts nested Schema.org values into clean, readable text without raw JSON dumps."""
        if val is None:
            return ""
        if isinstance(val, (str, int, float, bool)):
            return str(val).strip()
        if isinstance(val, dict):
            if val.get("name"):
                return str(val["name"]).strip()
            if val.get("headline"):
                return str(val["headline"]).strip()
            if val.get("@type") == "SearchAction":
                return "Site search supported"
            if val.get("@type") == "AggregateRating" or ("ratingValue" in val and "ratingCount" in val):
                return f"{val.get('ratingValue', '')} / {val.get('bestRating', '5')} ({val.get('ratingCount', 0)} ratings)"
            if val.get("@type") == "Offer" or "price" in val:
                price = val.get("price", "")
                curr = val.get("priceCurrency", "")
                return f"{price} {curr}".strip() if str(price) != "0" else f"Free ({curr})" if curr else "Free"
            if val.get("@type") == "ContactPoint":
                return val.get("email") or val.get("telephone") or val.get("contactType") or "Contact available"
            if val.get("url"):
                return str(val["url"])
            return str(val.get("@type", "Structured Item"))
        if isinstance(val, list):
            if not val:
                return "None"
            if all(isinstance(x, str) for x in val):
                return ", ".join(val[:5]) + ("..." if len(val) > 5 else "")
            names = [str(x.get("name") or x.get("headline") or x.get("@type") or "") for x in val[:4] if isinstance(x, dict)]
            names = [n for n in names if n]
            if len(val) > 4:
                return f"{len(val)} items ({', '.join(names[:3])}, ...)"
            return f"{len(val)} items ({', '.join(names)})" if names else f"{len(val)} items"
        return str(val)

    def _build_owner_and_org_summary(self) -> List[Dict[str, Any]]:
        """Extracts and deduplicates all Owner, Author, Creator, Publisher, and Organization details with links."""
        entries: List[Dict[str, Any]] = []
        seen_keys: Set[Tuple[str, str]] = set()

        def _collect_person_or_org(obj: Dict[str, Any], role_label: str) -> None:
            if not isinstance(obj, dict):
                return
            name = str(obj.get("name") or obj.get("legalName") or "").strip()
            if not name:
                return
            raw_type = obj.get("@type", "")
            if isinstance(raw_type, list):
                raw_type = raw_type[0] if raw_type else ""
            stype = str(raw_type).replace("https://schema.org/", "").replace("http://schema.org/", "") or role_label

            key = (name.lower(), stype.lower())
            if key in seen_keys:
                return
            seen_keys.add(key)

            primary_url = ""
            for candidate in (obj.get("url"), obj.get("@id")):
                if self._is_http_url(candidate):
                    primary_url = str(candidate).split("#")[0] if "#" in str(candidate) and not str(obj.get("url")) else str(candidate)
                    if self._is_http_url(obj.get("url")):
                        primary_url = str(obj.get("url"))
                    break

            logo_url = ""
            logo = obj.get("logo") or obj.get("image")
            if self._is_http_url(logo):
                logo_url = str(logo)
            elif isinstance(logo, dict) and self._is_http_url(logo.get("url")):
                logo_url = str(logo.get("url"))

            email = str(obj.get("email") or "").strip()
            if not email and isinstance(obj.get("contactPoint"), dict):
                email = str(obj["contactPoint"].get("email") or "").strip()

            rating_summary = ""
            if isinstance(obj.get("aggregateRating"), dict):
                ar = obj["aggregateRating"]
                rating_summary = f"{ar.get('ratingValue', '')} / {ar.get('bestRating', '5')} ({ar.get('ratingCount', 0)} ratings)"

            links = self._extract_links_from_dict(obj, name)
            if email:
                links.append({"label": f"Email ({email})", "url": f"mailto:{email}"})

            entries.append({
                "role": role_label,
                "schema_type": stype,
                "name": name,
                "description": str(obj.get("description") or "").strip()[:220],
                "job_title": str(obj.get("jobTitle") or (obj.get("contactPoint", {}).get("contactType") if isinstance(obj.get("contactPoint"), dict) else "") or "").strip(),
                "email": email,
                "primary_url": primary_url,
                "logo_url": logo_url,
                "rating_summary": rating_summary,
                "links": links[:10],
            })

        def _scan(node: Any) -> None:
            if isinstance(node, dict):
                raw_type = node.get("@type", "")
                types = raw_type if isinstance(raw_type, list) else [raw_type]
                clean_types = [str(t).replace("https://schema.org/", "").replace("http://schema.org/", "") for t in types if t]

                if any(t in ("Organization", "EducationalOrganization", "Corporation", "LocalBusiness", "CollegeOrUniversity") for t in clean_types):
                    _collect_person_or_org(node, "Organization")
                elif "Person" in clean_types:
                    role = str(node.get("jobTitle") or "Contributor / Person")
                    _collect_person_or_org(node, role)

                for rel_key, rel_label in (
                    ("publisher", "Publisher"),
                    ("author", "Author"),
                    ("creator", "Creator / Owner"),
                    ("owner", "Owner"),
                    ("provider", "Provider"),
                    ("worksFor", "Affiliated Organization"),
                    ("maintainer", "Maintainer"),
                ):
                    sub = node.get(rel_key)
                    if isinstance(sub, dict):
                        _collect_person_or_org(sub, rel_label)
                    elif isinstance(sub, list):
                        for item in sub:
                            if isinstance(item, dict):
                                _collect_person_or_org(item, rel_label)

                for v in node.values():
                    if isinstance(v, (dict, list)):
                        _scan(v)
            elif isinstance(node, list):
                for item in node:
                    _scan(item)

        for block in self.raw_json_ld_blocks:
            _scan(block)

        return entries

    def _build_entity_summaries(self) -> List[Dict[str, Any]]:
        """Builds clean, deduplicated human-readable summaries with clickable hyperlinks for all JSON-LD entities."""
        summaries: List[Dict[str, Any]] = []
        seen_signatures: Set[Tuple[str, str, str]] = set()

        for ent in self.validated_entities:
            raw = ent.raw_data or {}
            name = str(raw.get("name") or raw.get("headline") or ent.schema_type).strip()
            desc = str(raw.get("description") or "").strip()
            primary_url = ""
            if self._is_http_url(raw.get("url")):
                primary_url = str(raw.get("url"))
            elif self._is_http_url(raw.get("@id")) and "#" not in str(raw.get("@id")):
                primary_url = str(raw.get("@id"))

            sig = (ent.schema_type.lower(), name.lower(), desc[:80].lower())
            if sig in seen_signatures:
                continue
            seen_signatures.add(sig)

            facts: List[Dict[str, str]] = []
            preferred_keys = [
                "description", "url", "inLanguage", "datePublished", "dateModified",
                "author", "publisher", "creator", "offers", "aggregateRating",
                "potentialAction", "itemListElement", "jobTitle", "worksFor"
            ]
            label_map = {
                "description": "Summary",
                "url": "Page Link",
                "inLanguage": "Language",
                "datePublished": "Published",
                "dateModified": "Updated",
                "author": "Author",
                "publisher": "Publisher",
                "creator": "Creator",
                "offers": "Access / Price",
                "aggregateRating": "User Rating",
                "potentialAction": "Search Action",
                "itemListElement": "Items Included",
                "jobTitle": "Role",
                "worksFor": "Organization",
            }
            for k in preferred_keys:
                if k in raw and raw[k] not in (None, "", []):
                    formatted = self._format_human_value(k, raw[k])
                    if formatted:
                        facts.append({
                            "label": label_map.get(k, k.replace("_", " ").title()),
                            "value": formatted[:200],
                        })
                if len(facts) >= 5:
                    break

            links = self._extract_links_from_dict(raw, name)

            summaries.append({
                "schema_type": ent.schema_type,
                "name": name,
                "description": desc[:220],
                "is_valid": ent.is_valid,
                "primary_url": primary_url,
                "facts": facts,
                "links": links[:12],
            })

        return summaries

    def _build_relationship_summaries(self) -> List[Dict[str, Any]]:
        """Builds clean human-readable relationship summaries with URLs instead of node IDs."""
        node_lookup = {n.id: n for n in self.nodes}
        rel_labels = {
            "has_author": "Authored by",
            "has_publisher": "Published by",
        }
        summaries: List[Dict[str, Any]] = []
        seen: Set[Tuple[str, str]] = set()

        for edge in self.edges:
            src = node_lookup.get(edge.source)
            tgt = node_lookup.get(edge.target)
            if not src or not tgt:
                continue

            rel_text = rel_labels.get(edge.relationship)
            if not rel_text and edge.relationship.startswith("declares_"):
                rel_text = "Includes schema"
            elif not rel_text:
                rel_text = edge.relationship.replace("_", " ").title()

            tgt_url = ""
            if isinstance(tgt.properties, dict) and self._is_http_url(tgt.properties.get("url")):
                tgt_url = str(tgt.properties.get("url"))

            src_name = "Current Page" if src.id == "node_webpage_root" else src.label
            tgt_name = tgt.label
            key = (rel_text, tgt_name)
            if key in seen:
                continue
            seen.add(key)

            summaries.append({
                "source_label": src_name,
                "relationship_label": rel_text,
                "target_label": tgt_name,
                "target_url": tgt_url,
            })

        return summaries

    @property
    def parsed_url(self) -> urllib.parse.ParseResult:
        return urllib.parse.urlparse(self.target_url)
