"""SSRF guard for harness/fetch_url.py. Offline: fake DNS + httpx.MockTransport."""

from __future__ import annotations

import httpx
import pytest

from reporecall.harness.fetch_url import FetchError, check_address, fetch_url

PUBLIC = "93.184.215.14"
PUBLIC_V6 = "2606:2800:21f:cb07:6820:80da:af6b:8b2c"

DNS = {
    "files.example.com": [PUBLIC],
    "v6.example.com": [PUBLIC_V6],
    "evil.example.com": ["10.0.0.7"],
    "mixed.example.com": [PUBLIC, "127.0.0.1"],  # one bad answer poisons the lot
    "meta.example.com": ["169.254.169.254"],
}


def resolver(host: str, _port: int) -> list[str]:
    if host not in DNS:
        raise FetchError(f"Couldn't resolve {host}.")
    return DNS[host]


class Recorder:
    """A transport that serves canned responses and records what was contacted."""

    def __init__(self, routes: dict[str, httpx.Response] | None = None) -> None:
        self.routes = routes or {}
        self.seen: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        key = f"{request.headers['host']}{request.url.raw_path.decode()}"
        return self.routes.get(
            key, httpx.Response(200, content=b"hello", headers={"content-type": "text/plain"})
        )


def fetch(url: str, rec: Recorder | None = None, max_bytes: int = 1024) -> bytes:
    transport = httpx.MockTransport(rec or Recorder())
    return fetch_url(url, max_bytes=max_bytes, resolver=resolver, transport=transport).data


@pytest.mark.parametrize(
    "url",
    [
        "http://files.example.com/a.pdf",
        "file:///etc/passwd",
        "data:text/plain,hello",
        "ftp://files.example.com/a",
        "gopher://files.example.com/",
        "https://169.254.169.254/computeMetadata/v1/",
        "https://[::ffff:169.254.169.254]/latest/meta-data/",
        "https://[::ffff:7f00:1]/",
        "https://127.0.0.1/",
        "https://10.0.0.1/",
        "https://172.16.5.4/",
        "https://192.168.1.1/",
        "https://100.64.0.1/",  # CGNAT
        "https://0.0.0.0/",
        "https://[::1]/",
        "https://[::]/",
        "https://[fe80::1]/",
        "https://[fc00::1]/",
        "https://[2002:a9fe:a9fe::]/",  # 6to4 wrapping 169.254.169.254
        "https://[64:ff9b::a00:1]/",  # NAT64 wrapping 10.0.0.1
        "https://224.0.0.1/",
        "https://evil.example.com/",  # hostname resolving to a private IP
        "https://mixed.example.com/",
        "https://meta.example.com/",
        "https://files.example.com:8443/a",  # non-standard port
        "https://user:pw@files.example.com/a",
        "https://nope.example.com/a",
        "not a url",
    ],
)
def test_refused(url: str) -> None:
    rec = Recorder()
    with pytest.raises(FetchError):
        fetch(url, rec)
    assert rec.seen == []  # refused before any connection


def test_fetch_connects_to_validated_ip_with_host_and_sni() -> None:
    rec = Recorder()
    assert fetch("https://files.example.com/docs/a.pdf?x=1", rec) == b"hello"
    (req,) = rec.seen
    assert req.url.host == PUBLIC  # pinned: DNS can't change between check and connect
    assert req.url.raw_path == b"/docs/a.pdf?x=1"
    assert req.headers["host"] == "files.example.com"
    assert req.extensions["sni_hostname"] == "files.example.com"


def test_fetch_ipv6_host() -> None:
    rec = Recorder()
    fetch("https://v6.example.com/a", rec)
    assert rec.seen[0].url.host == PUBLIC_V6


def test_redirect_to_private_is_refused() -> None:
    rec = Recorder(
        {
            "files.example.com/a": httpx.Response(
                302, headers={"location": "https://evil.example.com/internal"}
            ),
            "files.example.com/b": httpx.Response(
                301, headers={"location": "http://files.example.com/c"}
            ),
        }
    )
    with pytest.raises(FetchError, match="private or reserved"):
        fetch("https://files.example.com/a", rec)
    assert [r.headers["host"] for r in rec.seen] == ["files.example.com"]
    with pytest.raises(FetchError, match="only https"):
        fetch("https://files.example.com/b", rec)


def test_redirect_to_public_is_followed_and_revalidated() -> None:
    rec = Recorder({"files.example.com/a": httpx.Response(302, headers={"location": "/b"})})
    assert fetch("https://files.example.com/a", rec) == b"hello"
    assert [r.url.raw_path for r in rec.seen] == [b"/a", b"/b"]


def test_redirect_loop_is_capped() -> None:
    rec = Recorder({"files.example.com/a": httpx.Response(302, headers={"location": "/a"})})
    with pytest.raises(FetchError, match="redirects"):
        fetch("https://files.example.com/a", rec)
    assert len(rec.seen) == 4


def test_byte_cap_enforced_mid_stream() -> None:
    """No Content-Length: the cap must trip while streaming, not trust a header."""

    def chunks():  # type: ignore[no-untyped-def]
        for _ in range(100):
            yield b"x" * 100

    rec = Recorder({"files.example.com/big": httpx.Response(200, content=chunks())})
    with pytest.raises(FetchError, match="larger than"):
        fetch("https://files.example.com/big", rec, max_bytes=1024)
    assert fetch("https://files.example.com/ok", rec, max_bytes=5) == b"hello"


def test_declared_length_over_cap_refused_early() -> None:
    rec = Recorder(
        {
            "files.example.com/big": httpx.Response(
                200, content=b"x" * 10, headers={"content-length": "10"}
            )
        }
    )
    with pytest.raises(FetchError, match="larger than"):
        fetch("https://files.example.com/big", rec, max_bytes=5)


def test_http_error_status() -> None:
    rec = Recorder({"files.example.com/x": httpx.Response(404)})
    with pytest.raises(FetchError, match="HTTP 404"):
        fetch("https://files.example.com/x", rec)


@pytest.mark.parametrize("ip", [PUBLIC, PUBLIC_V6, "8.8.8.8"])
def test_public_addresses_pass(ip: str) -> None:
    assert str(check_address(ip)) == ip
