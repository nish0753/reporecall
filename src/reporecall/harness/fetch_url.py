"""Fetch one file from an arbitrary public HTTPS URL, guarded against SSRF.

This is the only fetch of a caller-chosen URL in RepoRecall, and on the hosted server it
runs next to an admin API key, so it is strict:

- HTTPS on port 443 only, and no credentials in the URL;
- the hostname is resolved first and every address must be globally routable (no private,
  loopback, link-local, CGNAT, reserved, multicast or unspecified addresses, including
  IPv4 hidden inside IPv6: mapped, 6to4, Teredo, NAT64);
- the connection goes to the validated IP (with the original Host header and TLS SNI, so
  the certificate is still checked against the hostname), so DNS rebinding can't swap the
  address between check and connect;
- redirects are followed by hand, at most MAX_REDIRECTS, re-running every check per hop;
- the byte cap is enforced while streaming (Content-Length is only an early hint), with an
  overall deadline so a slow drip can't hold the worker;
- environment proxies are ignored (`trust_env=False`), since a proxy would skip the pin.
"""

from __future__ import annotations

import ipaddress
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

from reporecall.harness.cloner import HarnessError

TIMEOUT = 20.0  # per connect / read
DEADLINE = 60.0  # whole fetch, redirects included
MAX_REDIRECTS = 3
ALLOWED_PORT = 443

Resolver = Callable[[str, int], list[str]]
IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
NAT64 = ipaddress.ip_network("64:ff9b::/96")


class FetchError(HarnessError):
    """The URL was refused or the download failed. The message is safe to show."""


@dataclass(frozen=True)
class FetchedFile:
    data: bytes
    content_type: str  # as the server reported it; metadata only, never trusted for serving
    url: str  # the final URL after redirects


def system_resolver(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise FetchError(f"Couldn't resolve {host}.") from None
    return sorted({str(info[4][0]) for info in infos})


def _embedded_v4(ip: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip.sixtofour is not None:
        return ip.sixtofour
    if ip.teredo is not None:
        return ip.teredo[1]
    if ip in NAT64:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    # Deprecated IPv4-compatible form (::a.b.c.d).
    if int(ip) >> 32 == 0 and int(ip) > 1:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return None


def check_address(raw: str) -> IPAddress:
    """The parsed address if it is publicly routable; FetchError otherwise."""
    try:
        ip = ipaddress.ip_address(raw.split("%", 1)[0])  # drop an IPv6 zone id
    except ValueError:
        raise FetchError(f"Refused: {raw!r} is not an IP address.") from None
    candidates: list[IPAddress] = [ip]
    if isinstance(ip, ipaddress.IPv6Address):
        inner = _embedded_v4(ip)
        if inner is not None:
            candidates.append(inner)
    for c in candidates:
        if (
            not c.is_global
            or c.is_private
            or c.is_loopback
            or c.is_link_local
            or c.is_reserved
            or c.is_multicast
            or c.is_unspecified
        ):
            raise FetchError(
                "Refused: that URL points at a private or reserved network address. "
                "Only public internet hosts can be fetched."
            )
    return ip


def _check_url(url: str) -> tuple[str, str]:
    """Validate scheme/host/port; return (hostname, path+query)."""
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        raise FetchError("Refused: that isn't a valid URL.") from None
    if parts.scheme.lower() != "https":
        raise FetchError("Refused: only https:// URLs can be fetched.")
    if parts.username is not None or parts.password is not None:
        raise FetchError("Refused: URLs with credentials aren't allowed.")
    host = (parts.hostname or "").rstrip(".")
    if not host:
        raise FetchError("Refused: the URL has no host.")
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        raise FetchError("Refused: that host name isn't valid.") from None
    if port not in (None, ALLOWED_PORT):
        raise FetchError("Refused: only the standard HTTPS port (443) is allowed.")
    target = parts.path or "/"
    if parts.query:
        target += "?" + parts.query
    return host, target


def _pinned_addresses(host: str, resolver: Resolver) -> list[IPAddress]:
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    raw = [str(literal)] if literal is not None else resolver(host, ALLOWED_PORT)
    if not raw:
        raise FetchError(f"Couldn't resolve {host}.")
    # Every address must pass, not just the first: the OS could pick any of them.
    return [check_address(a) for a in raw]


def fetch_url(
    url: str,
    *,
    max_bytes: int,
    resolver: Resolver = system_resolver,
    transport: httpx.BaseTransport | None = None,
    timeout: float = TIMEOUT,
    deadline: float = DEADLINE,
) -> FetchedFile:
    """Download `url` (public HTTPS only) into memory, at most `max_bytes`."""
    started = time.monotonic()
    current = url
    with httpx.Client(
        transport=transport, timeout=timeout, follow_redirects=False, trust_env=False
    ) as client:
        for _hop in range(MAX_REDIRECTS + 1):
            host, target = _check_url(current)
            ip = _pinned_addresses(host, resolver)[0]
            ip_host = f"[{ip}]" if ip.version == 6 else str(ip)
            request = client.build_request(
                "GET",
                f"https://{ip_host}{target}",
                headers={"Host": host},
                extensions={"sni_hostname": host},
            )
            try:
                response = client.send(request, stream=True)
            except httpx.HTTPError as exc:
                raise FetchError(f"Couldn't download from {host}: {type(exc).__name__}.") from None
            try:
                if response.is_redirect:
                    location = response.headers.get("location", "")
                    if not location:
                        raise FetchError(f"{host} sent a redirect without a location.")
                    current = urljoin(f"https://{host}{target}", location)
                    continue
                if not response.is_success:
                    raise FetchError(f"{host} returned HTTP {response.status_code}.")
                declared = response.headers.get("content-length", "")
                if declared.isdigit() and int(declared) > max_bytes:
                    raise FetchError(_too_big(max_bytes))
                data = bytearray()
                try:
                    for chunk in response.iter_bytes():  # decoded: the cap bounds gzip bombs too
                        data.extend(chunk)
                        if len(data) > max_bytes:
                            raise FetchError(_too_big(max_bytes))
                        if time.monotonic() - started > deadline:
                            raise FetchError(
                                f"Download from {host} took longer than {deadline:.0f}s."
                            )
                except httpx.HTTPError as exc:
                    raise FetchError(
                        f"Download from {host} failed: {type(exc).__name__}."
                    ) from None
                content_type = response.headers.get("content-type", "").split(";")[0].strip()
                return FetchedFile(bytes(data), content_type, f"https://{host}{target}")
            finally:
                response.close()
    raise FetchError(f"Refused: more than {MAX_REDIRECTS} redirects.")


def _too_big(max_bytes: int) -> str:
    return f"The file is larger than the {max_bytes / (1024 * 1024):.1f} MiB limit."
