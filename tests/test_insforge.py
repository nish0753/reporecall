"""CloudStorageBackend through the real tool logic, and the InsForge HTTP gateway."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from reporecall import vault
from reporecall.harness.cloner import RepoRef
from reporecall.storage.cloud import CloudStorageBackend
from reporecall.storage.gateway import GatewayError, HttpInsForgeGateway
from reporecall.web.parsing import parse_cross_questions
from tests.gateway_fake import FakeGateway
from tests.helpers import make_png

USER = "11111111-1111-4111-8111-111111111111"
URL = "https://demo.ap-southeast.insforge.app"
KEY = "ik_admin_secret_value"


def test_tool_chain_on_cloud_storage(tmp_path: Path, repo_ref: RepoRef) -> None:
    gateway = FakeGateway()
    storage = CloudStorageBackend(gateway, USER)
    clones = tmp_path / "clones"

    result = vault.ingest_ref(storage, clones, repo_ref)
    manifest = storage.get_manifest(result.folder)
    assert manifest is not None and len(manifest["last_commit_sha"]) == 40
    assert gateway.tables["folders"][0]["last_commit_sha"] == manifest["last_commit_sha"]

    vault.save_document(storage, "projects", "sample-app", "00_cheatsheet.md", "# Cheat\n")
    vault.save_document(storage, "notes", "", "2026-12-07_caching.md", "# Caching\n")
    vault.save_revision_note(storage, "projects", "sample-app", "s#1", "Why?", "Because.")
    vault.save_revision_note(storage, "projects", "sample-app", "", "And?", "Then.")
    storage.save_binary("projects", "sample-app", "diagrams/hld.png", make_png())

    listing = vault.read_vault(storage, "projects", "sample-app")
    for name in ("manifest.json", "00_cheatsheet.md", "04_cross_questions.md", "diagrams/hld.png"):
        assert f"- {name}" in listing
    assert "- 2026-12-07_caching.md" in vault.read_vault(storage)

    qa = vault.read_vault(storage, "projects", "sample-app", "04_cross_questions.md")
    entries = parse_cross_questions(qa)
    assert [(e.step_ref, e.question, e.answer) for e in entries] == [
        ("s#1", "Why?", "Because."),
        ("General", "And?", "Then."),
    ]
    assert len(gateway.tables["revision_notes"]) == 2

    # A re-ingest at the same commit reads the manifest back from the folder row.
    again = vault.ingest_ref(storage, clones, repo_ref)
    assert again.folder == "sample-app"
    assert len(gateway.tables["folders"]) == 2  # sample-app + notes


# ---------------------------------------------------------------- HTTP gateway


def _gateway(handler: httpx.MockTransport) -> HttpInsForgeGateway:
    return HttpInsForgeGateway(URL, KEY, transport=handler)


def test_table_requests() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == "GET":
            return httpx.Response(200, json=[{"id": "f1", "name": ""}])
        if request.method == "DELETE":
            return httpx.Response(200, json=[{"id": "gone"}])
        if request.method == "PATCH":
            return httpx.Response(204)
        return httpx.Response(201, json=json.loads(request.content))

    gw = _gateway(httpx.MockTransport(handle))
    rows = gw.select("folders", {"user_id": USER, "space": "notes", "name": ""}, order="name.asc")
    assert rows == [{"id": "f1", "name": ""}]
    gw.upsert(
        "documents", {"user_id": USER, "filename": "a b.md"}, on_conflict="folder_id,filename"
    )
    assert gw.insert("revision_notes", {"user_id": USER}) == {"user_id": USER}
    gw.update("mcp_tokens", {"id": "t1"}, {"last_used_at": "now"})
    assert gw.delete("oauth_codes", {"code_hash": "c"}) == [{"id": "gone"}]

    get, upsert, insert, patch, delete = seen
    assert get.url.path == "/api/database/records/folders"
    assert dict(get.url.params) == {
        "select": "*",
        "user_id": f"eq.{USER}",
        "space": "eq.notes",
        "name": "eq.",
        "order": "name.asc",
        "limit": "1000",
        "offset": "0",
    }
    assert get.headers["authorization"] == f"Bearer {KEY}"
    assert upsert.url.params["on_conflict"] == "folder_id,filename"
    assert "resolution=merge-duplicates" in upsert.headers["prefer"]
    assert json.loads(upsert.content) == [{"user_id": USER, "filename": "a b.md"}]  # arrays
    assert json.loads(insert.content) == [{"user_id": USER}]
    assert patch.method == "PATCH" and patch.url.params["id"] == "eq.t1"
    assert delete.url.params["code_hash"] == "eq.c"
    assert "return=representation" in delete.headers["prefer"]


def test_select_pages_past_the_limit() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params["offset"])
        size = 1000 if offset == 0 else 3
        return httpx.Response(200, json=[{"n": offset + i} for i in range(size)])

    rows = _gateway(httpx.MockTransport(handle)).select("documents", {"user_id": USER})
    assert len(rows) == 1003 and rows[-1] == {"n": 1002}


def test_storage_requests() -> None:
    prefix = f"{USER}/projects/demo"
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "cdn.example":
            assert "authorization" not in request.headers  # the admin key stays home
            return httpx.Response(200, content=b"png")
        path = request.url.path
        if path.endswith("/objects") and request.method == "GET":
            assert request.url.params["prefix"] == f"{prefix}/"
            keys = [f"{prefix}/diagrams/hld.png", f"{prefix}/notes.txt"]
            return httpx.Response(
                200, json={"data": [{"key": k, "size": 100 + i} for i, k in enumerate(keys)]}
            )
        if request.method == "GET":
            if path.endswith("missing.png"):
                return httpx.Response(404, json={"error": "STORAGE_NOT_FOUND"})
            return httpx.Response(302, headers={"location": "https://cdn.example/x?sig=1"})
        return httpx.Response(200, json={"key": "ok"})

    gw = _gateway(httpx.MockTransport(handle))
    assert gw.list_objects(prefix) == ["diagrams/hld.png", "notes.txt"]
    assert gw.usage(prefix) == 201
    gw.upload(f"{USER}/notes/_/a b.png", b"png", "image/png")
    upload = seen[-1]
    assert upload.method == "PUT"
    assert upload.url.raw_path.decode() == (
        f"/api/storage/buckets/vault-assets/objects/{USER}/notes/_/a%20b.png"
    )
    assert b'name="file"' in upload.content and b"png" in upload.content
    assert gw.download(f"{USER}/x/y/ok.png") == b"png"
    assert gw.download(f"{USER}/x/y/missing.png") is None
    # object_url stops at the 302 and never fetches the CDN.
    cdn_hits = sum(r.url.host == "cdn.example" for r in seen)
    assert gw.object_url(f"{USER}/x/y/ok.png") == "https://cdn.example/x?sig=1"
    assert gw.object_url(f"{USER}/x/y/missing.png") is None
    assert sum(r.url.host == "cdn.example" for r in seen) == cdn_hits


def test_errors_never_leak_the_api_key() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text=f"bad key {KEY}")

    gw = _gateway(httpx.MockTransport(handle))
    with pytest.raises(GatewayError) as err:
        gw.select("folders", {"user_id": USER})
    assert KEY not in str(err.value) and "401" in str(err.value)

    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url} with {KEY}")

    with pytest.raises(GatewayError) as err:
        _gateway(httpx.MockTransport(boom)).select("folders", {"user_id": USER})
    assert KEY not in str(err.value)

    with pytest.raises(GatewayError, match="unfiltered"):
        gw.update("folders", {}, {"x": 1})
    with pytest.raises(GatewayError, match="unfiltered"):
        gw.delete("folders", {})
    with pytest.raises(GatewayError, match="required"):
        HttpInsForgeGateway("", "")
