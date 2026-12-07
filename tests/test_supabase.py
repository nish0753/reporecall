"""SupabaseStorageBackend through the real tool logic, and the HTTP gateway's requests."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from reporecall import vault
from reporecall.harness.cloner import RepoRef
from reporecall.storage.supabase import SupabaseStorageBackend
from reporecall.storage.supabase_gateway import HttpSupabaseGateway, SupabaseError
from reporecall.web.parsing import parse_cross_questions
from tests.helpers import make_png
from tests.supabase_fake import FakeSupabaseGateway

USER = "11111111-1111-4111-8111-111111111111"
URL = "https://example.supabase.co"
KEY = "service-role-secret"


def test_tool_chain_on_supabase(tmp_path: Path, repo_ref: RepoRef) -> None:
    gateway = FakeSupabaseGateway()
    storage = SupabaseStorageBackend(gateway, USER)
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


def _gateway(handler: httpx.MockTransport) -> HttpSupabaseGateway:
    return HttpSupabaseGateway(URL, KEY, transport=handler)


def test_select_and_upsert_requests() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == "GET":
            return httpx.Response(200, json=[{"id": "f1", "name": ""}])
        return httpx.Response(201, json=[json.loads(request.content)])

    gw = _gateway(httpx.MockTransport(handle))
    rows = gw.select("folders", {"user_id": USER, "space": "notes", "name": ""}, order="name.asc")
    assert rows == [{"id": "f1", "name": ""}]
    gw.upsert(
        "documents", {"user_id": USER, "filename": "a b.md"}, on_conflict="folder_id,filename"
    )

    get, post = seen
    assert get.url.path == "/rest/v1/folders"
    assert dict(get.url.params) == {
        "select": "*",
        "user_id": f"eq.{USER}",
        "space": "eq.notes",
        "name": "eq.",
        "order": "name.asc",
    }
    assert get.headers["apikey"] == KEY and get.headers["authorization"] == f"Bearer {KEY}"
    assert post.url.params["on_conflict"] == "folder_id,filename"
    assert "resolution=merge-duplicates" in post.headers["prefer"]


def test_storage_requests() -> None:
    listing = {
        f"{USER}/projects/demo": [
            {"name": "diagrams", "id": None},
            {"name": "notes.txt", "id": "x"},
        ],
        f"{USER}/projects/demo/diagrams": [{"name": "hld.png", "id": "y"}],
    }
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.startswith("/storage/v1/object/list/"):
            return httpx.Response(200, json=listing[json.loads(request.content)["prefix"]])
        if request.method == "GET":
            if request.url.path.endswith("missing.png"):
                return httpx.Response(
                    400, json={"error": "not_found", "message": "Object not found"}
                )
            return httpx.Response(200, content=b"png")
        return httpx.Response(200, json={"Key": "ok"})

    gw = _gateway(httpx.MockTransport(handle))
    assert gw.list_objects(f"{USER}/projects/demo") == ["diagrams/hld.png", "notes.txt"]
    gw.upload(f"{USER}/notes/_/a b.png", b"png", "image/png")
    upload = seen[-1]
    assert (
        upload.url.raw_path.decode() == f"/storage/v1/object/vault-assets/{USER}/notes/_/a%20b.png"
    )
    assert upload.headers["x-upsert"] == "true"
    assert gw.download(f"{USER}/x/y/ok.png") == b"png"
    assert gw.download(f"{USER}/x/y/missing.png") is None


def test_errors_never_leak_the_service_key() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text=f"bad key {KEY}")

    gw = _gateway(httpx.MockTransport(handle))
    with pytest.raises(SupabaseError) as err:
        gw.select("folders", {"user_id": USER})
    assert KEY not in str(err.value) and "401" in str(err.value)

    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url} with {KEY}")

    with pytest.raises(SupabaseError) as err:
        _gateway(httpx.MockTransport(boom)).select("folders", {"user_id": USER})
    assert KEY not in str(err.value)

    with pytest.raises(SupabaseError, match="unfiltered"):
        gw.update("folders", {}, {"x": 1})
    with pytest.raises(SupabaseError, match="required"):
        HttpSupabaseGateway("", "")
