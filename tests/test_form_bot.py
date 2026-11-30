import pytest
from services.form_bot_service import FormBotService

SAMPLE_HTML_FORMS = """
<!DOCTYPE html>
<html>
<body>
    <!-- Search Form -->
    <form id="search-box" action="/search" method="GET">
        <input type="search" name="q" placeholder="Search site...">
        <button type="submit">Search</button>
    </form>

    <!-- Contact Form with CSRF -->
    <form id="contact-form" action="/contact" method="POST">
        <input type="hidden" name="csrf_token" value="abc123token">
        <input type="text" name="name" required>
        <input type="email" name="email" required>
        <textarea name="message"></textarea>
        <input type="submit" value="Send">
    </form>

    <!-- Login Form -->
    <form id="login-form" action="http://insecure-auth.com/login" method="POST">
        <input type="text" name="username">
        <input type="password" name="password">
        <button type="submit">Log In</button>
    </form>
</body>
</html>
"""


def test_form_bot_discovery():
    bot = FormBotService("https://example.com", SAMPLE_HTML_FORMS, mode="Mode A")
    report = bot.audit()

    assert report.forms_count == 3
    assert len(report.forms) == 3

    # Check search form
    search_form = next(f for f in report.forms if f["form_id"] == "search-box")
    assert search_form["is_search_form"] is True
    assert search_form["method"] == "GET"

    # Check contact form
    contact_form = next(f for f in report.forms if f["form_id"] == "contact-form")
    assert contact_form["has_csrf_token"] is True
    assert contact_form["method"] == "POST"

    # Check insecure login form warning
    login_form = next(f for f in report.forms if f["form_id"] == "login-form")
    assert login_form["is_login_or_auth"] is True
    assert any("CRITICAL: Form 'login-form' captures credentials" in s for s in report.security_evaluations)


def test_form_bot_mode_b_mocking():
    bot = FormBotService("https://example.com", SAMPLE_HTML_FORMS, mode="Mode B")
    report = bot.audit()

    # In Mode B, sensitive login forms should be skipped safely
    skipped_steps = [s for s in report.interaction_log if s["status"] == "SKIPPED"]
    assert len(skipped_steps) >= 1

    # Safe inputs should use RFC 2606 mock values
    mock_fill_steps = [s for s in report.interaction_log if s["action"] == "mock_fill"]
    assert len(mock_fill_steps) > 0
    assert any("example.com" in s["value_used"] for s in mock_fill_steps)
