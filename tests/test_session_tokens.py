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
    slug_str = "act_9f81a2-example_com-tok_3b4c5d6e7f80"
    act_id, slug, tok_id = SessionTokenService.parse_session_slug(slug_str)
    assert act_id == "act_9f81a2"
    assert slug == "example_com"
    assert tok_id == "tok_3b4c5d6e7f80"
