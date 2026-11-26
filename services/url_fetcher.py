import ipaddress
import logging
import re
import socket
import time
from urllib.parse import urljoin, urlparse

import requests

logger = logging.getLogger(__name__)

# Reserved/Private IP networks to block for SSRF prevention
BLOCKED_NETWORKS = [
    ipaddress.ip_network("0.0.0.0/8"),          # Current network (only valid as source)
    ipaddress.ip_network("10.0.0.0/8"),         # Private-Use (RFC 1918)
    ipaddress.ip_network("100.64.0.0/10"),      # Shared Address Space (Carrier-Grade NAT)
    ipaddress.ip_network("127.0.0.0/8"),        # Loopback
    ipaddress.ip_network("169.254.0.0/16"),     # Link Local / Cloud Metadata (AWS/GCP/Azure)
    ipaddress.ip_network("172.16.0.0/12"),      # Private-Use (RFC 1918)
    ipaddress.ip_network("192.0.0.0/24"),       # IETF Protocol Assignments
    ipaddress.ip_network("192.0.2.0/24"),       # Documentation (TEST-NET-1)
    ipaddress.ip_network("192.88.99.0/24"),     # 6to4 Relay Anycast
    ipaddress.ip_network("192.168.0.0/16"),     # Private-Use (RFC 1918)
    ipaddress.ip_network("198.18.0.0/15"),      # Benchmarking
    ipaddress.ip_network("198.51.100.0/24"),    # Documentation (TEST-NET-2)
    ipaddress.ip_network("203.0.113.0/24"),     # Documentation (TEST-NET-3)
    ipaddress.ip_network("224.0.0.0/4"),        # Multicast
    ipaddress.ip_network("240.0.0.0/4"),        # Reserved for Future Use
    ipaddress.ip_network("255.255.255.255/32"), # Limited Broadcast
    # IPv6 blocked ranges
    ipaddress.ip_network("::/128"),             # Unspecified
    ipaddress.ip_network("::1/128"),            # Loopback
    ipaddress.ip_network("fc00::/7"),           # Unique Local Address (ULA)
    ipaddress.ip_network("fe80::/10"),          # Link-Local Unicast
    ipaddress.ip_network("ff00::/8"),           # Multicast
    ipaddress.ip_network("2001:db8::/32"),      # Documentation
]


class URLValidationError(ValueError):
    """Raised when URL format or scheme is invalid."""
    pass


class SSRFError(ValueError):
    """Raised when URL attempts to access private, local, or internal addresses."""
    pass


class FetchError(Exception):
    """Raised when fetching webpage fails."""
    pass


class ResponseSizeLimitError(FetchError):
    """Raised when response body exceeds maximum allowed size."""
    pass


class InvalidContentTypeError(FetchError):
    """Raised when target does not serve HTML content."""
    pass


