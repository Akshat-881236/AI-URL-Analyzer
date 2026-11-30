"""
services/db_service.py
======================
Serverless-Ready In-Memory Audit Session Service.
Operates fully in-memory with zero disk requirements (no SQLite files or PostgreSQL needed).
Client-side audit persistence is handled permanently via IndexedDB in the browser.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger("ai_url_analyzer.db_service")


class DatabaseService:
    """
    Zero-config in-memory audit session manager.
    Eliminates all external database / PostgreSQL requirements.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = ":memory:"
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._snapshots: Dict[str, List[Dict[str, Any]]] = {}
        self._links: Dict[str, List[Dict[str, Any]]] = {}
        self._activity_logs: Dict[str, List[Dict[str, Any]]] = {}

    def create_session(
        self,
        session_id: str,
        submitted_url: str,
        final_url: str,
        status_code: int,
        overall_score: int,
        audit_mode: str,
        summary: dict,
    ) -> str:
        self._sessions[session_id] = {
            "session_id": session_id,
            "submitted_url": submitted_url,
            "final_url": final_url,
            "status_code": status_code,
            "overall_score": overall_score,
            "audit_mode": audit_mode,
            "created_at": summary.get("audit_timestamp") or "Just now",
            "summary": summary,
        }
        return session_id

    def save_snapshots_batch(self, session_id: str, snapshots: List[dict]):
        self._snapshots[session_id] = snapshots

    def save_discovered_links(self, session_id: str, links: List[dict]):
        self._links[session_id] = links

    def log_agent_activity(self, session_id: str, action: str, target: str, result: str, validation: str, details: dict):
        if session_id not in self._activity_logs:
            self._activity_logs[session_id] = []
        self._activity_logs[session_id].append({
            "action": action,
            "target": target,
            "result": result,
            "validation": validation,
            "details": details,
        })

    def get_recent_sessions(self, limit: int = 15) -> List[Dict[str, Any]]:
        sessions = list(self._sessions.values())
        return sessions[-limit:]

    def get_snapshots_for_session(self, session_id: str) -> List[Dict[str, Any]]:
        return self._snapshots.get(session_id, [])
