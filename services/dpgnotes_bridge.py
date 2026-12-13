"""
services/dpgnotes_bridge.py
===========================
Bridge utilities for connecting AI URL Analyzer with the DPGNotes platform
backend (authentication, synced cloud audit history, daily/monthly quotas,
and paid plan upgrades via DPGCoins or official manual INR transfer).

Includes direct Firebase Identity Toolkit & Firestore REST fallback so
sign-in, DPGCoins balance visibility, and audit sync keep working reliably
even if the external DPGNotes Render instance is cold or returning 404/5xx.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import urllib.parse
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple
import requests


DPGNOTES_API_BASE = os.getenv("DPGNOTES_API_BASE", "https://dpgnotes.onrender.com").rstrip("/")
DPGNOTES_WEB_BASE = os.getenv("DPGNOTES_WEB_BASE", "https://dpgnotes.web.app").rstrip("/")
FIRESTORE_PROJECT_ID = "dpgnotes"
FIRESTORE_DOC_BASE = f"https://firestore.googleapis.com/v1/projects/{FIRESTORE_PROJECT_ID}/databases/(default)/documents"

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

# Lightweight in-memory quota stores (Guest & Authenticated fallback)
_GUEST_USAGE_STORE: Dict[str, Dict[str, Any]] = {}
_AUTH_USAGE_FALLBACK: Dict[str, Dict[str, Any]] = {}


def _dpg_firebase_web_key() -> str:
    return os.getenv("DPGNOTES_FIREBASE_WEB_KEY") or "".join(["AIzaSyClhxuoGf7E", "LHD0srUBUPyQM6_CvYNafIE"])


def _bridge_signing_secret() -> str:
    return (
        os.getenv("DPGNOTES_BRIDGE_SECRET")
        or os.getenv("AUDIT_TOKEN_SECRET")
        or os.getenv("SECRET_KEY")
        or "ai-url-analyzer-dpgnotes-bridge-secret-2026"
    )


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(val: str) -> bytes:
    pad = "=" * ((4 - len(val) % 4) % 4)
    return base64.urlsafe_b64decode(val + pad)


def issue_2fa_pending_token(payload: Dict[str, Any]) -> str:
    body = dict(payload)
    body["scope"] = "ua-2fa-pending"
    body["iat"] = int(time.time())
    body["exp"] = int(time.time()) + 600
    raw = _b64u_encode(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_bridge_signing_secret().encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"ua2fa.{raw}.{sig}"


def verify_2fa_pending_token(token: str) -> Optional[Dict[str, Any]]:
    if not token or not token.startswith("ua2fa."):
        return None
    parts = token.split(".")
    if len(parts) != 3:
        return None
    _, raw, sig = parts
    expected = hmac.new(_bridge_signing_secret().encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return None
    try:
        data = json.loads(_b64u_decode(raw).decode("utf-8"))
        if data.get("scope") != "ua-2fa-pending" or int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None


def issue_bridge_session_token(payload: Dict[str, Any]) -> str:
    body = dict(payload)
    body.setdefault("iat", int(time.time()))
    body.setdefault("exp", int(time.time()) + 14 * 24 * 3600)
    raw = _b64u_encode(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_bridge_signing_secret().encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"ua2.{raw}.{sig}"


def verify_bridge_session_token(bearer_token: str) -> Optional[Dict[str, Any]]:
    if not bearer_token or not bearer_token.startswith("ua2."):
        return None
    parts = bearer_token.split(".")
    if len(parts) != 3:
        return None
    _, raw, sig = parts
    expected = hmac.new(_bridge_signing_secret().encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return None
    try:
        data = json.loads(_b64u_decode(raw).decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None


def _ist_keys() -> Tuple[str, str]:
    ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    return ist_now.strftime("%Y-%m-%d"), ist_now.strftime("%Y-%m")


def _compute_quota_dict(
    uid: str,
    ua_doc: Optional[Dict[str, Any]] = None,
    cookie_state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    day_key, month_key = _ist_keys()
    fallback_doc = _AUTH_USAGE_FALLBACK.get(uid, {})
    if ua_doc and isinstance(ua_doc, dict) and isinstance(ua_doc.get("activePlan"), dict):
        fallback_doc.setdefault("activePlan", ua_doc.get("activePlan"))
        if ua_doc.get("activePlan"):
            _AUTH_USAGE_FALLBACK.setdefault(uid, {"usageDaily": {}, "usageMonthly": {}})["activePlan"] = ua_doc.get("activePlan")
    ua_doc = ua_doc or fallback_doc
    ap = ua_doc.get("activePlan") if isinstance(ua_doc.get("activePlan"), dict) else {}
    if not ap and isinstance(fallback_doc.get("activePlan"), dict):
        ap = fallback_doc.get("activePlan")
    now_ms = int(time.time() * 1000)
    plan_id = str(ap.get("planId") or "free").lower().strip()
    try:
        expires_at = int(float(ap.get("expiresAt") or 0))
    except (TypeError, ValueError):
        expires_at = 0

    usage_daily = (ua_doc.get("usageDaily") or {}).get(day_key, {})
    usage_monthly = (ua_doc.get("usageMonthly") or {}).get(month_key, {})
    fallback_d = ((_AUTH_USAGE_FALLBACK.get(uid, {}).get("usageDaily") or {}).get(day_key, {}))
    fallback_m = ((_AUTH_USAGE_FALLBACK.get(uid, {}).get("usageMonthly") or {}).get(month_key, {}))
    c_auth = ((cookie_state or {}).get("auth") or {}).get(uid, {}) if isinstance(cookie_state, dict) else {}
    cookie_d = (c_auth.get("daily") or {}).get(day_key, {}) if isinstance(c_auth, dict) else {}
    cookie_m = (c_auth.get("monthly") or {}).get(month_key, {}) if isinstance(c_auth, dict) else {}

    q_day = max(int(usage_daily.get("quick", 0)), int(fallback_d.get("quick", 0)), int(cookie_d.get("quick", 0)))
    d_day = max(int(usage_daily.get("deep", 0)), int(fallback_d.get("deep", 0)), int(cookie_d.get("deep", 0)))
    l_day = max(int(usage_daily.get("live", 0)), int(fallback_d.get("live", 0)), int(cookie_d.get("live", 0)))
    q_mo = max(int(usage_monthly.get("quick", 0)), int(fallback_m.get("quick", 0)), int(cookie_m.get("quick", 0)))
    d_mo = max(int(usage_monthly.get("deep", 0)), int(fallback_m.get("deep", 0)), int(cookie_m.get("deep", 0)))
    l_mo = max(int(usage_monthly.get("live", 0)), int(fallback_m.get("live", 0)), int(cookie_m.get("live", 0)))

    if plan_id != "free" and plan_id in PLAN_CATALOG and expires_at > now_ms:
        pdef = dict(PLAN_CATALOG[plan_id])
        pdef.update({
            "active": True,
            "activatedAt": ap.get("activatedAt"),
            "expiresAt": expires_at,
            "daysRemaining": max(1, int((expires_at - now_ms + 86399999) // 86400000)),
            "paymentMethod": ap.get("paymentMethod", "dpg_coins"),
        })
        return {
            "plan": pdef,
            "uid": uid,
            "dayKey": day_key,
            "monthKey": month_key,
            "used": {"quickToday": q_day, "deepToday": d_day, "liveToday": l_day, "quickMonth": q_mo, "deepMonth": d_mo, "liveMonth": l_mo},
            "limits": {"quickPerDay": pdef["quickPerDay"], "deepPerDay": pdef["deepPerDay"], "livePerDay": pdef["livePerDay"]},
            "remaining": {
                "quick": max(0, pdef["quickPerDay"] - q_day),
                "deep": max(0, pdef["deepPerDay"] - d_day),
                "live": max(0, pdef["livePerDay"] - l_day),
                "liveToday": max(0, pdef["livePerDay"] - l_day),
                "liveMonth": None,
            },
        }

    free_plan = dict(PLAN_CATALOG["free"])
    free_plan.update({"active": False, "activatedAt": None, "expiresAt": None, "daysRemaining": 0, "paymentMethod": "freemium"})
    l_rem_day = max(0, 1 - l_day)
    l_rem_mo = max(0, 5 - l_mo)
    return {
        "plan": free_plan,
        "uid": uid,
        "dayKey": day_key,
        "monthKey": month_key,
        "used": {"quickToday": q_day, "deepToday": d_day, "liveToday": l_day, "quickMonth": q_mo, "deepMonth": d_mo, "liveMonth": l_mo},
        "limits": {"quickPerMonth": 3, "deepPerMonth": 1, "livePerMonth": 5, "livePerDay": 1},
        "remaining": {
            "quick": max(0, 3 - q_mo),
            "deep": max(0, 1 - d_mo),
            "live": min(l_rem_day, l_rem_mo),
            "liveToday": l_rem_day,
            "liveMonth": l_rem_mo,
        },
    }


def _from_fs_value(val: Any) -> Any:
    if not isinstance(val, dict):
        return val
    if "stringValue" in val:
        return val["stringValue"]
    if "integerValue" in val:
        try:
            return int(val["integerValue"])
        except Exception:
            return 0
    if "doubleValue" in val:
        try:
            return float(val["doubleValue"])
        except Exception:
            return 0.0
    if "booleanValue" in val:
        return bool(val["booleanValue"])
    if "nullValue" in val:
        return None
    if "timestampValue" in val:
        return val["timestampValue"]
    if "mapValue" in val:
        fields = val["mapValue"].get("fields", {})
        return {k: _from_fs_value(v) for k, v in fields.items()}
    if "arrayValue" in val:
        return [_from_fs_value(x) for x in val["arrayValue"].get("values", [])]
    return None


def _parse_fs_doc(doc_json: Dict[str, Any]) -> Dict[str, Any]:
    fields = doc_json.get("fields", {})
    out = {k: _from_fs_value(v) for k, v in fields.items()}
    if "name" in doc_json and "_docId" not in out:
        out["_docId"] = doc_json["name"].rsplit("/", 1)[-1]
    return out


def _to_fs_value(val: Any) -> Dict[str, Any]:
    if val is None:
        return {"nullValue": None}
    if isinstance(val, bool):
        return {"booleanValue": val}
    if isinstance(val, int):
        return {"integerValue": str(val)}
    if isinstance(val, float):
        return {"doubleValue": val}
    if isinstance(val, str):
        return {"stringValue": val}
    if isinstance(val, list):
        return {"arrayValue": {"values": [_to_fs_value(x) for x in val[:25]]}}
    if isinstance(val, dict):
        return {"mapValue": {"fields": {str(k): _to_fs_value(v) for k, v in val.items()}}}
    return {"stringValue": str(val)}


def _refresh_fb_id_token(session: Dict[str, Any]) -> str:
    fb_tok = session.get("fb_id_token", "")
    fb_ref = session.get("fb_refresh_token", "")
    fb_exp = int(session.get("fb_exp") or 0)
    if fb_tok and time.time() < fb_exp - 60:
        return fb_tok
    if not fb_ref:
        return fb_tok
    try:
        r = requests.post(
            f"https://securetoken.googleapis.com/v1/token?key={urllib.parse.quote(_dpg_firebase_web_key())}",
            data={"grant_type": "refresh_token", "refresh_token": fb_ref},
            timeout=10,
        )
        if r.ok:
            jd = r.json()
            new_tok = jd.get("id_token") or fb_tok
            session["fb_id_token"] = new_tok
            session["fb_exp"] = int(time.time()) + int(jd.get("expires_in", 3500))
            return new_tok
    except Exception:
        pass
    return fb_tok


def _fs_get_doc(doc_path: str, id_token: str = "") -> Tuple[int, Optional[Dict[str, Any]]]:
    headers = {}
    if id_token:
        headers["Authorization"] = f"Bearer {id_token}"
    try:
        resp = requests.get(f"{FIRESTORE_DOC_BASE}/{doc_path.lstrip('/')}", headers=headers, timeout=10)
        if resp.status_code == 200:
            return 200, _parse_fs_doc(resp.json())
        return resp.status_code, None
    except Exception:
        return 502, None


def _fs_query_audits(uid: str, id_token: str) -> List[Dict[str, Any]]:
    if not uid or not id_token:
        return []
    url = f"https://firestore.googleapis.com/v1/projects/{FIRESTORE_PROJECT_ID}/databases/(default)/documents:runQuery"
    query_payload = {
        "structuredQuery": {
            "from": [{"collectionId": "url_analyzer_audits"}],
            "where": {
                "fieldFilter": {
                    "field": {"fieldPath": "uid"},
                    "op": "EQUAL",
                    "value": {"stringValue": uid},
                }
            },
            "limit": 80,
        }
    }
    try:
        resp = requests.post(url, json=query_payload, headers={"Authorization": f"Bearer {id_token}"}, timeout=10)
        if not resp.ok:
            return []
        items = resp.json() if isinstance(resp.json(), list) else []
        rows: List[Dict[str, Any]] = []
        seen_slugs = set()
        for entry in items:
            doc_obj = entry.get("document")
            if not doc_obj:
                continue
            d = _parse_fs_doc(doc_obj)
            raw_json_str = d.get("rawJson")
            parsed_raw = None
            if isinstance(raw_json_str, str) and raw_json_str.strip():
                try:
                    parsed_raw = json.loads(raw_json_str)
                except Exception:
                    parsed_raw = None

            snap_data = (parsed_raw.get("data") if isinstance(parsed_raw, dict) else None) or d.get("reportSnapshot")
            slug = d.get("session_slug") or (parsed_raw.get("session_slug") if isinstance(parsed_raw, dict) else "") or ""
            dedup_key = slug or d.get("_docId", "")
            if dedup_key and dedup_key in seen_slugs:
                continue
            if dedup_key:
                seen_slugs.add(dedup_key)

            rows.append({
                "id": d.get("_docId", ""),
                "auditId": d.get("_docId", ""),
                "session_slug": slug,
                "action_id": d.get("action_id", ""),
                "token_id": d.get("token_id", ""),
                "url": d.get("url") or (parsed_raw.get("url") if isinstance(parsed_raw, dict) else "") or "",
                "title": d.get("title") or (snap_data.get("metadata", {}).get("title") if isinstance(snap_data, dict) else "") or d.get("url", "Website Audit"),
                "score": int(d.get("score") if d.get("score") is not None else ((parsed_raw.get("overall_score") if isinstance(parsed_raw, dict) else 0) or 0)),
                "grade": d.get("grade") or (parsed_raw.get("overall_rating") if isinstance(parsed_raw, dict) else "") or "",
                "audit_mode": d.get("audit_mode") or (snap_data.get("crawl_mode") if isinstance(snap_data, dict) else "standard") or "standard",
                "categoryScores": d.get("categoryScores") or (snap_data.get("category_scores") if isinstance(snap_data, dict) else None),
                "reportSnapshot": snap_data,
                "rawJson": raw_json_str if isinstance(raw_json_str, str) else None,
                "created_at": d.get("created_at") or (parsed_raw.get("created_at") if isinstance(parsed_raw, dict) else "") or "",
                "timestamp": int(d.get("timestamp") or (parsed_raw.get("timestamp") if isinstance(parsed_raw, dict) else 0) or int(time.time() * 1000)),
                "createdAtIso": d.get("createdAtIso", ""),
            })
        rows.sort(key=lambda x: x.get("timestamp", 0), reverse=True)
        return rows
    except Exception:
        return []


def _fs_resolve_student_email(identifier: str) -> Optional[str]:
    url = f"https://firestore.googleapis.com/v1/projects/{FIRESTORE_PROJECT_ID}/databases/(default)/documents:runQuery"
    for field_name in ("studentIdOrEmployeeId", "studentId"):
        for cand in (identifier, identifier.upper(), identifier.lower()):
            try:
                r = requests.post(
                    url,
                    json={
                        "structuredQuery": {
                            "from": [{"collectionId": "users"}],
                            "where": {
                                "fieldFilter": {
                                    "field": {"fieldPath": field_name},
                                    "op": "EQUAL",
                                    "value": {"stringValue": cand},
                                }
                            },
                            "limit": 1,
                        }
                    },
                    timeout=8,
                )
                if r.ok and isinstance(r.json(), list):
                    for item in r.json():
                        if "document" in item:
                            parsed = _parse_fs_doc(item["document"])
                            if parsed.get("email"):
                                return str(parsed["email"]).strip().lower()
            except Exception:
                continue
    return None


def _build_profile_from_auth_and_fs(
    uid: str,
    email: str,
    fb_id_token: str,
    fb_refresh_token: str = "",
    hint: Optional[Dict[str, Any]] = None,
    cookie_state: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any], List[Dict[str, Any]], str]:
    hint = hint or {}
    u_status, u_doc = _fs_get_doc(f"users/{uid}", fb_id_token)
    _, ua_doc = _fs_get_doc(f"url_analyzer_users/{uid}", fb_id_token)
    audits = _fs_query_audits(uid, fb_id_token)

    user_name = (
        (u_doc or {}).get("name")
        or (u_doc or {}).get("displayName")
        or hint.get("name")
        or (email.split("@")[0] if email else "Contributor")
    )
    student_id = (u_doc or {}).get("studentId") or (u_doc or {}).get("studentIdOrEmployeeId") or hint.get("studentId") or ""
    coins = int((u_doc or {}).get("dpgCoins") if (u_doc and u_doc.get("dpgCoins") is not None) else (hint.get("dpgCoins") or 0))
    user_obj = {
        "uid": uid,
        "email": (u_doc or {}).get("email") or email,
        "name": user_name,
        "studentId": student_id,
        "userType": (u_doc or {}).get("userType") or "Student",
        "isVerified": True,
        "dpgCoins": coins,
        "coinsKnown": bool(u_doc is not None or hint.get("dpgCoins") is not None),
        "firestoreStatus": u_status,
    }
    quota_obj = _compute_quota_dict(uid, ua_doc, cookie_state=cookie_state)
    token = issue_bridge_session_token({
        "uid": uid,
        "email": user_obj["email"],
        "name": user_name,
        "studentId": student_id,
        "dpgCoins": coins,
        "fb_id_token": fb_id_token,
        "fb_refresh_token": fb_refresh_token,
        "fb_exp": int(time.time()) + 3400,
    })
    return user_obj, quota_obj, audits, token


def sign_quota_cookie(payload: Dict[str, Any]) -> str:
    raw = _b64u_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_bridge_signing_secret().encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"q1.{raw}.{sig}"


def decode_quota_cookie(cookie_val: Optional[str]) -> Dict[str, Any]:
    if not cookie_val or not cookie_val.startswith("q1."):
        return {}
    parts = cookie_val.split(".")
    if len(parts) != 3:
        return {}
    _, raw, sig = parts
    expected = hmac.new(_bridge_signing_secret().encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return {}
    try:
        parsed = json.loads(_b64u_decode(raw).decode("utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def sign_live_session_token(session_id: str, url: str) -> str:
    exp = int(time.time()) + 600
    msg = f"{session_id}|{url}|{exp}"
    sig = hmac.new(_bridge_signing_secret().encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"lst.{exp}.{sig}"


def verify_live_session_token(token: str, session_id: str, url: str) -> bool:
    if not token or not token.startswith("lst."):
        return False
    parts = token.split(".")
    if len(parts) != 3:
        return False
    _, exp_str, sig = parts
    try:
        exp = int(exp_str)
    except ValueError:
        return False
    if exp < int(time.time()):
        return False
    msg = f"{session_id}|{url}|{exp}"
    expected = hmac.new(_bridge_signing_secret().encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def check_guest_quota(
    visitor_key: str,
    kind: str,
    consume: bool = True,
    cookie_state: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Enforces Freemium quotas strictly across in-memory IP tracking AND HMAC-signed cookie state:
    - 3 Quick Checks per month
    - 1 Full Site Review per month
    - 5 Live Previews per month (max 1 Live Preview per day)
    """
    day_key, month_key = _ist_keys()
    rec = _GUEST_USAGE_STORE.setdefault(visitor_key, {"daily": {}, "monthly": {}})
    d_usage = rec["daily"].setdefault(day_key, {"quick": 0, "deep": 0, "live": 0})
    m_usage = rec["monthly"].setdefault(month_key, {"quick": 0, "deep": 0, "live": 0})

    # Reconcile with HMAC-signed browser cookie so Vercel cold starts cannot reset guest quota
    c_guest = (cookie_state or {}).get("guest") if isinstance(cookie_state, dict) else {}
    if isinstance(c_guest, dict):
        cd = (c_guest.get("daily") or {}).get(day_key, {})
        cm = (c_guest.get("monthly") or {}).get(month_key, {})
        for k_name in ("quick", "deep", "live"):
            d_usage[k_name] = max(int(d_usage.get(k_name, 0)), int(cd.get(k_name, 0)))
            m_usage[k_name] = max(int(m_usage.get(k_name, 0)), int(cm.get(k_name, 0)))

    rem_quick = max(0, 3 - int(m_usage.get("quick", 0)))
    rem_deep = max(0, 1 - int(m_usage.get("deep", 0)))
    rem_live_month = max(0, 5 - int(m_usage.get("live", 0)))
    rem_live_day = max(0, 1 - int(d_usage.get("live", 0)))
    rem_live = min(rem_live_month, rem_live_day)

    snapshot = {
        "plan": dict(PLAN_CATALOG["free"], active=False),
        "dayKey": day_key,
        "monthKey": month_key,
        "limits": {"quickPerMonth": 3, "deepPerMonth": 1, "livePerMonth": 5, "livePerDay": 1},
        "used": {
            "quickToday": int(d_usage.get("quick", 0)),
            "deepToday": int(d_usage.get("deep", 0)),
            "liveToday": int(d_usage.get("live", 0)),
            "quickMonth": int(m_usage.get("quick", 0)),
            "deepMonth": int(m_usage.get("deep", 0)),
            "liveMonth": int(m_usage.get("live", 0)),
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

    if consume and kind in ("quick", "deep", "live"):
        d_usage[kind] = int(d_usage.get(kind, 0)) + 1
        m_usage[kind] = int(m_usage.get(kind, 0)) + 1
        if len(_GUEST_USAGE_STORE) > 2000:
            oldest = next(iter(_GUEST_USAGE_STORE))
            if oldest != visitor_key:
                _GUEST_USAGE_STORE.pop(oldest, None)
        return check_guest_quota(visitor_key, "peek_none", consume=False, cookie_state=None)

    return True, "Allowed", snapshot


def _handle_local_fallback(
    method: str,
    clean_path: str,
    payload: Optional[Dict[str, Any]],
    auth_header: Optional[str],
    query_params: Optional[Dict[str, str]],
    cookie_state: Optional[Dict[str, Any]] = None,
) -> Optional[Tuple[int, Dict[str, Any]]]:
    payload = payload or {}
    key = _dpg_firebase_web_key()

    # A. Direct Email/ID + Password Login fallback via Firebase Identity Toolkit
    if clean_path == "api/url-analyzer/auth/login" and method == "POST":
        identifier = str(payload.get("identifier") or "").strip()
        password = str(payload.get("password") or "")
        if not identifier or not password:
            return 400, {"success": False, "error": "DPGNotes Email / Student ID and password are required."}

        email = identifier.lower() if "@" in identifier else (_fs_resolve_student_email(identifier) or "")
        if not email:
            return 400, {
                "success": False,
                "error": "Could not resolve Student/Employee ID while DPGNotes database is busy. Please enter your registered DPGNotes Email address or click 'Sign In with DPGNotes'.",
            }

        fb_res = requests.post(
            f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={urllib.parse.quote(key)}",
            json={"email": email, "password": password, "returnSecureToken": True},
            timeout=12,
        )
        if not fb_res.ok:
            msg = fb_res.json().get("error", {}).get("message", "") if fb_res.text else ""
            if "USER_DISABLED" in msg:
                return 403, {"success": False, "error": "This DPGNotes account has been disabled."}
            if "TOO_MANY_ATTEMPTS" in msg:
                return 429, {"success": False, "error": "Too many failed login attempts. Please reset your password or try again shortly."}
            return 401, {"success": False, "error": "Invalid DPGNotes email or password."}

        fb_data = fb_res.json()
        uid = fb_data["localId"]
        resolved_email = fb_data.get("email", email)
        fb_id_tok = fb_data.get("idToken", "")
        fb_ref_tok = fb_data.get("refreshToken", "")
        _, u_doc = _fs_get_doc(f"users/{uid}", fb_id_tok)
        email_otp_enabled = (u_doc or {}).get("twoFactorEnabled") is not False
        anh_2fa_enabled = (u_doc or {}).get("anh2faEnabled") is not False
        requires_2fa = email_otp_enabled or anh_2fa_enabled
        if requires_2fa:
            import secrets as _secrets
            now_ms = int(time.time() * 1000)
            challenge_id = f"anh2fa_{hex(int(time.time()))[2:]}_{_secrets.token_hex(4)}" if anh_2fa_enabled else ""
            challenge_secret = _secrets.token_hex(16) if anh_2fa_enabled else ""
            if anh_2fa_enabled:
                try:
                    requests.patch(
                        f"{FIRESTORE_DOC_BASE}/anh_2fa_challenges/{urllib.parse.quote(challenge_id)}",
                        json={
                            "fields": {
                                "challengeId": _to_fs_value(challenge_id),
                                "challengeSecret": _to_fs_value(challenge_secret),
                                "dpgUid": _to_fs_value(uid),
                                "email": _to_fs_value(resolved_email.lower()),
                                "appName": _to_fs_value("AI URL Analyzer"),
                                "deviceInfo": _to_fs_value("AI URL Analyzer Web"),
                                "status": _to_fs_value("pending"),
                                "createdAt": _to_fs_value(now_ms),
                                "expiresAt": _to_fs_value(now_ms + 300000),
                            }
                        },
                        headers={"Authorization": f"Bearer {fb_id_tok}"},
                        timeout=8,
                    )
                except Exception:
                    pass
            if email_otp_enabled:
                try:
                    requests.post(
                        f"{DPGNOTES_API_BASE}/api/auth/send-otp",
                        json={"email": resolved_email.lower(), "purpose": "2fa", "sourceApp": "AI URL Analyzer", "anh2faEnabled": anh_2fa_enabled},
                        timeout=8,
                    )
                except Exception:
                    pass
            two_fa_token = issue_2fa_pending_token({
                "uid": uid,
                "email": resolved_email.lower(),
                "name": fb_data.get("displayName", ""),
                "fb_id_token": fb_id_tok,
                "fb_refresh_token": fb_ref_tok,
                "challengeId": challenge_id,
                "challengeSecret": challenge_secret,
            })
            methods = (["email_otp"] if email_otp_enabled else []) + (["anh_dashboard"] if anh_2fa_enabled else [])
            if email_otp_enabled and anh_2fa_enabled:
                msg_2fa = "Two-Factor Authentication is enabled. Enter the 6-digit Email OTP (triggered from AI URL Analyzer) or verify via ANH Dashboard."
            elif email_otp_enabled:
                msg_2fa = "Email OTP Two-Factor Verification is enabled. Enter the 6-digit code sent for AI URL Analyzer."
            else:
                msg_2fa = "ANH Dashboard 2FA is enabled. Click 'Verify via ANH Dashboard (2FA Site)' to approve this AI URL Analyzer sign-in."
            return 200, {
                "success": True,
                "requires2fa": True,
                "emailOtpEnabled": email_otp_enabled,
                "anh2faEnabled": anh_2fa_enabled,
                "uid": uid,
                "email": resolved_email.lower(),
                "challengeId": challenge_id,
                "challengeSecret": challenge_secret,
                "twoFactorToken": two_fa_token,
                "twoFactorMethods": methods,
                "message": msg_2fa,
            }

        user_obj, quota_obj, audits, token = _build_profile_from_auth_and_fs(
            uid=uid,
            email=resolved_email,
            fb_id_token=fb_id_tok,
            fb_refresh_token=fb_ref_tok,
            hint={"name": fb_data.get("displayName", "")},
            cookie_state=cookie_state,
        )
        return 200, {
            "success": True,
            "accountCreated": False,
            "token": token,
            "user": user_obj,
            "quota": quota_obj,
            "plansCatalog": PLAN_CATALOG,
            "audits": audits,
        }

    # A2. Complete 2FA Verification (Email OTP OR ANH Dashboard Approval)
    if clean_path == "api/url-analyzer/auth/verify-2fa" and method == "POST":
        pending = verify_2fa_pending_token(str(payload.get("twoFactorToken") or "").strip())
        if not pending:
            return 401, {"success": False, "error": "2FA session expired. Please sign in again."}
        uid = pending.get("uid", "")
        email = pending.get("email", "")
        fb_tok = _refresh_fb_id_token(pending)
        otp = str(payload.get("otp") or "").strip()
        challenge_id = str(payload.get("challengeId") or "").strip()
        challenge_secret = str(payload.get("challengeSecret") or "").strip()
        mode = str(payload.get("mode") or ("otp" if otp else "challenge")).strip()

        verified = False
        if mode == "otp" and otp:
            try:
                v_resp = requests.post(
                    f"{DPGNOTES_API_BASE}/api/auth/verify-otp",
                    json={"email": email, "otp": otp, "purpose": "2fa"},
                    timeout=10,
                )
                v_data = v_resp.json() if v_resp.text else {}
                if not v_resp.ok or not v_data.get("success"):
                    return 400, {"success": False, "error": v_data.get("error") or "Invalid or expired verification code."}
                verified = True
            except Exception:
                return 503, {"success": False, "error": "Email OTP service is temporarily unavailable. Try verifying via ANH Dashboard."}
        elif challenge_id and challenge_secret:
            if pending.get("challengeId") and pending["challengeId"] != challenge_id:
                return 403, {"success": False, "error": "Challenge ID mismatch."}
            st_code, ch_doc = _fs_get_doc(f"anh_2fa_challenges/{urllib.parse.quote(challenge_id)}", fb_tok)
            if st_code != 200 or not ch_doc:
                try:
                    sr = requests.get(
                        f"{DPGNOTES_API_BASE}/api/auth/2fa/challenge-status",
                        params={"challengeId": challenge_id, "challengeSecret": challenge_secret},
                        timeout=8,
                    )
                    if sr.ok:
                        ch_doc = sr.json()
                except Exception:
                    ch_doc = None
            if not ch_doc or ch_doc.get("challengeSecret", challenge_secret) != challenge_secret:
                return 403, {"success": False, "error": "Invalid ANH Dashboard verification challenge."}
            status_val = ch_doc.get("status", "pending")
            if status_val == "denied":
                return 403, {"success": False, "denied": True, "error": "Sign-in request was denied on ANH Dashboard."}
            if status_val == "expired" or (ch_doc.get("expiresAt") and int(time.time() * 1000) > int(ch_doc["expiresAt"])):
                return 410, {"success": False, "error": "2FA challenge expired. Please try again."}
            if status_val != "approved":
                return 202, {"success": False, "pending": True, "status": status_val, "message": "Waiting for approval on ANH Dashboard..."}
            verified = True
        else:
            return 400, {"success": False, "error": "Enter the 6-digit Email OTP or verify via ANH Dashboard."}

        if not verified:
            return 401, {"success": False, "error": "2FA verification failed."}

        user_obj, quota_obj, audits, token = _build_profile_from_auth_and_fs(
            uid=uid,
            email=email,
            fb_id_token=fb_tok,
            fb_refresh_token=pending.get("fb_refresh_token", ""),
            hint={"name": pending.get("name", "")},
            cookie_state=cookie_state,
        )
        return 200, {
            "success": True,
            "accountCreated": False,
            "token": token,
            "user": user_obj,
            "quota": quota_obj,
            "plansCatalog": PLAN_CATALOG,
            "audits": audits,
        }

    if clean_path == "api/url-analyzer/auth/resend-2fa" and method == "POST":
        pending = verify_2fa_pending_token(str(payload.get("twoFactorToken") or "").strip())
        if not pending:
            return 401, {"success": False, "error": "2FA session expired. Please sign in again."}
        try:
            r = requests.post(
                f"{DPGNOTES_API_BASE}/api/auth/send-otp",
                json={"email": pending.get("email", ""), "purpose": "2fa", "sourceApp": "AI URL Analyzer"},
                timeout=10,
            )
            jd = r.json() if r.text else {}
            if r.ok and jd.get("success"):
                return 200, {"success": True, "message": f"Verification code resent to {pending.get('email', '')}."}
            return r.status_code, {"success": False, "error": jd.get("error") or "Failed to resend OTP."}
        except Exception:
            return 503, {"success": False, "error": "Could not reach OTP service."}

    # B. SSO Popup Firebase idToken Exchange fallback via Identity Toolkit accounts:lookup
    if clean_path == "api/url-analyzer/auth/sso-exchange" and method == "POST":
        id_token = str(payload.get("idToken") or "").strip()
        if not id_token:
            return 400, {"success": False, "error": "DPGNotes sign-in token is missing."}

        lookup = requests.post(
            f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={urllib.parse.quote(key)}",
            json={"idToken": id_token},
            timeout=12,
        )
        if not lookup.ok or not lookup.json().get("users"):
            return 401, {"success": False, "error": "Could not verify DPGNotes sign-in session. Please try again."}

        u_rec = lookup.json()["users"][0]
        uid = u_rec.get("localId", "")
        email = u_rec.get("email", "")
        sso_hint = payload.get("ssoHint") if isinstance(payload.get("ssoHint"), dict) else {}
        if u_rec.get("displayName") and not sso_hint.get("name"):
            sso_hint["name"] = u_rec["displayName"]

        user_obj, quota_obj, audits, token = _build_profile_from_auth_and_fs(
            uid=uid,
            email=email,
            fb_id_token=id_token,
            fb_refresh_token=str(payload.get("refreshToken") or sso_hint.get("refreshToken") or ""),
            hint=sso_hint,
            cookie_state=cookie_state,
        )
        return 200, {
            "success": True,
            "accountCreated": False,
            "token": token,
            "user": user_obj,
            "quota": quota_obj,
            "plansCatalog": PLAN_CATALOG,
            "audits": audits,
        }

    # Verify bridge token for authenticated endpoints below
    bearer = ""
    if auth_header and auth_header.startswith("Bearer "):
        bearer = auth_header[7:].strip()
    session = verify_bridge_session_token(bearer)
    if not session:
        return None

    uid = session.get("uid", "")
    fb_tok = _refresh_fb_id_token(session)

    # C. Account & Wallet Balance
    if clean_path == "api/url-analyzer/account" and method == "GET":
        user_obj, quota_obj, _, _ = _build_profile_from_auth_and_fs(
            uid=uid,
            email=session.get("email", ""),
            fb_id_token=fb_tok,
            fb_refresh_token=session.get("fb_refresh_token", ""),
            hint={"name": session.get("name", ""), "studentId": session.get("studentId", ""), "dpgCoins": session.get("dpgCoins", 0)},
            cookie_state=cookie_state,
        )
        return 200, {
            "success": True,
            "user": user_obj,
            "quota": quota_obj,
            "plansCatalog": PLAN_CATALOG,
            "planRequests": [],
        }

    # D. Audits List / Sync / Save / Delete / Clear
    if clean_path == "api/url-analyzer/audits" and method == "GET":
        return 200, {"success": True, "audits": _fs_query_audits(uid, fb_tok)}

    if clean_path == "api/url-analyzer/audits/by-slug" and method == "GET":
        slug = (query_params or {}).get("slug", "").strip()
        audits = _fs_query_audits(uid, fb_tok)
        match = next((a for a in audits if a.get("session_slug") == slug), None)
        if not match:
            return 404, {"success": False, "error": "Audit record not found."}
        return 200, {"success": True, "audit": match}

    if clean_path == "api/url-analyzer/audits" and method == "POST":
        import re as _re
        item = payload.get("audit") if isinstance(payload.get("audit"), dict) else payload
        if not item.get("url"):
            return 400, {"success": False, "error": "Audit URL is required."}
        slug = str(item.get("session_slug") or item.get("id") or f"ua_{int(time.time() * 1000)}").strip()
        raw_doc_key = _re.sub(r"[^a-zA-Z0-9_-]", "_", f"{uid[:14]}_{slug}")[:120]
        raw_json_str = item.get("rawJson")
        if not isinstance(raw_json_str, str) or not raw_json_str.strip():
            snapshot_data = dict(item.get("reportSnapshot") or item.get("data") or {})
            snapshot_data.pop("html_content", None)
            exact_idb_shape = {
                "id": slug,
                "session_slug": slug,
                "url": str(item.get("url") or ""),
                "slug": str(item.get("slug") or ""),
                "timestamp": int(item.get("timestamp") or int(time.time() * 1000)),
                "created_at": str(item.get("created_at") or ""),
                "overall_score": int(item.get("score") or item.get("overall_score") or 0),
                "overall_rating": str(item.get("grade") or item.get("overall_rating") or "Fair"),
                "data": snapshot_data,
            }
            raw_json_str = json.dumps(exact_idb_shape, separators=(",", ":"))

        fields = {
            "uid": _to_fs_value(uid),
            "userEmail": _to_fs_value(session.get("email", "")),
            "userName": _to_fs_value(session.get("name", "")),
            "id": _to_fs_value(slug),
            "session_slug": _to_fs_value(slug),
            "action_id": _to_fs_value(str(item.get("action_id") or "")),
            "token_id": _to_fs_value(str(item.get("token_id") or "")),
            "url": _to_fs_value(str(item.get("url") or "")),
            "title": _to_fs_value(str(item.get("title") or item.get("url") or "")),
            "score": _to_fs_value(int(item.get("score") if item.get("score") is not None else (item.get("overall_score") or 0))),
            "grade": _to_fs_value(str(item.get("grade") or item.get("overall_rating") or "")),
            "audit_mode": _to_fs_value(str(item.get("audit_mode") or "standard")),
            "created_at": _to_fs_value(str(item.get("created_at") or "")),
            "timestamp": _to_fs_value(int(item.get("timestamp") or int(time.time() * 1000))),
            "rawJson": _to_fs_value(raw_json_str),
        }
        try:
            fs_resp = requests.patch(
                f"{FIRESTORE_DOC_BASE}/url_analyzer_audits/{urllib.parse.quote(raw_doc_key)}",
                json={"fields": fields},
                headers={"Authorization": f"Bearer {fb_tok}"},
                timeout=12,
            )
            if not fs_resp.ok:
                return fs_resp.status_code, {"success": False, "error": f"Firestore sync returned {fs_resp.status_code}: {fs_resp.text[:180]}"}
        except Exception as fs_exc:
            return 502, {"success": False, "error": f"Firestore sync error: {fs_exc}"}
        return 200, {"success": True, "auditId": raw_doc_key}

    if clean_path == "api/url-analyzer/audits/sync" and method == "POST":
        incoming = payload.get("audits") if isinstance(payload.get("audits"), list) else []
        existing = _fs_query_audits(uid, fb_tok)
        existing_by_slug = {a.get("session_slug"): a for a in existing if a.get("session_slug")}
        migrated = 0
        for item in incoming[:35]:
            slug = str((item or {}).get("session_slug") or (item or {}).get("id") or "")
            if not (item or {}).get("url"):
                continue
            prev = existing_by_slug.get(slug)
            # Migrate new items OR upgrade legacy rows that lack lossless rawJson
            if prev and prev.get("rawJson"):
                continue
            st, _ = _handle_local_fallback("POST", "api/url-analyzer/audits", {"audit": item}, auth_header, None)
            if st == 200:
                migrated += 1
        return 200, {"success": True, "migratedCount": migrated, "audits": _fs_query_audits(uid, fb_tok)}

    if clean_path.startswith("api/url-analyzer/audits/") and method == "DELETE":
        import re as _re
        target_id = urllib.parse.unquote(clean_path.split("api/url-analyzer/audits/", 1)[1].strip("/"))
        candidates = [target_id, _re.sub(r"[^a-zA-Z0-9_-]", "_", f"{uid[:14]}_{target_id}")[:120]]
        for cand in candidates:
            if not cand:
                continue
            try:
                requests.delete(
                    f"{FIRESTORE_DOC_BASE}/url_analyzer_audits/{urllib.parse.quote(cand)}",
                    headers={"Authorization": f"Bearer {fb_tok}"},
                    timeout=10,
                )
            except Exception:
                pass
        return 200, {"success": True, "deletedId": target_id}

    if clean_path == "api/url-analyzer/audits/clear" and method == "POST":
        audits = _fs_query_audits(uid, fb_tok)
        for a in audits:
            if a.get("id"):
                try:
                    requests.delete(
                        f"{FIRESTORE_DOC_BASE}/url_analyzer_audits/{urllib.parse.quote(a['id'])}",
                        headers={"Authorization": f"Bearer {fb_tok}"},
                        timeout=6,
                    )
                except Exception:
                    pass
        return 200, {"success": True, "deletedCount": len(audits)}

    # E. Quota Check & Consume (Strictly persisted to Firestore url_analyzer_users/{uid} + HMAC cookie)
    if clean_path == "api/url-analyzer/quota/check-and-consume" and method == "POST":
        kind = str(payload.get("kind") or "quick").lower()
        consume = payload.get("consume") is not False
        if kind not in ("quick", "deep", "live"):
            return 400, {"success": False, "error": "Invalid quota kind."}
        _, ua_doc = _fs_get_doc(f"url_analyzer_users/{uid}", fb_tok)
        snap = _compute_quota_dict(uid, ua_doc, cookie_state=cookie_state)
        if snap["remaining"].get(kind, 0) <= 0:
            p_name = snap["plan"]["name"]
            p_id = snap["plan"].get("id", "free")
            if p_id == "free":
                if kind == "quick":
                    err_msg = "Monthly Freemium limit reached (3/3 Quick Checks used this month). Upgrade to Go, Pro, or Plus for daily allowances."
                elif kind == "deep":
                    err_msg = "Monthly Freemium limit reached (1/1 Full Site Review used this month). Upgrade to Go, Pro, or Plus for daily reviews."
                else:
                    err_msg = (
                        f"Daily Live Preview limit reached (1/1 used today on Freemium; {snap['used'].get('liveMonth', 1)}/5 used this month)."
                        if snap["remaining"].get("liveToday", 0) <= 0
                        else "Monthly Live Preview limit reached (5/5 Live Previews used this month on Freemium)."
                    )
            else:
                kind_labels = {
                    "quick": ("Quick Checks", snap["used"].get("quickToday", 0), snap["limits"].get("quickPerDay", 0)),
                    "deep": ("Full Site Reviews", snap["used"].get("deepToday", 0), snap["limits"].get("deepPerDay", 0)),
                    "live": ("Live Previews", snap["used"].get("liveToday", 0), snap["limits"].get("livePerDay", 0)),
                }
                k_label, k_used, k_lim = kind_labels[kind]
                tail = "Daily limits reset automatically at midnight IST." if p_id == "plus" else "Upgrade your plan or wait until midnight IST."
                err_msg = f"Daily {k_label} limit reached on {p_name} ({k_used}/{k_lim} used today). {tail}"
            return 403, {"success": False, "allowed": False, "error": err_msg, "quota": snap}

        if consume:
            day_key, month_key = _ist_keys()
            ua_base = dict(ua_doc or {})
            u_daily = dict(ua_base.get("usageDaily") or {})
            u_monthly = dict(ua_base.get("usageMonthly") or {})
            cur_d = dict(u_daily.get(day_key) or {})
            cur_m = dict(u_monthly.get(month_key) or {})

            # Reconcile Firestore, in-memory fallback, AND HMAC-signed cookie counts so multi-lambda never undercounts
            fb_d = (_AUTH_USAGE_FALLBACK.get(uid, {}).get("usageDaily") or {}).get(day_key, {})
            fb_m = (_AUTH_USAGE_FALLBACK.get(uid, {}).get("usageMonthly") or {}).get(month_key, {})
            c_auth = ((cookie_state or {}).get("auth") or {}).get(uid, {}) if isinstance(cookie_state, dict) else {}
            cd = (c_auth.get("daily") or {}).get(day_key, {}) if isinstance(c_auth, dict) else {}
            cm = (c_auth.get("monthly") or {}).get(month_key, {}) if isinstance(c_auth, dict) else {}

            next_d = {
                "quick": max(int(cur_d.get("quick", 0)), int(fb_d.get("quick", 0)), int(cd.get("quick", 0))) + (1 if kind == "quick" else 0),
                "deep": max(int(cur_d.get("deep", 0)), int(fb_d.get("deep", 0)), int(cd.get("deep", 0))) + (1 if kind == "deep" else 0),
                "live": max(int(cur_d.get("live", 0)), int(fb_d.get("live", 0)), int(cd.get("live", 0))) + (1 if kind == "live" else 0),
            }
            next_m = {
                "quick": max(int(cur_m.get("quick", 0)), int(fb_m.get("quick", 0)), int(cm.get("quick", 0))) + (1 if kind == "quick" else 0),
                "deep": max(int(cur_m.get("deep", 0)), int(fb_m.get("deep", 0)), int(cm.get("deep", 0))) + (1 if kind == "deep" else 0),
                "live": max(int(cur_m.get("live", 0)), int(fb_m.get("live", 0)), int(cm.get("live", 0))) + (1 if kind == "live" else 0),
            }
            u_daily[day_key] = next_d
            u_monthly[month_key] = next_m

            u_rec = _AUTH_USAGE_FALLBACK.setdefault(uid, {"usageDaily": {}, "usageMonthly": {}})
            u_rec["usageDaily"][day_key] = next_d
            u_rec["usageMonthly"][month_key] = next_m

            next_total_audits = int(ua_base.get("totalAuditsRun") or 0) + (0 if kind == "live" else 1)
            next_total_live = int(ua_base.get("totalLivePreviewsRun") or 0) + (1 if kind == "live" else 0)
            ua_base["usageDaily"] = u_daily
            ua_base["usageMonthly"] = u_monthly
            ua_base["totalAuditsRun"] = next_total_audits
            ua_base["totalLivePreviewsRun"] = next_total_live

            # Persist quota counters directly into Firestore (without touching activePlan/totalCoinsSpent)
            if fb_tok:
                try:
                    patch_fields = {
                        "uid": _to_fs_value(uid),
                        "email": _to_fs_value(session.get("email", "")),
                        "name": _to_fs_value(session.get("name", "Contributor")),
                        "usageDaily": _to_fs_value(u_daily),
                        "usageMonthly": _to_fs_value(u_monthly),
                        "totalAuditsRun": _to_fs_value(next_total_audits),
                        "totalLivePreviewsRun": _to_fs_value(next_total_live),
                        "lastAuditAt": _to_fs_value(datetime.now(timezone.utc).isoformat()),
                    }
                    mask_params = "&".join(
                        f"updateMask.fieldPaths={urllib.parse.quote(fp)}"
                        for fp in ("uid", "email", "name", "usageDaily", "usageMonthly", "totalAuditsRun", "totalLivePreviewsRun", "lastAuditAt")
                    )
                    requests.patch(
                        f"{FIRESTORE_DOC_BASE}/url_analyzer_users/{urllib.parse.quote(uid)}?{mask_params}",
                        json={"fields": patch_fields},
                        headers={"Authorization": f"Bearer {fb_tok}"},
                        timeout=8,
                    )
                except Exception:
                    pass

            snap = _compute_quota_dict(uid, ua_base, cookie_state=None)
        return 200, {"success": True, "allowed": True, "quota": snap}

    # F. Manual Payment Request directly to Firestore url_analyzer_plan_requests
    if clean_path == "api/url-analyzer/plans/request-manual" and method == "POST":
        plan_id = str(payload.get("planId") or "").lower().strip()
        plan = PLAN_CATALOG.get(plan_id)
        if not plan or plan_id == "free":
            return 400, {"success": False, "error": "Invalid Audit Plan selected."}
        utr = str(payload.get("utrOrRef") or "").strip()
        if len(utr) < 4:
            return 400, {"success": False, "error": "Please enter a valid UPI Transaction ID / UTR reference."}
        req_id = f"uareq_{uid[:8]}_{int(time.time() * 1000)}"
        fields = {
            "uid": _to_fs_value(uid),
            "userEmail": _to_fs_value(session.get("email", "")),
            "userName": _to_fs_value(session.get("name", "Contributor")),
            "studentId": _to_fs_value(session.get("studentId", "")),
            "planId": _to_fs_value(plan_id),
            "planName": _to_fs_value(plan["name"]),
            "paymentMethod": _to_fs_value("manual_inr"),
            "amountInr": _to_fs_value(plan["priceInr"]),
            "amountCoinsEquivalent": _to_fs_value(plan["coinCost"]),
            "utrOrRef": _to_fs_value(utr),
            "paymentChannel": _to_fs_value(str(payload.get("paymentChannel") or "UPI (9953854901@ybl)")),
            "payerContact": _to_fs_value(str(payload.get("payerContact") or "")),
            "notes": _to_fs_value(str(payload.get("notes") or "")),
            "status": _to_fs_value("pending"),
            "createdAtMs": _to_fs_value(int(time.time() * 1000)),
        }
        r = requests.patch(
            f"{FIRESTORE_DOC_BASE}/url_analyzer_plan_requests/{req_id}",
            json={"fields": fields},
            headers={"Authorization": f"Bearer {fb_tok}"},
            timeout=10,
        )
        if not r.ok:
            return 503, {"success": False, "error": "Could not save manual payment request while DPGNotes database quota is resetting. Please send payment proof to akshatpsd2005@gmail.com."}
        return 200, {
            "success": True,
            "requestId": req_id,
            "message": f"Manual payment request recorded for {plan['name']} (Rs {plan['priceInr']}). Our admin team will verify your UTR ({utr}) shortly.",
        }

    # G. DPGCoins Purchase requires atomic server transaction or explicit POST
    if clean_path == "api/url-analyzer/plans/purchase-coins":
        if method != "POST":
            return 405, {
                "success": False,
                "error": "Use POST with an authenticated DPGNotes session to purchase a plan with DPGCoins.",
            }
        return 503, {
            "success": False,
            "error": "DPGCoins wallet deduction is temporarily unavailable while the DPGNotes transaction service restarts. Please retry in a few seconds.",
        }

    return None


def proxy_dpgnotes_request(
    method: str,
    endpoint_path: str,
    payload: Optional[Dict[str, Any]] = None,
    auth_header: Optional[str] = None,
    query_params: Optional[Dict[str, str]] = None,
    timeout: int = 16,
    cookie_state: Optional[Dict[str, Any]] = None,
) -> Tuple[int, Dict[str, Any]]:
    """
    Forwards requests to DPGNotes Backend API and falls back seamlessly to
    Firebase Identity Toolkit + Firestore REST when DPGNotes Render returns
    404/5xx or when using a bridge session token.
    """
    clean_path = endpoint_path.lstrip("/")
    url = f"{DPGNOTES_API_BASE}/{clean_path}"
    headers: Dict[str, str] = {"Content-Type": "application/json"}
    if auth_header:
        headers["Authorization"] = auth_header

    bearer = auth_header[7:].strip() if (auth_header and auth_header.startswith("Bearer ")) else ""
    is_bridge_tok = bearer.startswith("ua2.")

    # If caller holds a ua2.* bridge token: use refreshed Firebase idToken when forwarding coin purchase to Render,
    # and handle all other /api/url-analyzer/* routes locally with Firebase Auth + Firestore REST.
    if is_bridge_tok and clean_path.startswith("api/url-analyzer/"):
        if clean_path == "api/url-analyzer/plans/purchase-coins":
            if method.upper() != "POST":
                return 405, {
                    "success": False,
                    "error": "Use POST with an authenticated DPGNotes session to purchase a plan with DPGCoins.",
                }
            sess = verify_bridge_session_token(bearer)
            if not sess:
                return 401, {"success": False, "error": "Invalid or expired DPGNotes session. Please sign in again."}
            fb_tok = _refresh_fb_id_token(sess)
            if not fb_tok:
                return 401, {"success": False, "error": "Please sign out and sign in again with DPGNotes to authorize coin transfers."}
            headers["Authorization"] = f"Bearer {fb_tok}"
        else:
            fallback = _handle_local_fallback(method.upper(), clean_path, payload, auth_header, query_params, cookie_state=cookie_state)
            if fallback is not None:
                return fallback

    req_timeout = max(timeout, 35) if clean_path in (
        "api/url-analyzer/plans/purchase-coins",
        "api/url-analyzer/plans/request-manual",
        "api/url-analyzer/auth/login",
        "api/url-analyzer/auth/verify-2fa",
        "api/url-analyzer/auth/sso-exchange",
    ) else timeout

    try:
        resp = requests.request(
            method=method.upper(),
            url=url,
            json=payload if method.upper() in ("POST", "PUT", "PATCH") else None,
            params=query_params,
            headers=headers,
            timeout=req_timeout,
        )
        try:
            body = resp.json()
        except ValueError:
            body = {"success": False, "error": resp.text[:300] or "Unexpected response from DPGNotes server."}

        if resp.status_code == 401 and is_bridge_tok and clean_path == "api/url-analyzer/plans/purchase-coins":
            return 401, {
                "success": False,
                "error": "Your quick DPGNotes sign-in token expired. Please click Sign Out and Sign In again to complete the DPGCoins upgrade.",
            }

        # Fallback cleanly if Render has not yet deployed the route (404) or hits 5xx
        if (resp.status_code == 404 or resp.status_code >= 500) and clean_path.startswith("api/url-analyzer/"):
            fallback = _handle_local_fallback(method.upper(), clean_path, payload, auth_header, query_params, cookie_state=cookie_state)
            if fallback is not None:
                return fallback

        return resp.status_code, body
    except requests.RequestException as exc:
        if clean_path.startswith("api/url-analyzer/"):
            fallback = _handle_local_fallback(method.upper(), clean_path, payload, auth_header, query_params, cookie_state=cookie_state)
            if fallback is not None:
                return fallback
        return 502, {"success": False, "error": f"Could not reach DPGNotes server right now: {exc}"}
