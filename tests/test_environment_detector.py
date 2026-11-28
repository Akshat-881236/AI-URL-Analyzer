import pytest
from flask import Request
from services.environment_detector import EnvironmentDetector, ClientTelemetry, ServerTelemetry


class DummyRequest:
    def __init__(self, headers):
        self.headers = headers


def test_environment_detector_chrome_windows():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Sec-CH-UA": '"Chromium";v="122", "Not(A:Brand";v="24", "Google Chrome";v="122"',
        "Sec-CH-UA-Platform": '"Windows"',
        "Sec-CH-UA-Mobile": "?0",
        "Accept-Language": "en-US,en;q=0.9"
    }
    req = DummyRequest(headers)
    profile = EnvironmentDetector.detect(req)

    assert profile.client.browser_name == "Google Chrome"
    assert profile.client.layout_engine == "Blink"
    assert profile.client.os_name == "Windows"
    assert profile.client.device_type == "Desktop Workstation"
    assert profile.client.client_hints_present is True
    assert profile.server.python_version is not None
    assert profile.server.flask_version is not None


def test_environment_detector_firefox_linux():
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:123.0) Gecko/20100101 Firefox/123.0",
        "Accept-Language": "en-GB,en;q=0.5"
    }
    req = DummyRequest(headers)
    profile = EnvironmentDetector.detect(req)

    assert profile.client.browser_name == "Mozilla Firefox"
    assert profile.client.layout_engine == "Gecko"
    assert profile.client.os_name == "Linux"
    assert profile.client.device_type == "Desktop Workstation"
    assert profile.client.client_hints_present is False
