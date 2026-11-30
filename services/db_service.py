"""
SQLite Audit Database & History Service
Manages local persistent storage of audit sessions, DOM snapshots, link relationships,
agent activity logs, and compliance records with bounded retention.
"""

from dataclasses import asdict, dataclass
import json
import logging
import os
import sqlite3
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger("ai_url_analyzer.db_service")


class DatabaseService:
    """Manages SQLite database storage for audit sessions, snapshots, and history."""

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            data_dir = os.path.join(base_dir, "data")
            os.makedirs(data_dir, exist_ok=True)
            db_path = os.path.join(data_dir, "audit_history.db")
        self.db_path = db_path
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # 1. Audit Sessions
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS audit_sessions (
                    session_id TEXT PRIMARY KEY,
                    submitted_url TEXT NOT NULL,
                    final_url TEXT NOT NULL,
                    status_code INTEGER,
                    overall_score INTEGER,
                    audit_mode TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    summary_json TEXT
                )
            """)

            # 2. Temporal DOM Snapshots (Module 2: 45s / 90 snapshots)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS dom_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    snapshot_number INTEGER NOT NULL,
                    timestamp_iso TEXT,
                    timestamp_ms INTEGER,
                    page_title TEXT,
                    dom_element_count INTEGER,
                    merkle_root_hash TEXT,
                    mutation_count INTEGER,
                    data_json TEXT,
                    FOREIGN KEY(session_id) REFERENCES audit_sessions(session_id)
                )
            """)

            # 3. Discovered Links (Module 6)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS discovered_links (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    destination_url TEXT NOT NULL,
                    anchor_text TEXT,
                    link_type TEXT,
                    depth INTEGER,
                    status_code INTEGER,
                    FOREIGN KEY(session_id) REFERENCES audit_sessions(session_id)
                )
            """)

            # 4. Agent Activity Logs (Module 5)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS agent_activity_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    timestamp_iso TEXT,
                    action_name TEXT,
                    target_element TEXT,
                    action_result TEXT,
                    validation_status TEXT,
                    details_json TEXT,
                    FOREIGN KEY(session_id) REFERENCES audit_sessions(session_id)
                )
            """)
            conn.commit()

    def create_session(self, session_id: str, submitted_url: str, final_url: str, status_code: int, overall_score: int, audit_mode: str, summary: dict) -> str:
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT OR REPLACE INTO audit_sessions 
                    (session_id, submitted_url, final_url, status_code, overall_score, audit_mode, summary_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (session_id, submitted_url, final_url, status_code, overall_score, audit_mode, json.dumps(summary)))
                conn.commit()
            return session_id
        except Exception as err:
            logger.error(f"Failed to record session in DB: {err}")
            return session_id

    def save_snapshots_batch(self, session_id: str, snapshots: List[dict]):
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                rows = [
                    (
                        session_id,
                        s.get("snapshot_number", 0),
                        s.get("timestamp_iso", ""),
                        s.get("timestamp_ms", 0),
                        s.get("page_title", ""),
                        s.get("dom_element_count", 0),
                        s.get("merkle_root_hash", ""),
                        s.get("mutation_count", 0),
                        json.dumps(s)
                    )
                    for s in snapshots
                ]
                cursor.executemany("""
                    INSERT INTO dom_snapshots 
                    (session_id, snapshot_number, timestamp_iso, timestamp_ms, page_title, dom_element_count, merkle_root_hash, mutation_count, data_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, rows)
                conn.commit()
        except Exception as err:
            logger.error(f"Failed to save snapshots batch to DB: {err}")

    def save_discovered_links(self, session_id: str, links: List[dict]):
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                rows = [
                    (
                        session_id,
                        l.get("source_url", ""),
                        l.get("destination_url", ""),
                        l.get("anchor_text", ""),
                        l.get("link_type", "internal"),
                        l.get("depth", 1),
                        l.get("status_code", 200)
                    )
                    for l in links
                ]
                cursor.executemany("""
                    INSERT INTO discovered_links 
                    (session_id, source_url, destination_url, anchor_text, link_type, depth, status_code)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, rows)
                conn.commit()
        except Exception as err:
            logger.error(f"Failed to save links to DB: {err}")

    def log_agent_activity(self, session_id: str, action: str, target: str, result: str, validation: str, details: dict):
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO agent_activity_logs
                    (session_id, timestamp_iso, action_name, target_element, action_result, validation_status, details_json)
                    VALUES (?, datetime('now'), ?, ?, ?, ?, ?)
                """, (session_id, action, target, result, validation, json.dumps(details)))
                conn.commit()
        except Exception as err:
            logger.error(f"Failed to log agent activity: {err}")

    def get_recent_sessions(self, limit: int = 15) -> List[Dict[str, Any]]:
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT session_id, submitted_url, final_url, status_code, overall_score, audit_mode, created_at, summary_json
                    FROM audit_sessions
                    ORDER BY created_at DESC
                    LIMIT ?
                """, (limit,))
                results = []
                for row in cursor.fetchall():
                    results.append({
                        "session_id": row["session_id"],
                        "submitted_url": row["submitted_url"],
                        "final_url": row["final_url"],
                        "status_code": row["status_code"],
                        "overall_score": row["overall_score"],
                        "audit_mode": row["audit_mode"],
                        "created_at": row["created_at"],
                        "summary": json.loads(row["summary_json"]) if row["summary_json"] else {}
                    })
                return results
        except Exception as err:
            logger.error(f"Failed to retrieve sessions: {err}")
            return []

    def get_snapshots_for_session(self, session_id: str) -> List[Dict[str, Any]]:
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT snapshot_number, timestamp_iso, page_title, dom_element_count, merkle_root_hash, mutation_count, data_json
                    FROM dom_snapshots
                    WHERE session_id = ?
                    ORDER BY snapshot_number ASC
                """, (session_id,))
                return [json.loads(row["data_json"]) for row in cursor.fetchall()]
        except Exception as err:
            logger.error(f"Failed to retrieve snapshots for session {session_id}: {err}")
            return []
