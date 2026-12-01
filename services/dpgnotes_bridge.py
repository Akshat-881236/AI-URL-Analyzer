"""
services/dpgnotes_bridge.py
===========================
Bridge utilities for connecting AI URL Analyzer with the DPGNotes platform
backend (authentication, synced cloud audit history, daily/monthly quotas,
and paid plan upgrades via DPGCoins or official manual INR transfer).
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, Optional, Tuple
import requests


DPGNOTES_API_BASE = os.getenv("DPGNOTES_API_BASE", "https://dpgnotes.onrender.com").rstrip("/")
DPGNOTES_WEB_BASE = os.getenv("DPGNOTES_WEB_BASE", "https://dpgnotes.web.app").rstrip("/")

PLAN_CATALOG: Dict[str, Dict[str, Any]] = {
    "free": {
        "id": "free",
        "name": "Freemium",
        "priceInr": 0,
        "coinCost": 0,
        "durationDays": 0,
        "period": "monthly",
        "quickPerMonth": 3,
        "deepPerMonth": 1,
        "livePerMonth": 5,
        "livePerDay": 1,
    },
    "go": {
        "id": "go",
        "name": "Go Plan",
        "priceInr": 99,
        "coinCost": 79200,
        "durationDays": 30,
        "period": "daily",
        "quickPerDay": 5,
        "livePerDay": 1,
        "deepPerDay": 3,
    },
    "pro": {
        "id": "pro",
        "name": "Pro Plan",
        "priceInr": 199,
        "coinCost": 159200,
        "durationDays": 30,
        "period": "daily",
        "quickPerDay": 15,
        "livePerDay": 5,
        "deepPerDay": 8,
    },
    "plus": {
        "id": "plus",
        "name": "Plus Plan",
        "priceInr": 399,
        "coinCost": 319200,
        "durationDays": 30,
        "period": "daily",
        "quickPerDay": 25,
        "livePerDay": 10,
        "deepPerDay": 14,
    },
}

# Lightweight in-memory Freemium guest quota tracker keyed by client IP/visitor key
_GUEST_USAGE_STORE: Dict[str, Dict[str, Any]] = {}


def _ist_keys() -> Tuple[str, str]:
    ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    return ist_now.strftime("%Y-%m-%d"), ist_now.strftime("%Y-%m")


def check_guest_quota(visitor_key: str, kind: str, consume: bool = True) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Enforces Freemium quotas:
    - 3 Quick Checks per month
    - 1 Full Site Review per month
    - 5 Live Previews per month (max 1 Live Preview per day)
    """
    day_key, month_key = _ist_keys()
    rec = _GUEST_USAGE_STORE.setdefault(visitor_key, {"daily": {}, "monthly": {}})
    d_usage = rec["daily"].setdefault(day_key, {"quick": 0, "deep": 0, "live": 0})
    m_usage = rec["monthly"].setdefault(month_key, {"quick": 0, "deep": 0, "live": 0})

    rem_quick = max(0, 3 - int(m_usage.get("quick", 0)))
    rem_deep = max(0, 1 - int(m_usage.get("deep", 0)))
    rem_live_month = max(0, 5 - int(m_usage.get("live", 0)))
    rem_live_day = max(0, 1 - int(d_usage.get("live", 0)))
    rem_live = min(rem_live_month, rem_live_day)

    snapshot = {
        "plan": PLAN_CATALOG["free"],
        "dayKey": day_key,
        "monthKey": month_key,
        "used": {
            "quickMonth": m_usage.get("quick", 0),
            "deepMonth": m_usage.get("deep", 0),
            "liveMonth": m_usage.get("live", 0),
            "liveToday": d_usage.get("live", 0),
        },
        "remaining": {
            "quick": rem_quick,
            "deep": rem_deep,
            "live": rem_live,
            "liveToday": rem_live_day,
            "liveMonth": rem_live_month,
        },
    }

    if kind == "quick" and rem_quick <= 0:
        return False, "Monthly Freemium limit reached (3 Free Quick Checks per month). Sign in with DPGNotes and upgrade to Go, Pro, or Plus for daily audits.", snapshot
    if kind == "deep" and rem_deep <= 0:
        return False, "Monthly Freemium limit reached (1 Free Full Site Review per month). Sign in with DPGNotes and upgrade to continue.", snapshot
    if kind == "live" and rem_live <= 0:
        if rem_live_day <= 0:
            return False, "Daily Live Preview limit reached (1 Free Live Preview per day; 5 per month). Upgrade or try again tomorrow.", snapshot
        return False, "Monthly Live Preview limit reached (5 Free Live Previews per month). Upgrade to Go, Pro, or Plus for daily Live Previews.", snapshot

    if consume:
        d_usage[kind] = int(d_usage.get(kind, 0)) + 1
        m_usage[kind] = int(m_usage.get(kind, 0)) + 1
        if len(_GUEST_USAGE_STORE) > 2000:
            oldest = next(iter(_GUEST_USAGE_STORE))
            if oldest != visitor_key:
                _GUEST_USAGE_STORE.pop(oldest, None)
        return check_guest_quota(visitor_key, "peek_none", consume=False)

    return True, "Allowed", snapshot


def proxy_dpgnotes_request(
    method: str,
    endpoint_path: str,
    payload: Optional[Dict[str, Any]] = None,
    auth_header: Optional[str] = None,
    query_params: Optional[Dict[str, str]] = None,
    timeout: int = 18,
) -> Tuple[int, Dict[str, Any]]:
    """Forwards requests cleanly to the DPGNotes Backend API."""
    url = f"{DPGNOTES_API_BASE}/{endpoint_path.lstrip('/')}"
    headers: Dict[str, str] = {"Content-Type": "application/json"}
    if auth_header:
        headers["Authorization"] = auth_header

    try:
        resp = requests.request(
            method=method.upper(),
            url=url,
            json=payload if method.upper() in ("POST", "PUT", "PATCH") else None,
            params=query_params,
            headers=headers,
            timeout=timeout,
        )
        try:
            body = resp.json()
        except ValueError:
            body = {"success": False, "error": resp.text[:300] or "Unexpected response from DPGNotes server."}
        return resp.status_code, body
    except requests.RequestException as exc:
        return 502, {"success": False, "error": f"Could not reach DPGNotes server right now: {exc}"}
