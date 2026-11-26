import ipaddress
import pytest
from services.url_fetcher import (
    SafeURLFetcher,
    SSRFError,
    URLValidationError,
    validate_ip_address,
    validate_url,
)


def test_valid_public_urls():
    """Ensure standard public URLs pass validation."""
    valid_urls = [
        "https://example.com",
        "http://example.com/path?query=1",
        "https://www.google.com/search",
        "python.org"  # Automatically normalized with https://
    ]
    for u in valid_urls:
        validated = validate_url(u)
        assert validated.startswith("http")


def test_invalid_scheme_rejection():
    """Ensure unsupported or dangerous schemes are blocked."""
    invalid_schemes = [
        "ftp://example.com/file.txt",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "data:text/html,<h1>Test</h1>",
        "gopher://example.com"
    ]
    for url in invalid_schemes:
        with pytest.raises(URLValidationError):
            validate_url(url)


def test_url_credentials_blocked():
    """Ensure embedded user credentials trigger SSRF/security error."""
    with pytest.raises(SSRFError):
        validate_url("https://admin:secret123@example.com")


def test_loopback_and_localhost_blocked():
    """Ensure localhost and loopback variations are blocked."""
    loopbacks = [
        "http://localhost",
        "http://localhost:8080",
        "http://127.0.0.1",
        "http://127.0.0.2:3000",
        "http://[::1]"
    ]
    for u in loopbacks:
        with pytest.raises((SSRFError, URLValidationError)):
            validate_url(u)


def test_private_ip_blocking():
    """Ensure RFC 1918 private IPs are blocked."""
    private_ips = [
        "http://192.168.1.1",
        "http://10.0.0.1",
        "http://172.16.0.1",
        "http://172.31.255.255"
    ]
    for u in private_ips:
        with pytest.raises(SSRFError):
            validate_url(u)


def test_cloud_metadata_blocked():
    """Ensure AWS/GCP/Azure link-local metadata endpoints are strictly blocked."""
    metadata_endpoints = [
        "http://169.254.169.254",
        "http://169.254.169.254/latest/meta-data/"
    ]
    for u in metadata_endpoints:
        with pytest.raises(SSRFError):
            validate_url(u)


def test_ip_address_validator():
    """Directly test validate_ip_address helper."""
    # Loopback
    with pytest.raises(SSRFError):
        validate_ip_address(ipaddress.ip_address("127.0.0.1"))

    # Private
    with pytest.raises(SSRFError):
        validate_ip_address(ipaddress.ip_address("192.168.0.100"))

    # Link-local
    with pytest.raises(SSRFError):
        validate_ip_address(ipaddress.ip_address("169.254.1.1"))

    # Valid public IP should not raise
    validate_ip_address(ipaddress.ip_address("8.8.8.8"))
    validate_ip_address(ipaddress.ip_address("1.1.1.1"))


def test_url_max_length_limit():
    """Ensure excessively long URLs are rejected."""
    long_url = "https://example.com/" + ("a" * 2100)
    with pytest.raises(URLValidationError):
        validate_url(long_url, max_length=2048)
