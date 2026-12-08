"""CloudStorageBackend through the real tool logic, and the Supabase HTTP gateway."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from reporecall import vault
from reporecall.harness.cloner import RepoRef
from reporecall.oauth import IdentityError, SignUpResult, SupabaseIdentity
from reporecall.storage.cloud import CloudStorageBackend
from reporecall.storage.gateway import GatewayError, HttpSupabaseGateway
from reporecall.web.parsing import parse_cross_questions
from tests.gateway_fake import FakeGateway
from tests.helpers import make_png

USER = "11111111-1111-4111-8111-111111111111"
URL = "https://demo.supabase.co"
KEY = "sb_secret_admin_value"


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


def _gateway(handler: httpx.MockTransport) -> HttpSupabaseGateway:
    return HttpSupabaseGateway(URL, KEY, transport=handler)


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
    assert get.url.path == "/rest/v1/folders"
    assert dict(get.url.params) == {
        "select": "*",
        "user_id": f"eq.{USER}",
        "space": "eq.notes",
        "name": "eq.",
        "order": "name.asc",
        "limit": "1000",
        "offset": "0",
    }
    assert get.headers["apikey"] == KEY
    assert "authorization" not in get.headers  # secret keys aren't accepted as Bearer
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
        path = request.url.path
        if path == "/rest/v1/rpc/vault_objects":
            assert json.loads(request.content) == {"prefix": prefix}
            names = [f"{prefix}/diagrams/hld.png", f"{prefix}/notes.txt", f"{prefix}x/other"]
            return httpx.Response(
                200, json=[{"name": n, "size": 100 + i} for i, n in enumerate(names)]
            )
        if "missing" in path:
            return httpx.Response(400, json={"statusCode": "404", "error": "not_found"})
        if path.startswith("/storage/v1/object/sign/"):
            assert json.loads(request.content) == {"expiresIn": 3600}
            return httpx.Response(200, json={"signedURL": "/object/sign/vault-assets/k?token=t"})
        if request.method == "GET":
            return httpx.Response(200, content=b"png")
        return httpx.Response(200, json={"Key": "ok"})

    gw = _gateway(httpx.MockTransport(handle))
    assert gw.list_objects(prefix) == ["diagrams/hld.png", "notes.txt"]  # not the sibling
    assert gw.usage(prefix) == 100 + 101 + 102
    gw.upload(f"{USER}/notes/_/a b.png", b"png", "image/png")
    upload = seen[-1]
    assert upload.method == "POST"
    assert (
        upload.url.raw_path.decode() == f"/storage/v1/object/vault-assets/{USER}/notes/_/a%20b.png"
    )
    assert upload.headers["x-upsert"] == "true" and upload.headers["content-type"] == "image/png"
    assert upload.content == b"png" and upload.headers["apikey"] == KEY
    assert gw.download(f"{USER}/x/y/ok.png") == b"png"
    assert gw.download(f"{USER}/x/y/missing.png") is None
    assert gw.object_url(f"{USER}/x/y/ok.png") == (
        f"{URL}/storage/v1/object/sign/vault-assets/k?token=t"
    )
    assert gw.object_url(f"{USER}/x/y/missing.png") is None


def test_storage_errors_other_than_missing_raise() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "InvalidJWT"})

    with pytest.raises(GatewayError, match="400"):
        _gateway(httpx.MockTransport(handle)).download(f"{USER}/x/y/a.png")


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
        HttpSupabaseGateway("", "")


# ---------------------------------------------------------------- Supabase Auth identity


def _identity(handle: httpx.MockTransport) -> SupabaseIdentity:
    return SupabaseIdentity(URL, "sb_publishable_x", transport=handle)


def test_identity_requests() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        path = request.url.path
        if path == "/auth/v1/token":
            return httpx.Response(200, json={"access_token": "a", "user": {"id": USER}})
        if path == "/auth/v1/signup":
            return httpx.Response(200, json={"id": "pending", "identities": [{"id": "i"}]})
        return httpx.Response(200, json={"access_token": "a", "user": {"id": USER}})

    idn = _identity(httpx.MockTransport(handle))
    assert idn.sign_in("a@example.com", "pw") == USER
    assert idn.sign_up("a@example.com", "pw") == SignUpResult(None, True)
    assert idn.verify_email("a@example.com", "123456") == USER

    token, signup, verify = seen
    assert token.url.params["grant_type"] == "password"
    assert token.headers["apikey"] == "sb_publishable_x"
    assert json.loads(token.content) == {"email": "a@example.com", "password": "pw"}
    assert json.loads(signup.content) == {"email": "a@example.com", "password": "pw"}
    assert json.loads(verify.content) == {
        "type": "email",
        "email": "a@example.com",
        "token": "123456",
    }


def test_identity_signup_without_confirmation_and_existing_accounts() -> None:
    def signed_in(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"access_token": "a", "user": {"id": USER}})

    assert _identity(httpx.MockTransport(signed_in)).sign_up("a@x.io", "pw") == SignUpResult(
        USER, False
    )

    def existing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "fake", "identities": []})

    with pytest.raises(IdentityError, match="already exists"):
        _identity(httpx.MockTransport(existing)).sign_up("a@x.io", "pw")


def test_identity_errors_are_readable() -> None:
    def bad(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={
                "code": 400,
                "error_code": "invalid_credentials",
                "msg": "Invalid login credentials",
            },
        )

    with pytest.raises(IdentityError, match="Invalid login credentials"):
        _identity(httpx.MockTransport(bad)).sign_in("a@x.io", "nope")

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    with pytest.raises(IdentityError, match="unreachable"):
        _identity(httpx.MockTransport(down)).sign_in("a@x.io", "pw")
