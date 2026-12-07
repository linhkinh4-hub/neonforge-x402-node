"""SSRF protection guard blocking private, loopback, link-local, and non-HTTP URLs."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

BLOCKED_HOSTS = {"localhost", "localhost.localdomain", "metadata.google.internal"}


def _is_forbidden_ip(ip_str: str) -> bool:
    """Return True if IP address belongs to any non-public/reserved network range."""
    addr = ipaddress.ip_address(ip_str)
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_public_http_url(raw_url: str) -> str:
    """Validate that raw_url is an HTTP/HTTPS URL resolving strictly to public IPs."""
    cleaned = raw_url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme '{parsed.scheme}': only http/https allowed.")
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise ValueError("URL must include a valid hostname.")
    if hostname in BLOCKED_HOSTS or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise ValueError(f"Blocked internal hostname: {hostname}")

    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_forbidden_ip(str(ip_literal)):
            raise ValueError(f"Blocked non-public IP literal: {hostname}")
        return cleaned

    try:
        infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise ValueError(f"DNS resolution failed for {hostname}: {exc}") from exc

    if not infos:
        raise ValueError(f"No DNS records returned for {hostname}")
    for info in infos:
        sockaddr = info[4]
        resolved_ip = str(sockaddr[0]).split("%", 1)[0]
        if _is_forbidden_ip(resolved_ip):
            raise ValueError(f"Blocked non-public resolved IP {resolved_ip} for host {hostname}")
    return cleaned