def validate_ip_address(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    """Ensure IP address is public and globally routable."""
    # Check if IPv6 mapped IPv4 address (e.g. ::ffff:127.0.0.1)
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped:
        ip_obj = ip_obj.ipv4_mapped

    if ip_obj.is_loopback:
        raise SSRFError(f"Access to loopback address ({ip_obj}) is blocked.")

    if ip_obj.is_private:
        raise SSRFError(f"Access to private IP address ({ip_obj}) is blocked.")

    if ip_obj.is_link_local:
        raise SSRFError(f"Access to link-local / metadata address ({ip_obj}) is blocked.")

    if ip_obj.is_multicast or ip_obj.is_reserved or ip_obj.is_unspecified:
        raise SSRFError(f"Access to reserved IP address ({ip_obj}) is blocked.")

    for network in BLOCKED_NETWORKS:
        if ip_obj in network:
            raise SSRFError(f"Access to restricted IP range ({network}) is blocked.")


def validate_url(url: str, max_length: int = 2048) -> str:
    """
    Strictly validates URL syntax, scheme, credentials, and resolves DNS to detect SSRF targets.
    Returns cleaned canonical URL string.
    """
    if not url or not isinstance(url, str):
        raise URLValidationError("Please provide a valid website URL.")

    url = url.strip()

    if len(url) > max_length:
        raise URLValidationError(f"URL exceeds maximum allowed length of {max_length} characters.")

    # Check if scheme is specified (e.g. javascript:..., file:..., ftp://..., http://...)
    scheme_match = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):", url)
    if scheme_match:
        detected_scheme = scheme_match.group(1).lower()
        if detected_scheme not in ("http", "https"):
            raise URLValidationError(
                f"Unsupported scheme '{detected_scheme}'. Only HTTP and HTTPS URLs are allowed."
            )
        # If http: or https: without '//', normalize
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
            url = f"{detected_scheme}://" + url[len(detected_scheme) + 1:].lstrip("/")
    else:
        # No scheme specified (e.g. 'example.com'), default to https://
        url = "https://" + url

    try:
        parsed = urlparse(url)
    except Exception as e:
        raise URLValidationError(f"Invalid URL structure: {e}")

    if parsed.scheme.lower() not in ("http", "https"):
        raise URLValidationError(
            f"Unsupported scheme '{parsed.scheme}'. Only HTTP and HTTPS URLs are allowed."
        )

    try:
        target_port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError:
        raise URLValidationError("Invalid port specified in URL.")

    if not parsed.hostname:
        raise URLValidationError("URL must include a valid hostname.")

    if parsed.username or parsed.password:
        raise SSRFError("URLs containing embedded username or password credentials are not allowed.")

    hostname = parsed.hostname.strip().lower()

    # Block obvious local names without needing DNS
    blocked_hostnames = {
        "localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback",
        "metadata.google.internal", "instance-data"
    }
    if hostname in blocked_hostnames or hostname.endswith(".localhost"):
        raise SSRFError(f"Access to host '{hostname}' is blocked.")

    # Check if hostname is directly an IP literal
    try:
        direct_ip = ipaddress.ip_address(hostname.strip("[]"))
        validate_ip_address(direct_ip)
    except ValueError:
        # Hostname is a domain name; resolve DNS
        try:
            addr_info = socket.getaddrinfo(
                hostname,
                target_port,
                proto=socket.IPPROTO_TCP,
                type=socket.SOCK_STREAM
            )
        except socket.gaierror as e:
            raise URLValidationError(f"Unable to resolve website hostname '{hostname}': {e.strerror}")

        if not addr_info:
            raise URLValidationError(f"Could not resolve any IP address for '{hostname}'.")

        # Validate all resolved IPs
        for addr in addr_info:
            ip_str = addr[4][0]
            try:
                resolved_ip = ipaddress.ip_address(ip_str)
                validate_ip_address(resolved_ip)
            except ValueError as e:
                raise SSRFError(f"Resolved address for '{hostname}' is invalid: {e}")

    return url


