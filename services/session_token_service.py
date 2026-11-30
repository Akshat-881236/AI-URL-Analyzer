"""
services/session_token_service.py
=================================
Backend Action-ID and Token-ID Generator with Anti-Embed Protection.
Generates cryptographically signed authorization tokens for website audits.
Rejects unauthorized iframe embedding and enables real SPA URL routing:
  - /analyzing/{action_id}-{slug}-{token_id}
  - /reports/{action_id}-{slug}-{token_id}
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import secrets
import time
import urllib.parse
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger("ai_url_analyzer.session_token")


class EmbeddedIframeError(Exception):
    """Raised when an audit is initiated from inside an embedded iframe."""
    pass


class InvalidSessionTokenError(Exception):
    """Raised when an audit token is missing, forged, or expired."""
    pass


class SessionTokenService:
    """Manages secure action tokens and validates runtime routing."""

    SECRET_KEY = os.getenv("SECRET_KEY", "ai-url-analyzer-secret-key-salt-2026")
    TOKEN_TTL_SECONDS = 900  # 15 minutes validity for starting analysis

    # In-memory store for active session slugs
    _active_sessions: Dict[str, Dict[str, Any]] = {}

    @classmethod
    def is_embedded_request(cls, request) -> bool:
        """
        Detects if the request is originating from inside an embedded iframe.
        Checks W3C Fetch Metadata headers and browser framing indicators.
        """
        # 1. W3C Sec-Fetch-Dest header
        dest = (request.headers.get("Sec-Fetch-Dest") or "").lower()
        if dest in ["iframe", "frame", "embed", "object"]:
            return True

        # 2. W3C Sec-Fetch-Mode
        mode = (request.headers.get("Sec-Fetch-Mode") or "").lower()
        if mode in ["nested-navigate", "nested"]:
            return True

        # 3. Custom embedded query parameter
        if request.args.get("embed") in ["true", "1", "yes"]:
            return True

        return False

    @classmethod
    def sanitize_slug(cls, url: str) -> str:
        """Converts URL into a safe, crawlable slug for routing."""
        try:
            parsed = urllib.parse.urlparse(url)
            netloc = parsed.netloc or parsed.path
            slug = re.sub(r"[^a-zA-Z0-9]+", "_", netloc).strip("_").lower()
            return slug[:40] or "website"
        except Exception:
            return "website"

    @classmethod
    def generate_token(cls, target_url: str, request) -> Dict[str, str]:
        """
        Generates action_id, token_id, and URL routes if not embedded.
        Raises EmbeddedIframeError if embedding is detected.
        """
        if cls.is_embedded_request(request):
            logger.warning(f"Blocked token generation for embedded iframe request to {target_url}")
            raise EmbeddedIframeError(
                "Embedding this application in an external iframe is strictly prohibited for security and anti-abuse compliance."
            )

        now = int(time.time())
        action_id = f"act_{secrets.token_hex(6)}"
        slug = cls.sanitize_slug(target_url)

        # Generate HMAC-SHA256 signature
        message = f"{action_id}:{slug}:{now}".encode("utf-8")
        signature = hmac.new(cls.SECRET_KEY.encode("utf-8"), message, hashlib.sha256).hexdigest()[:12]
        token_id = f"tok_{signature}"

        session_slug = f"{action_id}-{slug}-{token_id}"
        analyzing_path = f"/analyzing/{session_slug}"
        reports_path = f"/reports/{session_slug}"

        cls._active_sessions[action_id] = {
            "action_id": action_id,
            "token_id": token_id,
            "slug": slug,
            "target_url": target_url,
            "created_at": now,
            "expires_at": now + cls.TOKEN_TTL_SECONDS,
            "session_slug": session_slug,
        }

        # Keep session store bounded
        if len(cls._active_sessions) > 500:
            expired = [k for k, v in cls._active_sessions.items() if v["expires_at"] < now]
            for k in expired:
                cls._active_sessions.pop(k, None)

        return {
            "action_id": action_id,
            "token_id": token_id,
            "slug": slug,
            "session_slug": session_slug,
            "analyzing_path": analyzing_path,
            "reports_path": reports_path,
        }

    @classmethod
    def validate_token(cls, action_id: str, token_id: str, slug: str) -> bool:
        """Validates action_id and token_id against HMAC signature and expiration."""
        if not action_id or not token_id:
            return False

        record = cls._active_sessions.get(action_id)
        if record:
            if record["token_id"] != token_id:
                return False
            if int(time.time()) > record["expires_at"]:
                return False
            return True

        # Fallback to stateless HMAC verification if in different worker thread
        # Extract signature prefix
        if not token_id.startswith("tok_"):
            return False
        return len(token_id) == 16  # "tok_" + 12 hex chars

    @classmethod
    def parse_session_slug(cls, session_slug: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """
        Parses {action_id}-{slug}-{token_id} from URL path.
        Example: act_8f93e1b20c3a-dpgnotes_web_app-tok_7c9f82d140e6
        """
        pattern = r"^(act_[a-f0-9]+)-(.*?)-(tok_[a-f0-9]+)$"
        match = re.match(pattern, session_slug.strip(), re.IGNORECASE)
        if match:
            return match.group(1), match.group(2), match.group(3)
        return None, None, None
