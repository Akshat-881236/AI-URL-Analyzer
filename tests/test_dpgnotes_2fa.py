from unittest.mock import MagicMock, patch
import pytest

from app import create_app
from config import TestingConfig
from services.dpgnotes_bridge import issue_2fa_pending_token, verify_2fa_pending_token


@pytest.fixture
def client():
    app = create_app(TestingConfig)
    with app.test_client() as test_client:
        yield test_client


def test_2fa_pending_token_roundtrip():
    tok = issue_2fa_pending_token({
        "uid": "uid_123",
        "email": "user@example.com",
        "challengeId": "ch_1",
        "challengeSecret": "sec_1",
    })
    assert tok.startswith("ua2fa.")
    parsed = verify_2fa_pending_token(tok)
    assert parsed is not None
    assert parsed["uid"] == "uid_123"
    assert parsed["email"] == "user@example.com"
    assert verify_2fa_pending_token(tok + "tamper") is None


def test_dpgnotes_config_includes_anh_dashboard_url(client):
    res = client.get("/api/dpgnotes/config")
    assert res.status_code == 200
    data = res.get_json()
    assert data["anh_dashboard_url"] == "https://anh-dashboard-881238.web.app"


@patch("services.dpgnotes_bridge.requests.post")
@patch("services.dpgnotes_bridge.requests.patch")
@patch("services.dpgnotes_bridge._fs_get_doc")
def test_fallback_login_enforces_2fa_when_enabled(mock_fs_get, mock_patch, mock_post, client):
    from services.dpgnotes_bridge import _handle_local_fallback

    fb_signin_resp = MagicMock(ok=True)
    fb_signin_resp.json.return_value = {
        "localId": "dpg_u1",
        "email": "student@dpgnotes.app",
        "idToken": "fb_id_tok",
        "refreshToken": "fb_ref_tok",
        "displayName": "Student One",
    }
    otp_resp = MagicMock(ok=True)
    otp_resp.json.return_value = {"success": True}
    mock_post.side_effect = [fb_signin_resp, otp_resp]
    mock_patch.return_value = MagicMock(ok=True)
    mock_fs_get.return_value = (200, {"uid": "dpg_u1", "twoFactorEnabled": True})

    status, body = _handle_local_fallback(
        "POST",
        "api/url-analyzer/auth/login",
        {"identifier": "student@dpgnotes.app", "password": "secret"},
        None,
        None,
    )
    assert status == 200
    assert body["requires2fa"] is True
    assert "twoFactorToken" in body
    assert "token" not in body
    assert "anh_dashboard" in body["twoFactorMethods"]


@patch("services.dpgnotes_bridge._fs_query_audits")
@patch("services.dpgnotes_bridge._fs_get_doc")
def test_fallback_verify_2fa_via_anh_dashboard_challenge(mock_fs_get, mock_audits, client):
    from services.dpgnotes_bridge import _handle_local_fallback

    tok = issue_2fa_pending_token({
        "uid": "dpg_u1",
        "email": "student@dpgnotes.app",
        "name": "Student One",
        "fb_id_token": "fb_tok",
        "fb_refresh_token": "",
        "fb_exp": 9999999999,
        "challengeId": "anh2fa_abc",
        "challengeSecret": "secret_xyz",
    })
    mock_fs_get.side_effect = [
        (200, {"status": "approved", "challengeSecret": "secret_xyz"}),
        (200, {"uid": "dpg_u1", "email": "student@dpgnotes.app", "name": "Student One", "dpgCoins": 500}),
        (404, None),
    ]
    mock_audits.return_value = []

    status, body = _handle_local_fallback(
        "POST",
        "api/url-analyzer/auth/verify-2fa",
        {"twoFactorToken": tok, "challengeId": "anh2fa_abc", "challengeSecret": "secret_xyz", "mode": "challenge"},
        None,
        None,
    )
    assert status == 200
    assert body["success"] is True
    assert body["token"].startswith("ua2.")
    assert body["user"]["uid"] == "dpg_u1"


@patch("services.dpgnotes_bridge.requests.post")
@patch("services.dpgnotes_bridge.requests.patch")
@patch("services.dpgnotes_bridge._fs_get_doc")
def test_fallback_login_enforces_anh_only_2fa(mock_fs_get, mock_patch, mock_post):
    from services.dpgnotes_bridge import _handle_local_fallback

    fb_signin_resp = MagicMock(ok=True)
    fb_signin_resp.json.return_value = {
        "localId": "dpg_u2",
        "email": "anhonly@dpgnotes.app",
        "idToken": "fb_id_tok",
        "refreshToken": "fb_ref_tok",
        "displayName": "Anh Only",
    }
    mock_post.return_value = fb_signin_resp
    mock_patch.return_value = MagicMock(ok=True)
    mock_fs_get.return_value = (200, {"uid": "dpg_u2", "twoFactorEnabled": False, "anh2faEnabled": True})

    status, body = _handle_local_fallback(
        "POST",
        "api/url-analyzer/auth/login",
        {"identifier": "anhonly@dpgnotes.app", "password": "secret"},
        None,
        None,
    )
    assert status == 200
    assert body["requires2fa"] is True
    assert body["emailOtpEnabled"] is False
    assert body["anh2faEnabled"] is True
    assert body["twoFactorMethods"] == ["anh_dashboard"]
    assert mock_post.call_count == 1  # only Identity Toolkit, send-otp not called


@patch("services.dpgnotes_bridge.requests.post")
@patch("services.dpgnotes_bridge._fs_get_doc")
def test_fallback_login_enforces_otp_only_with_source_app(mock_fs_get, mock_post):
    from services.dpgnotes_bridge import _handle_local_fallback

    fb_signin_resp = MagicMock(ok=True)
    fb_signin_resp.json.return_value = {
        "localId": "dpg_u3",
        "email": "otponly@dpgnotes.app",
        "idToken": "fb_id_tok",
        "refreshToken": "fb_ref_tok",
        "displayName": "Otp Only",
    }
    otp_resp = MagicMock(ok=True)
    otp_resp.json.return_value = {"success": True}
    mock_post.side_effect = [fb_signin_resp, otp_resp]
    mock_fs_get.return_value = (200, {"uid": "dpg_u3", "twoFactorEnabled": True, "anh2faEnabled": False})

    status, body = _handle_local_fallback(
        "POST",
        "api/url-analyzer/auth/login",
        {"identifier": "otponly@dpgnotes.app", "password": "secret"},
        None,
        None,
    )
    assert status == 200
    assert body["requires2fa"] is True
    assert body["emailOtpEnabled"] is True
    assert body["anh2faEnabled"] is False
    assert body["twoFactorMethods"] == ["email_otp"]
    sent_json = mock_post.call_args_list[1].kwargs["json"]
    assert sent_json["sourceApp"] == "AI URL Analyzer"

