"""
Environment & Client Telemetry Detector
Provides enterprise-grade browser, device, platform, and server runtime detection.
Replaces legacy PHP get_browser() with modern HTTP Client Hints and typed telemetry.
"""

from dataclasses import asdict, dataclass
import os
import platform
import re
import sys
from typing import Any, Dict


@dataclass
class ClientTelemetry:
    browser_name: str
    browser_version: str
    layout_engine: str
    os_name: str
    os_version: str
    device_type: str
    is_mobile: bool
    accept_language: str
    client_hints_present: bool


@dataclass
class ServerTelemetry:
    python_version: str
    flask_version: str
    server_os: str
    server_arch: str
    deployment_environment: str
    serverless_mode: bool


@dataclass
class EnvironmentProfile:
    client: ClientTelemetry
    server: ServerTelemetry

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class EnvironmentDetector:
    """Enterprise OOP service for environment and browser telemetry."""

    @classmethod
    def detect(cls, flask_request) -> EnvironmentProfile:
        client = cls._parse_client(flask_request)
        server = cls._get_server_runtime()
        return EnvironmentProfile(client=client, server=server)

    @classmethod
    def _parse_client(cls, req) -> ClientTelemetry:
        headers = req.headers if req else {}
        ua_string = headers.get("User-Agent", "")

        # Check for modern W3C Client Hints (Sec-CH-UA)
        ch_ua = headers.get("Sec-CH-UA", "")
        ch_platform = headers.get("Sec-CH-UA-Platform", "").strip('"')
        ch_mobile = headers.get("Sec-CH-UA-Mobile", "")
        client_hints_present = bool(ch_ua or ch_platform)

        # Detect Browser & Engine
        browser_name = "Unknown Browser"
        browser_version = "Unknown"
        layout_engine = "Standard"

        if "Edg/" in ua_string:
            browser_name = "Microsoft Edge"
            layout_engine = "Blink"
            match = re.search(r"Edg/([0-9.]+)", ua_string)
            if match:
                browser_version = match.group(1)
        elif "Chrome/" in ua_string and "Chromium/" not in ua_string:
            browser_name = "Google Chrome"
            layout_engine = "Blink"
            match = re.search(r"Chrome/([0-9.]+)", ua_string)
            if match:
                browser_version = match.group(1)
        elif "Firefox/" in ua_string:
            browser_name = "Mozilla Firefox"
            layout_engine = "Gecko"
            match = re.search(r"Firefox/([0-9.]+)", ua_string)
            if match:
                browser_version = match.group(1)
        elif "Safari/" in ua_string and "Chrome/" not in ua_string:
            browser_name = "Apple Safari"
            layout_engine = "WebKit"
            match = re.search(r"Version/([0-9.]+)", ua_string)
            if match:
                browser_version = match.group(1)
        elif "Opera/" in ua_string or "OPR/" in ua_string:
            browser_name = "Opera"
            layout_engine = "Blink"
            match = re.search(r"(?:Opera|OPR)/([0-9.]+)", ua_string)
            if match:
                browser_version = match.group(1)

        # Detect OS & Platform
        os_name = ch_platform if ch_platform else "Unknown OS"
        os_version = ""

        if not ch_platform or ch_platform == "Unknown OS":
            if "Windows NT 10.0" in ua_string:
                os_name = "Windows"
                os_version = "10 / 11"
            elif "Windows" in ua_string:
                os_name = "Windows"
            elif "Macintosh" in ua_string or "Mac OS X" in ua_string:
                os_name = "macOS"
                match = re.search(r"Mac OS X ([0-9_]+)", ua_string)
                if match:
                    os_version = match.group(1).replace("_", ".")
            elif "Android" in ua_string:
                os_name = "Android"
                match = re.search(r"Android ([0-9.]+)", ua_string)
                if match:
                    os_version = match.group(1)
            elif "iPhone" in ua_string or "iPad" in ua_string:
                os_name = "iOS"
            elif "Linux" in ua_string:
                os_name = "Linux"

        # Detect Device Type
        is_mobile = ch_mobile == "?1" or any(m in ua_string.lower() for m in ["mobi", "android", "iphone"])
        is_tablet = "ipad" in ua_string.lower() or "tablet" in ua_string.lower()

        if is_tablet:
            device_type = "Tablet"
        elif is_mobile:
            device_type = "Mobile Device"
        else:
            device_type = "Desktop Workstation"

        lang = headers.get("Accept-Language", "en-US").split(",")[0].strip()

        return ClientTelemetry(
            browser_name=browser_name,
            browser_version=browser_version,
            layout_engine=layout_engine,
            os_name=os_name,
            os_version=os_version,
            device_type=device_type,
            is_mobile=is_mobile,
            accept_language=lang,
            client_hints_present=client_hints_present,
        )

    @classmethod
    def _get_server_runtime(cls) -> ServerTelemetry:
        import importlib.metadata

        try:
            flask_ver = importlib.metadata.version("flask")
        except Exception:
            flask_ver = "3.1.0"

        is_vercel = bool(os.getenv("VERCEL") or os.getenv("NOW_REGION"))
        is_render = bool(os.getenv("RENDER"))

        if is_vercel:
            env = "Vercel Serverless Function (Edge Lambda)"
        elif is_render:
            env = "Render Cloud Container"
        else:
            env = "Local Development Environment"

        return ServerTelemetry(
            python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            flask_version=flask_ver,
            server_os=platform.system(),
            server_arch=platform.machine(),
            deployment_environment=env,
            serverless_mode=is_vercel,
        )
