"""Hosted MCP server: OAuth and bearer auth, per-user vaults and cloud tools, over real HTTP."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import secrets
import socket
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import httpx2
import pytest
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from reporecall import knowledge, vault
from reporecall.harness.cloner import RepoRef
from reporecall.harness.github_raw import SourceNotFoundError, make_fetcher, raw_url
from reporecall.harness.models import Manifest, ManifestStats
from reporecall.harness.resume import ResumeError
from reporecall.oauth import (
    IdentityError,
    LoginRequestSigner,
    RepoRecallOAuthProvider,
    SignUpResult,
    hash_token,
)
from reporecall.remote import create_remote_app
from reporecall.storage.cloud import CloudStorageBackend
from reporecall.storage.paths import NotFoundError, VaultError
from tests.gateway_fake import FakeGateway

ALICE = "11111111-1111-4111-8111-111111111111"
BOB = "22222222-2222-4222-8222-222222222222"
ALICE_TOKEN = "rr_" + "a" * 40
BOB_TOKEN = "rr_" + "b" * 40


def _fake_fetch(ref: RepoRef, sha: str, path: str) -> str:
    if path != "app/main.py":
        raise SourceNotFoundError(f"{path} not found")
    return "line one\nline two\nline three\n"


@pytest.fixture
def gateway() -> FakeGateway:
    gw = FakeGateway()
    for user, token in ((ALICE, ALICE_TOKEN), (BOB, BOB_TOKEN)):
        gw.insert("mcp_tokens", {"user_id": user, "token_hash": hash_token(token), "label": "t"})
    return gw


CAROL = "33333333-3333-4333-8333-333333333333"
REDIRECT = "https://chat.example/oauth/callback"


class FakeIdentity:
    """alice@x / pw-alice signs in; new@x signs up and verifies with code 123456."""

    def sign_in(self, email: str, password: str) -> str:
        if (email, password) == ("alice@x", "pw-alice"):
            return ALICE
        raise IdentityError("Invalid email or password.")

    def sign_up(self, email: str, password: str) -> SignUpResult:
        if email == "alice@x":
            raise IdentityError("User already exists.")
        return SignUpResult(None, True)

    def verify_email(self, email: str, code: str) -> str:
        if (email, code) == ("new@x", "123456"):
            return CAROL
        raise IdentityError("Invalid or expired code.")


@pytest.fixture
def server_url(gateway: FakeGateway) -> Iterator[str]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    app = create_remote_app(
        gateway,
        FakeIdentity(),
        public_url=f"http://127.0.0.1:{port}",
        login_secret=b"test-secret",
        fetch=_fake_fetch,
    )
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


async def _call(base: str, token: str, tool: str, args: dict[str, Any]) -> tuple[bool, str]:
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=30)
    async with http, Client(streamable_http_client(f"{base}/mcp", http_client=http)) as client:
        result = await client.call_tool(tool, args)
    text = "\n".join(getattr(c, "text", "") for c in result.content)
    return bool(result.is_error), text


def call(base: str, token: str, tool: str, **args: Any) -> tuple[bool, str]:
    return asyncio.run(_call(base, token, tool, args))


def test_rejects_missing_and_unknown_tokens(server_url: str) -> None:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {"Accept": "application/json, text/event-stream"}
    for auth in (None, "Bearer nope", "Bearer rr_" + "z" * 40, f"Basic {ALICE_TOKEN}"):
        h = dict(headers, **({"Authorization": auth} if auth else {}))
        response = httpx.post(f"{server_url}/mcp", json=body, headers=h)
        assert response.status_code == 401, auth
        assert ALICE_TOKEN not in response.text
    assert httpx.get(f"{server_url}/healthz").json() == {"ok": True}


def test_each_token_writes_only_to_its_owner(server_url: str, gateway: FakeGateway) -> None:
    ok = call(
        server_url,
        ALICE_TOKEN,
        "save_document",
        space="notes",
        folder="",
        filename="2026-12-07_alice.md",
        content="# Alice\n",
    )
    assert not ok[0], ok
    call(
        server_url,
        BOB_TOKEN,
        "save_document",
        space="notes",
        folder="",
        filename="2026-12-07_bob.md",
        content="# Bob\n",
    )

    _, alice_view = call(server_url, ALICE_TOKEN, "read_vault", space="notes")
    _, bob_view = call(server_url, BOB_TOKEN, "read_vault", space="notes")
    assert "2026-12-07_alice.md" in alice_view and "bob" not in alice_view
    assert "2026-12-07_bob.md" in bob_view and "alice" not in bob_view
    owners = {d["filename"]: d["user_id"] for d in gateway.tables["documents"]}
    assert owners == {"2026-12-07_alice.md": ALICE, "2026-12-07_bob.md": BOB}
    assert all(t["last_used_at"] for t in gateway.tables["mcp_tokens"])


def test_cloud_tool_restrictions(server_url: str, gateway: FakeGateway) -> None:
    is_error, text = call(
        server_url,
        ALICE_TOKEN,
        "ingest_resume",
        name="alice",
        resume_text_or_pdf_path="/tmp/cv.pdf",
    )
    assert is_error and "resume text" in text

    is_error, text = call(
        server_url,
        ALICE_TOKEN,
        "ingest_resume",
        name="alice",
        resume_text_or_pdf_path="Alice - Engineer",
    )
    assert not is_error and "Consent (mandatory)" in text

    CloudStorageBackend(gateway, ALICE).save_manifest("demo", _manifest())
    is_error, text = call(
        server_url,
        ALICE_TOKEN,
        "get_code_slice",
        repo="demo",
        file_path="app/main.py",
        start_line=2,
        end_line=3,
    )
    assert not is_error and "2 | line two" in text and "3 | line three" in text
    is_error, text = call(
        server_url,
        BOB_TOKEN,
        "get_code_slice",
        repo="demo",
        file_path="app/main.py",
        start_line=1,
        end_line=1,
    )
    assert is_error and "ingest_repo" in text  # Bob has no such project


# ---------------------------------------------------------------- unit level


def _manifest() -> dict[str, Any]:
    return Manifest(
        repo="demo",
        repo_url="https://github.com/o/demo",
        branch="main",
        last_commit_sha="c" * 40,
        updated_at="2026-12-07T10:00:00Z",
        stats=ManifestStats(
            files_parsed=1, files_skipped=0, symbols=0, entry_points=0, call_edges=0
        ),
    ).model_dump(mode="json")


def _provider(gateway: FakeGateway) -> RepoRecallOAuthProvider:
    return RepoRecallOAuthProvider(
        gateway, public_url="https://mcp.example", signer=LoginRequestSigner(b"k")
    )


def test_provider_ignores_malformed_and_expired_tokens(gateway: FakeGateway) -> None:
    provider = _provider(gateway)
    gateway.calls.clear()
    for token in ("", "abc", "rr_short", "rr_" + "x" * 200, "xx_" + "a" * 40):
        assert asyncio.run(provider.load_access_token(token)) is None
    assert gateway.calls == []  # rejected before touching the database
    found = asyncio.run(provider.load_access_token(ALICE_TOKEN))
    assert found is not None and found.subject == ALICE and found.token != ALICE_TOKEN

    stale = "rr_" + "s" * 40
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    gateway.insert("oauth_clients", {"client_id": "c1", "client_info": {}})
    gateway.insert(
        "mcp_tokens",
        {
            "user_id": ALICE,
            "token_hash": hash_token(stale),
            "label": "x",
            "kind": "access",
            "client_id": "c1",
            "expires_at": past,
        },
    )
    assert asyncio.run(provider.load_access_token(stale)) is None


def test_login_requests_are_signed_and_expire() -> None:
    signer = LoginRequestSigner(b"k")
    blob = signer.dumps({"client_id": "c1"})
    assert signer.loads(blob)["client_id"] == "c1"
    body, _, mac = blob.partition(".")
    forged = base64.urlsafe_b64encode(b'{"client_id": "evil", "exp": 9999999999}').decode()
    assert signer.loads(f"{forged}.{mac}") is None
    assert LoginRequestSigner(b"other").loads(blob) is None
    assert signer.loads("garbage") is None


# ---------------------------------------------------------------- OAuth over HTTP


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).decode().rstrip("=")


def _register(base: str) -> dict[str, Any]:
    response = httpx.post(
        f"{base}/register",
        json={
            "redirect_uris": [REDIRECT],
            "client_name": "Chat Example",
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        },
    )
    assert response.status_code == 201, response.text
    client: dict[str, Any] = response.json()
    return client


def _authorize(base: str, client_id: str, challenge: str) -> str:
    response = httpx.get(
        f"{base}/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": REDIRECT,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "st-1",
            "resource": f"{base}/mcp",
        },
    )
    assert response.status_code == 302, response.text
    location = response.headers["location"]
    assert location.startswith(f"{base}/login?req=")
    return parse_qs(urlparse(location).query)["req"][0]


def _code_from(response: httpx.Response) -> str:
    assert response.status_code == 302, response.text
    target = urlparse(response.headers["location"])
    assert f"{target.scheme}://{target.netloc}{target.path}" == REDIRECT
    query = parse_qs(target.query)
    assert query["state"] == ["st-1"]
    return query["code"][0]


def _token(base: str, data: dict[str, str]) -> httpx.Response:
    return httpx.post(f"{base}/token", data=data)


def test_discovery_metadata(server_url: str) -> None:
    unauth = httpx.post(f"{server_url}/mcp", json={})
    assert unauth.status_code == 401
    assert "resource_metadata=" in unauth.headers["www-authenticate"]
    resource = httpx.get(f"{server_url}/.well-known/oauth-protected-resource/mcp").json()
    assert resource["resource"] == f"{server_url}/mcp"
    assert resource["authorization_servers"] == [f"{server_url}/"] or resource[
        "authorization_servers"
    ] == [server_url]
    meta = httpx.get(f"{server_url}/.well-known/oauth-authorization-server").json()
    assert meta["registration_endpoint"] == f"{server_url}/register"
    assert "S256" in meta["code_challenge_methods_supported"]


def test_oauth_sign_in_flow(server_url: str, gateway: FakeGateway) -> None:
    client = _register(server_url)
    verifier, challenge = _pkce()
    req = _authorize(server_url, client["client_id"], challenge)

    page = httpx.get(f"{server_url}/login", params={"req": req})
    assert page.status_code == 200 and "Chat Example" in page.text and "chat.example" in page.text
    assert page.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]

    bad = httpx.post(
        f"{server_url}/login",
        data={"req": req, "action": "signin", "email": "alice@x", "password": "nope"},
    )
    assert bad.status_code == 400 and "Invalid email or password" in bad.text

    ok = httpx.post(
        f"{server_url}/login",
        data={"req": req, "action": "signin", "email": "alice@x", "password": "pw-alice"},
    )
    code = _code_from(ok)
    stored = gateway.tables["oauth_codes"][0]
    assert stored["user_id"] == ALICE and code not in str(stored)  # only the hash is kept

    exchange = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
        "client_id": client["client_id"],
        "code_verifier": verifier,
    }
    wrong = _token(server_url, dict(exchange, code_verifier="x" * 50))
    assert wrong.status_code == 400
    tokens = _token(server_url, exchange).json()
    assert tokens["token_type"].lower() == "bearer" and tokens["expires_in"] == 3600
    assert _token(server_url, exchange).status_code == 400  # codes are single-use
    assert gateway.tables["oauth_codes"] == []

    is_error, text = call(server_url, tokens["access_token"], "read_vault", space="notes")
    assert not is_error, text
    rows = {t["kind"]: t for t in gateway.tables["mcp_tokens"] if t.get("client_id")}
    assert rows["access"]["user_id"] == ALICE and rows["access"]["label"] == "Chat Example"
    assert tokens["access_token"] not in str(gateway.tables["mcp_tokens"])

    # The refresh token is not an access token.
    assert call_status(server_url, tokens["refresh_token"]) == 401

    refresh = {
        "grant_type": "refresh_token",
        "refresh_token": tokens["refresh_token"],
        "client_id": client["client_id"],
    }
    rotated = _token(server_url, refresh).json()
    assert rotated["refresh_token"] != tokens["refresh_token"]
    assert _token(server_url, refresh).status_code == 400  # rotation: old one is gone

    revoked = httpx.post(
        f"{server_url}/revoke",
        # The SDK's revocation form requires the field even for public clients.
        data={
            "token": rotated["access_token"],
            "client_id": client["client_id"],
            "client_secret": "",
        },
    )
    assert revoked.status_code == 200, revoked.text
    assert call_status(server_url, rotated["access_token"]) == 401
    assert not [t for t in gateway.tables["mcp_tokens"] if t.get("client_id")]
    assert call_status(server_url, ALICE_TOKEN) == 200  # manual tokens are untouched


def test_oauth_sign_up_with_email_code(server_url: str, gateway: FakeGateway) -> None:
    client = _register(server_url)
    verifier, challenge = _pkce()
    req = _authorize(server_url, client["client_id"], challenge)
    signup = httpx.get(f"{server_url}/login", params={"req": req, "mode": "signup"})
    assert "Create your RepoRecall account" in signup.text

    taken = httpx.post(
        f"{server_url}/login",
        data={"req": req, "action": "signup", "email": "alice@x", "password": "secret1"},
    )
    assert taken.status_code == 400 and "already exists" in taken.text

    pending = httpx.post(
        f"{server_url}/login",
        data={"req": req, "action": "signup", "email": "new@x", "password": "secret1"},
    )
    assert pending.status_code == 200 and "6-digit code" in pending.text
    wrong = httpx.post(
        f"{server_url}/login",
        data={"req": req, "action": "verify", "email": "new@x", "code": "000000"},
    )
    assert wrong.status_code == 400 and "Invalid or expired code" in wrong.text
    done = httpx.post(
        f"{server_url}/login",
        data={"req": req, "action": "verify", "email": "new@x", "code": "123456"},
    )
    code = _code_from(done)
    tokens = _token(
        server_url,
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT,
            "client_id": client["client_id"],
            "code_verifier": verifier,
        },
    ).json()
    call(
        server_url,
        tokens["access_token"],
        "save_document",
        space="notes",
        folder="",
        filename="2026-12-07_carol.md",
        content="# Carol\n",
    )
    assert gateway.tables["documents"][0]["user_id"] == CAROL


def test_login_rejects_tampered_or_missing_requests(server_url: str) -> None:
    for params in ({}, {"req": "x.y"}):
        response = httpx.get(f"{server_url}/login", params=params)
        assert response.status_code == 400 and "expired" in response.text
    response = httpx.post(f"{server_url}/login", data={"req": "x.y", "action": "signin"})
    assert response.status_code == 400


def call_status(base: str, token: str) -> int:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {
        "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {token}",
        "MCP-Protocol-Version": "2025-06-18",
    }
    return httpx.post(f"{base}/mcp", json=body, headers=headers).status_code


def test_ephemeral_ingest_keeps_no_clone(repo_ref: RepoRef, tmp_path: Path) -> None:
    storage = CloudStorageBackend(FakeGateway(), ALICE)
    first = vault.ingest_ref_ephemeral(storage, repo_ref)
    assert first.mode == "full" and storage.get_manifest("sample-app") is not None
    again = vault.ingest_ref_ephemeral(storage, repo_ref)
    assert again.mode == "unchanged"
    assert not list(tmp_path.glob("**/.clones"))


def test_remote_code_slice_guards() -> None:
    storage = CloudStorageBackend(FakeGateway(), ALICE)
    with pytest.raises(NotFoundError, match="ingest_repo"):
        vault.get_code_slice_remote(storage, _fake_fetch, "demo", "app/main.py", 1, 1)
    storage.save_manifest("demo", _manifest())
    with pytest.raises(SourceNotFoundError):
        vault.get_code_slice_remote(storage, _fake_fetch, "demo", "missing.py", 1, 1)
    with pytest.raises(VaultError):
        vault.get_code_slice_remote(storage, _fake_fetch, "demo", "../etc/passwd", 1, 1)
    with pytest.raises(VaultError, match="At most"):
        vault.get_code_slice_remote(storage, _fake_fetch, "demo", "app/main.py", 1, 999)


def test_text_only_resume_mode() -> None:
    storage = CloudStorageBackend(FakeGateway(), ALICE)
    with pytest.raises(ResumeError, match="resume text"):
        knowledge.ingest_resume(storage, "alice", "/Users/x/cv.pdf", allow_pdf_path=False)


def test_raw_fetcher() -> None:
    ref = RepoRef("octo", "demo", "https://github.com/octo/demo.git")
    sha = "d" * 40

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("missing.py"):
            return httpx.Response(404)
        return httpx.Response(200, content=b"print('hi')\n")

    fetch = make_fetcher(httpx.Client(transport=httpx.MockTransport(handle)))
    assert raw_url(ref, sha, "src/a b.py").endswith(f"/octo/demo/{sha}/src/a%20b.py")
    assert fetch(ref, sha, "src/app.py") == "print('hi')\n"
    with pytest.raises(SourceNotFoundError):
        fetch(ref, sha, "missing.py")


def test_serves_the_viewer_with_public_config_only(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id=root></div>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    app = create_remote_app(
        FakeGateway(),
        FakeIdentity(),
        public_url="https://rr.example",
        login_secret=b"k",
        ui_dist=dist,
        ui_config={
            "supabaseUrl": "https://x.supabase.co",
            "supabasePublishableKey": "sb_publishable_x",
        },
    )
    from starlette.testclient import TestClient

    with TestClient(app) as client:
        assert "id=root" in client.get("/").text
        assert client.get("/assets/app.js").text == "console.log(1)"
        assert client.get("/api/app-config").json() == {
            "supabaseUrl": "https://x.supabase.co",
            "supabasePublishableKey": "sb_publishable_x",
            "mcpUrl": "https://rr.example/mcp",
        }
        assert client.get("/healthz").json() == {"ok": True}
        assert client.get("/health").json() == {"ok": True}
        assert client.get("/health/db").json() == {"ok": True}
        assert client.post("/mcp", json={}).status_code == 401  # still protected


def test_cloud_attach_refuses_private_urls(server_url: str, gateway: FakeGateway) -> None:
    """The hosted server uses the real SSRF-guarded fetcher: metadata IPs never connect."""
    for url in ("https://169.254.169.254/computeMetadata/v1/", "http://example.com/a.pdf"):
        is_error, text = call(
            server_url,
            ALICE_TOKEN,
            "attach_file_from_url",
            space="projects",
            folder="demo",
            filename="x.pdf",
            url=url,
        )
        assert is_error and "Refused" in text
    assert gateway.objects == {}
