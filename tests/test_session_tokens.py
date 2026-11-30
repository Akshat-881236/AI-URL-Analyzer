import pytest
from unittest.mock import MagicMock
from services.session_token_service import SessionTokenService, EmbeddedIframeError


def test_sanitize_slug():
    assert SessionTokenService.sanitize_slug("https://example.com/blog/article") == "example_com"
    assert SessionTokenService.sanitize_slug("https://dpgnotes.web.app/viewer.html?id=123") == "dpgnotes_web_app"
    assert SessionTokenService.sanitize_slug("https://sub.domain.co.uk:8080/test") == "sub_domain_co_uk_8080"


def test_token_generation_and_validation():
    mock_request = MagicMock()
    mock_request.headers = {}
    mock_request.args = {}

    res = SessionTokenService.generate_token("https://example.com", mock_request)
    assert res["action_id"].startswith("act_")
    assert res["token_id"].startswith("tok_")
    assert res["slug"] == "example_com"
    assert res["session_slug"] == f"{res['action_id']}-example_com-{res['token_id']}"

    # Validation
    is_valid = SessionTokenService.validate_token(res["action_id"], res["token_id"], res["slug"])
    assert is_valid is True

    # Bad token
    assert SessionTokenService.validate_token(res["action_id"], "tok_invalid123", res["slug"]) is False


def test_anti_embed_detection():
    # 1. Sec-Fetch-Dest iframe
    req_iframe = MagicMock()
    req_iframe.headers = {"Sec-Fetch-Dest": "iframe"}
    req_iframe.args = {}
    with pytest.raises(EmbeddedIframeError):
        SessionTokenService.generate_token("https://example.com", req_iframe)

    # 2. Sec-Fetch-Mode nested
    req_nested = MagicMock()
    req_nested.headers = {"Sec-Fetch-Mode": "nested"}
    req_nested.args = {}
    with pytest.raises(EmbeddedIframeError):
        SessionTokenService.generate_token("https://example.com", req_nested)


def test_parse_session_slug():
    slug_str = "act_9f81a2_01ab-example_com-tok_3b4c5d6e7f80"
    act_id, slug, tok_id = SessionTokenService.parse_session_slug(slug_str)
    assert act_id == "act_9f81a2_01ab"
    assert slug == "example_com"
    assert tok_id == "tok_3b4c5d6e7f80"


def test_verify_session_slug_rejects_forged_and_manual_urls():
    # 1. Random manual URL as described by user
    manual_url_slug = "w342v5-https://dpgnotes.web.app/-j8d456"
    is_valid, reason, _ = SessionTokenService.verify_session_slug(manual_url_slug)
    assert is_valid is False
    assert "Invalid key structure" in reason or "Invalid" in reason

    # 2. Forged tokens with fake signature (using current timestamp)
    import time
    now_hex = hex(int(time.time()))[2:]
    forged_slug = f"act_{now_hex}_abcd-dpgnotes_web_app-tok_deadbeef9999"
    is_valid, reason, _ = SessionTokenService.verify_session_slug(forged_slug)
    assert is_valid is False
    assert "Forged" in reason or "unauthorized" in reason

    # 3. Legitimate token generation & verification
    mock_request = MagicMock()
    mock_request.headers = {}
    mock_request.args = {}
    token_data = SessionTokenService.generate_token("https://dpgnotes.web.app", mock_request)
    session_slug = token_data["session_slug"]

    is_valid, reason, meta = SessionTokenService.verify_session_slug(session_slug)
    assert is_valid is True
    assert reason == "Authorized"
    assert meta is not None