class SafeURLFetcher:
    """
    Secure HTTP Client with:
    - SSRF protection on every step
    - Manual validated redirect chain tracking
    - Streamed response reading with strict size limits
    - Content-type validation
    - Elapsed response timing
    """

    def __init__(
        self,
        fetch_timeout: int = 20,
        max_response_size: int = 2 * 1024 * 1024,
        max_redirects: int = 3,
        user_agent: str = "AI-URL-Analyzer/2.0 (SEO Audit Engine; +https://github.com/)"
    ):
        self.fetch_timeout = fetch_timeout
        self.max_response_size = max_response_size
        self.max_redirects = max_redirects
        self.user_agent = user_agent

    def fetch(self, initial_url: str) -> dict:
        """
        Executes safe fetch of target URL following validated redirects.
        Returns dictionary containing:
        - submitted_url
        - final_url
        - status_code
        - response_time_ms
        - content_type
        - html_content
        - headers (dict)
        - redirect_chain (list)
        - is_https (bool)
        """
        current_url = validate_url(initial_url)
        redirect_chain = []
        total_redirects = 0
        start_time = time.perf_counter()

        session = requests.Session()
        session.headers.update({
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
        })

        try:
            while True:
                # Validate URL before every HTTP request
                current_url = validate_url(current_url)

                try:
                    response = session.get(
                        current_url,
                        timeout=(self.fetch_timeout / 2, self.fetch_timeout),
                        allow_redirects=False,
                        stream=True
                    )
                except requests.exceptions.SSLError as ssl_err:
                    raise FetchError(f"SSL/TLS verification failed: {ssl_err}")
                except requests.exceptions.Timeout:
                    raise FetchError(f"Request timed out after {self.fetch_timeout}s while connecting to {current_url}.")
                except requests.exceptions.RequestException as req_err:
                    raise FetchError(f"Network error when connecting to website: {req_err}")

                # Check for redirects
                if response.is_redirect or response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("Location")
                    if not location:
                        raise FetchError(f"Received redirect status {response.status_code} without Location header.")

                    # Build absolute next URL
                    next_url = urljoin(current_url, location)
                    redirect_chain.append({
                        "from": current_url,
                        "to": next_url,
                        "status_code": response.status_code
                    })

                    total_redirects += 1
                    if total_redirects > self.max_redirects:
                        raise FetchError(
                            f"Exceeded maximum allowed redirects ({self.max_redirects}). Possible redirect loop."
                        )

                    current_url = next_url
                    response.close()
                    continue

                # Final response reached
                content_type = response.headers.get("Content-Type", "")
                if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
                    response.close()
                    raise InvalidContentTypeError(
                        f"The submitted URL returned non-HTML content-type '{content_type}'. "
                        "Only public HTML web pages can be audited."
                    )

                # Check Content-Length header if provided
                declared_length = response.headers.get("Content-Length")
                if declared_length and declared_length.isdigit():
                    if int(declared_length) > self.max_response_size:
                        response.close()
                        raise ResponseSizeLimitError(
                            f"Content-Length ({int(declared_length)} bytes) exceeds max limit of {self.max_response_size} bytes."
                        )

                # Stream content safely up to max_response_size
                content_bytes = bytearray()
                for chunk in response.iter_content(chunk_size=8192):
                    content_bytes.extend(chunk)
                    if len(content_bytes) > self.max_response_size:
                        response.close()
                        raise ResponseSizeLimitError(
                            f"Page response exceeded maximum allowed limit of {self.max_response_size} bytes."
                        )

                # Decode HTML with detected or UTF-8 encoding
                encoding = response.encoding or "utf-8"
                try:
                    html_text = content_bytes.decode(encoding, errors="replace")
                except Exception:
                    html_text = content_bytes.decode("utf-8", errors="replace")

                elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
                is_https = urlparse(current_url).scheme.lower() == "https"

                # Check robots.txt for sitemap in the background / safely
                sitemaps_found = self._check_robots_txt(current_url, session)

                return {
                    "submitted_url": initial_url,
                    "final_url": current_url,
                    "status_code": response.status_code,
                    "response_time_ms": elapsed_ms,
                    "content_type": content_type,
                    "html_content": html_text,
                    "content_length": len(content_bytes),
                    "headers": dict(response.headers),
                    "redirect_chain": redirect_chain,
                    "is_https": is_https,
                    "sitemaps": sitemaps_found
                }
        finally:
            session.close()

    def _check_robots_txt(self, base_url: str, session: requests.Session) -> list:
        """Safely fetch and parse robots.txt for Sitemap references."""
        sitemaps = []
        try:
            parsed = urlparse(base_url)
            robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
            # Validate robots.txt URL
            validate_url(robots_url)

            res = session.get(robots_url, timeout=4, allow_redirects=False, stream=True)
            if res.status_code == 200:
                text = res.text[:50000]  # Read first 50KB only
                for line in text.splitlines():
                    line = line.strip()
                    if line.lower().startswith("sitemap:"):
                        sitemap_url = line.split(":", 1)[1].strip()
                        if sitemap_url:
                            sitemaps.append(sitemap_url)
            res.close()
        except Exception as e:
            logger.debug(f"Could not fetch robots.txt for {base_url}: {e}")
        return sitemaps
