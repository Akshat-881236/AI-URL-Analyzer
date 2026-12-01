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
    _consumed_actions: Dict[str, int] = {}

    @classmethod
    def is_token_consumed(cls, action_id: str) -> bool:
        """Checks whether a single-use action_id has already been consumed by an audit."""
        if not action_id:
            return False
        return action_id in cls._consumed_actions

    @classmethod
    def consume_token(cls, action_id: str) -> bool:
        """
        Marks an action_id as consumed for one-time audit execution.
        Returns True if newly consumed, False if it was already consumed before.
        """
        if not action_id:
            return False
        if action_id in cls._consumed_actions:
            return False
        now = int(time.time())
        cls._consumed_actions[action_id] = now
        if action_id in cls._active_sessions:
            cls._active_sessions[action_id]["consumed"] = True
            cls._active_sessions[action_id]["consumed_at"] = now
        if len(cls._consumed_actions) > 2000:
            cutoff = now - cls.TOKEN_TTL_SECONDS
            stale = [k for k, ts in cls._consumed_actions.items() if ts < cutoff]
            for k in stale[:500]:
                cls._consumed_actions.pop(k, None)
        return True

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
        now_hex = hex(now)[2:]
        nonce = secrets.token_hex(4)
        action_id = f"act_{now_hex}_{nonce}"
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
    def parse_session_slug(cls, session_slug: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """
        Parses {action_id}-{slug}-{token_id} from URL path.
        Example: act_674bf012_a1b2-dpgnotes_web_app-tok_7c9f82d140e6
        """
        if not session_slug or not isinstance(session_slug, str):
            return None, None, None
        pattern = r"^(act_[a-f0-9_]+)-(.*?)-(tok_[a-f0-9]+)$"
        match = re.match(pattern, session_slug.strip().rstrip("/"), re.IGNORECASE)
        if match:
            return match.group(1), match.group(2), match.group(3)
        return None, None, None

    @classmethod
    def validate_token(cls, action_id: str, token_id: str, slug: str, check_single_use: bool = False) -> bool:
        """Validates action_id and token_id against HMAC signature, expiration, and single-use."""
        is_valid, _, _ = cls.verify_token(action_id, token_id, slug, check_single_use=check_single_use)
        return is_valid

    @classmethod
    def verify_token(
        cls,
        action_id: str,
        token_id: str,
        slug: str,
        check_single_use: bool = False,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """
        Cryptographically verifies action_id and token_id.
        Returns (is_valid, reason, record_or_meta).
        """
        if not action_id or not token_id or not slug:
            return False, "Missing action-id, token-id, or target domain slug.", None

        if check_single_use and cls.is_token_consumed(action_id):
            return False, "This action token has already been used for a completed audit and has expired.", None

        # 1. Check in-memory session registry first
        record = cls._active_sessions.get(action_id)
        if record:
            if record.get("token_id") != token_id:
                return False, "Forged authorization token detected (signature mismatch).", None
            if check_single_use and record.get("consumed"):
                return False, "This action token has already been used for a completed audit and has expired.", None
            if int(time.time()) > record.get("expires_at", 0):
                return False, "Audit session key has expired.", None
            return True, "Authorized", record

        # 2. Cryptographic stateless HMAC verification across serverless instances
        if not token_id.startswith("tok_"):
            return False, "Invalid token-id format.", None

        # Extract timestamp from action_id: act_<hex_timestamp>_<nonce>
        if not action_id.startswith("act_"):
            return False, "Invalid action-id format.", None

        parts = action_id[4:].split("_")
        if len(parts) >= 2:
            try:
                timestamp = int(parts[0], 16)
                now = int(time.time())
                # Verify expiration
                if now - timestamp > cls.TOKEN_TTL_SECONDS:
                    return False, "Audit session key has expired.", None
                if timestamp > now + 120:  # Allow 2 min skew
                    return False, "Invalid future timestamp in authorization key.", None

                # Recompute HMAC signature
                message = f"{action_id}:{slug}:{timestamp}".encode("utf-8")
                expected_sig = hmac.new(cls.SECRET_KEY.encode("utf-8"), message, hashlib.sha256).hexdigest()[:12]
                expected_token = f"tok_{expected_sig}"

                if hmac.compare_digest(expected_token, token_id):
                    return True, "Authorized", {
                        "action_id": action_id,
                        "token_id": token_id,
                        "slug": slug,
                        "created_at": timestamp,
                    }
                else:
                    return False, "Forged or unauthorized token signature.", None
            except Exception as e:
                return False, f"Malformed authorization key payload: {e}", None

        return False, "Unrecognized authorization key signature.", None

    @classmethod
    def verify_session_slug(cls, session_slug: str, check_single_use: bool = False) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """
        Directly validates full session slug from URL e.g.
        act_674bf012_a1b2c3d4-dpgnotes_web_app-tok_7c9f82d140e6
        Rejects random or manual URLs like w342v5-https://dpgnotes.web.app/-j8d456/.
        """
        if not session_slug:
            return False, "Missing session slug.", None

        act_id, slug, tok_id = cls.parse_session_slug(session_slug)
        if not act_id or not slug or not tok_id:
            return False, "Invalid key structure. Direct manual URL access or forged keys are not permitted.", None

        return cls.verify_token(act_id, tok_id, slug, check_single_use=check_single_use)
