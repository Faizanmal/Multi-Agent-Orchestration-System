"""Fail-closed HTTPS egress for user-controlled URLs.

DNS is resolved once per hop and the connection is pinned to a validated public
address. Redirects are followed manually and each destination is revalidated.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import logging
import os
import socket
import ssl
from urllib.parse import urljoin, urlsplit

logger = logging.getLogger(__name__)
MAX_REDIRECTS = 3
MAX_RESPONSE_BYTES = 1_000_000
ALLOWED_PORTS = {443}


class EgressDenied(ValueError):
    """The destination or response violates outbound request policy."""


def _allowed_hosts(allowlist: set[str] | None = None) -> set[str]:
    configured = os.getenv("EGRESS_ALLOWED_HOSTS", "")
    hosts = {
        value.strip().lower().rstrip(".")
        for value in configured.split(",")
        if value.strip()
    }
    if allowlist is not None:
        hosts |= {value.strip().lower().rstrip(".") for value in allowlist}
    return hosts


def _resolve_public(host: str, port: int) -> list[str]:
    try:
        results = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise EgressDenied("Destination resolution failed.") from exc
    addresses = sorted({result[4][0] for result in results})
    if not addresses or any(
        not ipaddress.ip_address(address).is_global for address in addresses
    ):
        raise EgressDenied("Destination resolves to a prohibited address.")
    return addresses


def validate_destination(
    url: str, *, allowlist: set[str] | None = None
) -> tuple[str, int, str, str]:
    try:
        parsed = urlsplit(url)
        host = (
            (parsed.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        )
        port = parsed.port or 443
    except (ValueError, UnicodeError) as exc:
        raise EgressDenied("Invalid destination URL.") from exc
    if (
        parsed.scheme.lower() != "https"
        or not host
        or parsed.username
        or parsed.password
    ):
        raise EgressDenied("Only credential-free HTTPS destinations are permitted.")
    if port not in ALLOWED_PORTS:
        raise EgressDenied("Destination port is prohibited.")
    allowed = _allowed_hosts(allowlist)
    if not allowed or host not in allowed:
        raise EgressDenied("Destination host is not allowlisted.")
    addresses = _resolve_public(host, port)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    return host, port, path, addresses[0]


def safe_fetch(
    url: str,
    *,
    allowlist: set[str] | None = None,
    max_bytes: int = MAX_RESPONSE_BYTES,
    timeout: float = 5.0,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> tuple[int, dict[str, str], bytes, str]:
    """Fetch bounded content over pinned HTTPS; return status, headers, body, final URL."""
    if (
        method not in {"GET", "HEAD", "POST"}
        or not 1 <= max_bytes <= MAX_RESPONSE_BYTES
        or not 0 < timeout <= 10
    ):
        raise EgressDenied("Request violates egress limits.")
    if body is not None and (method != "POST" or len(body) > 256_000):
        raise EgressDenied("Request body exceeds egress limits.")
    request_headers = {
        "User-Agent": "MAOS-egress/1.0",
        "Accept": "*/*",
        "Connection": "close",
    }
    for key, value in (headers or {}).items():
        if key.lower() in {"host", "connection", "content-length", "transfer-encoding"}:
            raise EgressDenied("Request header is not permitted.")
        if (
            not isinstance(value, str)
            or len(value) > 4096
            or "\r" in key + value
            or "\n" in key + value
        ):
            raise EgressDenied("Request header is invalid.")
        request_headers[key] = value
    current = url
    for hop in range(MAX_REDIRECTS + 1):
        host = urlsplit(current).hostname or "invalid"
        connection = None
        raw = None
        try:
            host, port, path, address = validate_destination(
                current, allowlist=allowlist
            )
            raw = socket.create_connection((address, port), timeout=timeout)
            tls = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
            connection = http.client.HTTPSConnection(
                host, port, timeout=timeout, context=ssl.create_default_context()
            )
            connection.sock = tls
            connection.request(
                method, path, body=body, headers={"Host": host, **request_headers}
            )
            response = connection.getresponse()
            headers = {key.lower(): value for key, value in response.getheaders()}
            if response.status in {301, 302, 303, 307, 308}:
                location = headers.get("location")
                if (
                    not location
                    or hop >= MAX_REDIRECTS
                    or method == "POST"
                    or any(key.lower() == "authorization" for key in request_headers)
                ):
                    raise EgressDenied("Redirect limit exceeded.")
                current = urljoin(current, location)
                continue
            length = headers.get("content-length")
            if length and int(length) > max_bytes:
                raise EgressDenied("Response exceeds size limit.")
            body = response.read(max_bytes + 1) if method != "HEAD" else b""
            if len(body) > max_bytes:
                raise EgressDenied("Response exceeds size limit.")
            logger.info(
                "egress_request host=%s port=%s status=%s bytes=%s",
                host,
                port,
                response.status,
                len(body),
            )
            return response.status, headers, body, current
        except EgressDenied:
            logger.warning("egress_denied host=%s reason=policy", host)
            raise
        except Exception as exc:
            logger.warning(
                "egress_failed host=%s error_type=%s", host, type(exc).__name__
            )
            raise EgressDenied("Outbound request failed.") from exc
        finally:
            try:
                if connection is not None:
                    connection.close()
                elif raw is not None:
                    raw.close()
            except OSError as exc:  # best-effort close
                logger.debug("egress_close_failed error_type=%s", type(exc).__name__)
    raise EgressDenied("Redirect limit exceeded.")


def safe_post_json(
    url: str,
    payload: object,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 5.0,
):
    """Bounded, pinned JSON POST for configured outbound webhook integrations."""
    try:
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
    except (TypeError, ValueError) as exc:
        raise EgressDenied("Request payload is invalid.") from exc
    request_headers = {"Content-Type": "application/json", **(headers or {})}
    status, response_headers, body, final_url = safe_fetch(
        url,
        method="POST",
        headers=request_headers,
        body=encoded,
        max_bytes=256_000,
        timeout=timeout,
    )
    return status, response_headers, body, final_url
