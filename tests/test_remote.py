"""Hosted MCP server: bearer auth, per-user vaults and cloud tool behaviour, over real HTTP."""

from __future__ import annotations

import asyncio
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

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
from reporecall.remote import SupabaseTokenVerifier, create_remote_app, hash_token
from reporecall.storage.paths import NotFoundError, VaultError
from reporecall.storage.supabase import SupabaseStorageBackend
from tests.supabase_fake import FakeSupabaseGateway

ALICE = "11111111-1111-4111-8111-111111111111"
BOB = "22222222-2222-4222-8222-222222222222"
ALICE_TOKEN = "rr_" + "a" * 40
BOB_TOKEN = "rr_" + "b" * 40


def _fake_fetch(ref: RepoRef, sha: str, path: str) -> str:
    if path != "app/main.py":
        raise SourceNotFoundError(f"{path} not found")
    return "line one\nline two\nline three\n"


@pytest.fixture
def gateway() -> FakeSupabaseGateway:
    gw = FakeSupabaseGateway()
    for user, token in ((ALICE, ALICE_TOKEN), (BOB, BOB_TOKEN)):
        gw.insert("mcp_tokens", {"user_id": user, "token_hash": hash_token(token), "label": "t"})
    return gw


@pytest.fixture
def server_url(gateway: FakeSupabaseGateway) -> Iterator[str]:
    app = create_remote_app(gateway, public_url="https://mcp.example", fetch=_fake_fetch)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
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


def test_each_token_writes_only_to_its_owner(server_url: str, gateway: FakeSupabaseGateway) -> None:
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


def test_cloud_tool_restrictions(server_url: str, gateway: FakeSupabaseGateway) -> None:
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

    SupabaseStorageBackend(gateway, ALICE).save_manifest("demo", _manifest())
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


def test_verifier_ignores_malformed_tokens(gateway: FakeSupabaseGateway) -> None:
    verifier = SupabaseTokenVerifier(gateway)
    gateway.calls.clear()
    for token in ("", "abc", "rr_short", "rr_" + "x" * 200, "xx_" + "a" * 40):
        assert asyncio.run(verifier.verify_token(token)) is None
    assert gateway.calls == []  # rejected before touching the database
    found = asyncio.run(verifier.verify_token(ALICE_TOKEN))
    assert found is not None and found.subject == ALICE and found.token != ALICE_TOKEN


def test_ephemeral_ingest_keeps_no_clone(repo_ref: RepoRef, tmp_path: Path) -> None:
    storage = SupabaseStorageBackend(FakeSupabaseGateway(), ALICE)
    first = vault.ingest_ref_ephemeral(storage, repo_ref)
    assert first.mode == "full" and storage.get_manifest("sample-app") is not None
    again = vault.ingest_ref_ephemeral(storage, repo_ref)
    assert again.mode == "unchanged"
    assert not list(tmp_path.glob("**/.clones"))


def test_remote_code_slice_guards() -> None:
    storage = SupabaseStorageBackend(FakeSupabaseGateway(), ALICE)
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
    storage = SupabaseStorageBackend(FakeSupabaseGateway(), ALICE)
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
