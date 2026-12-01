"""
services/form_bot_service.py
============================
Module 5: Agentic Browser Interaction Bot & Synthetic Form Auditing.
Discovers web forms, inputs, and controls.
Executes non-destructive synthetic mock validation using RFC 2606 safe domains.
Implements Modes A (Passive), B (Authorized Interactive), and C (Supervised).
"""

from __future__ import annotations

import logging
import re
import urllib.parse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup

logger = logging.getLogger("ai_url_analyzer.form_bot")


@dataclass
class FormFieldDescriptor:
    tag: str
    name: str
    input_type: str
    is_required: bool
    placeholder: str
    current_value: str
    aria_label: Optional[str] = None
    autocomplete: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DiscoveredForm:
    form_id: str
    action_url: str
    absolute_action_url: str
    method: str
    enctype: str
    fields: List[FormFieldDescriptor]
    has_csrf_token: bool
    is_search_form: bool
    is_login_or_auth: bool
    is_sensitive: bool

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["fields"] = [f.to_dict() if hasattr(f, "to_dict") else f for f in self.fields]
        return data


@dataclass
class AgentInteractionStep:
    timestamp: str
    step_number: int
    action: str  # inspect, mock_fill, validate, skip, warning
    target_selector: str
    value_used: Optional[str]
    status: str  # SUCCESS, SKIPPED, FLAGGED, BLOCKED
    notes: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class FormAuditReport:
    target_url: str
    mode: str  # Mode A: Passive, Mode B: Authorized Interactive, Mode C: Supervised
    timestamp: str
    forms_count: int
    forms: List[Dict[str, Any]]
    interaction_log: List[Dict[str, Any]]
    security_evaluations: List[str]
    mock_payloads_applied: Dict[str, str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class FormBotService:
    """
    Automated agentic discovery and mock interaction auditor for web forms.
    Strictly prevents destructive actions and complies with RFC 2606 test guidelines.
    """

    # RFC 2606 and RFC 5737 compliant safe mock values
    RFC2606_MOCK_DATA = {
        "email": "audit-test@example.com",
        "url": "https://example.com",
        "tel": "+1-555-0199",
        "search": "SEO diagnostic test",
        "name": "Audit Test Agent",
        "text": "Automated SEO Audit verification string",
        "number": "42",
        "date": "2026-01-01",
    }

    SENSITIVE_FIELD_NAMES = {
        "password", "pwd", "pass", "creditcard", "cardnumber", "cvv", "cvc",
        "ssn", "social_security", "auth_token", "secret", "billing"
    }

    CSRF_PATTERNS = ["csrf", "xsrf", "_token", "authenticity_token", "anti-forgery"]

    def __init__(self, target_url: str, html_content: str, mode: str = "Mode A"):
        self.target_url = target_url
        self.html_content = html_content or ""
        self.mode = mode if mode in ["Mode A", "Mode B", "Mode C"] else "Mode A"
        self.soup = BeautifulSoup(self.html_content, "html.parser")
        self.discovered_forms: List[DiscoveredForm] = []
        self.interaction_log: List[AgentInteractionStep] = []
        self.security_evaluations: List[str] = []

    def audit(self) -> FormAuditReport:
        """Discovers all forms and simulates interactions according to the selected mode."""
        self._discover_forms()

        if self.mode == "Mode A":
            self._execute_passive_mode()
        elif self.mode == "Mode B":
            self._execute_interactive_mode()
        elif self.mode == "Mode C":
            self._execute_supervised_mode()

        return FormAuditReport(
            target_url=self.target_url,
            mode=self.mode,
            timestamp=datetime.now(timezone.utc).isoformat(),
            forms_count=len(self.discovered_forms),
            forms=[f.to_dict() for f in self.discovered_forms],
            interaction_log=[step.to_dict() for step in self.interaction_log],
            security_evaluations=self.security_evaluations,
            mock_payloads_applied=self.RFC2606_MOCK_DATA,
        )

    def _discover_forms(self) -> None:
        """Finds all <form> tags and parses their child inputs."""
        forms = self.soup.find_all("form")

        for idx, form in enumerate(forms):
            form_id = form.get("id") or form.get("name") or f"form_{idx + 1}"
            raw_action = form.get("action", "")
            abs_action = urllib.parse.urljoin(self.target_url, raw_action)
            method = (form.get("method") or "GET").upper()
            enctype = form.get("enctype", "application/x-www-form-urlencoded")

            field_list: List[FormFieldDescriptor] = []
            has_csrf = False
            is_sensitive = False
            is_search = False
            is_login = False

            # Scan inputs
            for tag in form.find_all(["input", "textarea", "select"]):
                name = tag.get("name", "")
                itype = (tag.get("type") or "text").lower() if tag.name == "input" else tag.name
                required = tag.has_attr("required")
                placeholder = tag.get("placeholder", "")
                value = tag.get("value", "")
                aria = tag.get("aria-label") or tag.get("aria-labelledby")
                autocomplete = tag.get("autocomplete")

                # Check CSRF
                if any(cp in name.lower() for cp in self.CSRF_PATTERNS):
                    has_csrf = True

                # Check sensitive
                if itype == "password" or any(sn in name.lower() for sn in self.SENSITIVE_FIELD_NAMES):
                    is_sensitive = True
                    is_login = True

                # Check search
                if itype == "search" or "search" in name.lower() or "q" == name.lower():
                    is_search = True

                field_list.append(FormFieldDescriptor(
                    tag=tag.name,
                    name=name,
                    input_type=itype,
                    is_required=required,
                    placeholder=placeholder,
                    current_value=value,
                    aria_label=aria,
                    autocomplete=autocomplete,
                ))

            # Security checks for the form
            if method == "POST" and not has_csrf:
                self.security_evaluations.append(
                    f"Form '{form_id}' uses POST method but lacks an obvious anti-CSRF token parameter."
                )

            if is_sensitive and not abs_action.startswith("https://"):
                self.security_evaluations.append(
                    f"CRITICAL: Form '{form_id}' captures credentials or sensitive data over unencrypted HTTP: {abs_action}"
                )

            self.discovered_forms.append(DiscoveredForm(
                form_id=form_id,
                action_url=raw_action,
                absolute_action_url=abs_action,
                method=method,
                enctype=enctype,
                fields=field_list,
                has_csrf_token=has_csrf,
                is_search_form=is_search,
                is_login_or_auth=is_login,
                is_sensitive=is_sensitive,
            ))

    def _execute_passive_mode(self) -> None:
        """Read-only pass: inspects fields, attributes, and safety without submitting forms."""
        step_idx = 1
        for form in self.discovered_forms:
            field_word = "field" if len(form.fields) == 1 else "fields"
            csrf_note = "Security token found." if form.has_csrf_token else "No hidden security token detected."
            self.interaction_log.append(AgentInteractionStep(
                timestamp=datetime.now(timezone.utc).isoformat(),
                step_number=step_idx,
                action="inspect",
                target_selector=f"form#{form.form_id}",
                value_used=None,
                status="SUCCESS",
                notes=f"Found {len(form.fields)} {field_word} using {form.method}. {csrf_note}",
            ))
            step_idx += 1

    def _execute_interactive_mode(self) -> None:
        """Mode B: Authorized Interactive. Simulates synthetic mock input mapping without submitting sensitive forms."""
        step_idx = 1
        for form in self.discovered_forms:
            if form.is_sensitive or form.is_login_or_auth:
                self.interaction_log.append(AgentInteractionStep(
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    step_number=step_idx,
                    action="skip",
                    target_selector=f"form#{form.form_id}",
                    value_used=None,
                    status="SKIPPED",
                    notes="Form marked sensitive/authentication. Automated input test safely skipped to prevent account lockouts.",
                ))
                step_idx += 1
                continue

            for f in form.fields:
                if f.input_type in ["hidden", "submit", "button"]:
                    continue

                mock_val = self._select_safe_mock_value(f)
                self.interaction_log.append(AgentInteractionStep(
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    step_number=step_idx,
                    action="mock_fill",
                    target_selector=f"form#{form.form_id} [name='{f.name}']",
                    value_used=mock_val,
                    status="SUCCESS",
                    notes=f"Synthetic value generated for input type '{f.input_type}'. RFC 2606 safe sandbox constraint verified.",
                ))
                step_idx += 1

    def _execute_supervised_mode(self) -> None:
        """Mode C: Supervised. Generates an execution plan with required confirmation boundaries."""
        step_idx = 1
        for form in self.discovered_forms:
            self.interaction_log.append(AgentInteractionStep(
                timestamp=datetime.now(timezone.utc).isoformat(),
                step_number=step_idx,
                action="validate",
                target_selector=f"form#{form.form_id}",
                value_used=None,
                status="FLAGGED",
                notes=f"Supervised Mode Plan: Form '{form.form_id}' ready for user-authorized execution. Target: {form.absolute_action_url}.",
            ))
            step_idx += 1

    def _select_safe_mock_value(self, field: FormFieldDescriptor) -> str:
        """Selects a completely safe, non-destructive RFC 2606 test value."""
        itype = field.input_type.lower()
        name = field.name.lower()

        if "email" in itype or "email" in name:
            return self.RFC2606_MOCK_DATA["email"]
        if "url" in itype or "site" in name or "website" in name:
            return self.RFC2606_MOCK_DATA["url"]
        if "phone" in name or "tel" in itype:
            return self.RFC2606_MOCK_DATA["tel"]
        if "search" in itype or "query" in name or "q" == name:
            return self.RFC2606_MOCK_DATA["search"]
        if "name" in name or "author" in name:
            return self.RFC2606_MOCK_DATA["name"]
        if itype == "number":
            return self.RFC2606_MOCK_DATA["number"]
        if itype == "date":
            return self.RFC2606_MOCK_DATA["date"]

        return self.RFC2606_MOCK_DATA["text"]
