"""Phase 6: text formats in save_document, attachments and download links."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from reporecall import attachments, vault
from reporecall.harness.fetch_url import FetchedFile, FetchError
from reporecall.mcp_server import build_mode_server, local_mode
from reporecall.storage.base import StorageBackend
from reporecall.storage.cloud import CloudStorageBackend
from reporecall.storage.local import LocalStorageBackend
from reporecall.storage.paths import InvalidPathError, NotFoundError
from tests.gateway_fake import FakeGateway

USER = "11111111-1111-4111-8111-111111111111"
PAGE = "<!DOCTYPE html><html><body><script>alert(1)</script></body></html>"


@pytest.fixture(params=["local", "cloud"])
def backend(request: pytest.FixtureRequest, tmp_path: Path) -> StorageBackend:
    if request.param == "local":
        return LocalStorageBackend(root=tmp_path / "vault")
    return CloudStorageBackend(FakeGateway(), USER)


# -- Unit 1: save_document text formats ----------------------------------------


@pytest.mark.parametrize("filename", ["page.html", "data.csv", "raw.txt", "cfg.json", "a.md"])
def test_save_document_accepts_text_suffixes(backend: StorageBackend, filename: str) -> None:
    out = vault.save_document(backend, "handbooks", "web", filename, PAGE)
    assert out.startswith(f"Saved handbooks/web/{filename}")
    assert backend.read_file("handbooks", "web", filename) == PAGE


@pytest.mark.parametrize("filename", ["pic.png", "doc.pdf", "run.sh", "page.htm", "noext"])
def test_save_document_rejects_other_suffixes(backend: StorageBackend, filename: str) -> None:
    with pytest.raises(InvalidPathError, match="save_document writes text files"):
        vault.save_document(backend, "handbooks", "web", filename, "x")


def test_save_document_rejects_oversize(backend: StorageBackend) -> None:
    big = "x" * (vault.MAX_DOCUMENT_BYTES + 1)
    with pytest.raises(InvalidPathError, match="at most 2,097,152 bytes"):
        vault.save_document(backend, "handbooks", "web", "big.html", big)
    assert backend.list_files("handbooks", "web") == []
    # Exactly at the cap is fine.
    vault.save_document(backend, "handbooks", "web", "max.txt", "x" * vault.MAX_DOCUMENT_BYTES)


def test_save_document_cannot_overwrite_manifest(backend: StorageBackend) -> None:
    with pytest.raises(InvalidPathError, match="ingest_repo only"):
        vault.save_document(backend, "projects", "demo", "manifest.json", "{}")


@pytest.mark.parametrize("filename", ["2026-12-08_demo.html", "2026-12-08_data.csv"])
def test_note_filename_accepts_text_suffixes(backend: StorageBackend, filename: str) -> None:
    vault.save_document(backend, "notes", "", filename, PAGE)
    assert backend.list_files("notes", "") == [filename]


@pytest.mark.parametrize("filename", ["2026-12-08_pic.png", "2026-12-08_demo.htm"])
def test_note_filename_rejects_non_text(backend: StorageBackend, filename: str) -> None:
    with pytest.raises(InvalidPathError):
        vault.save_document(backend, "notes", "", filename, "x")


def test_read_vault_keeps_html_out_of_context(backend: StorageBackend) -> None:
    vault.save_document(backend, "handbooks", "web", "page.html", PAGE)
    vault.save_document(backend, "handbooks", "web", "data.csv", "a,b\n1,2\n")
    out = vault.read_vault(backend, "handbooks", "web", "page.html")
    assert "isn't returned as text" in out
    assert "<script>" not in out
    assert vault.read_vault(backend, "handbooks", "web", "data.csv") == "a,b\n1,2\n"


# -- Unit 5: attach_file_from_url -------------------------------------------------


class FakeFetch:
    def __init__(self, data: bytes = b"%PDF-1.7 fake", content_type: str = "application/pdf"):
        self.data = data
        self.content_type = content_type
        self.calls: list[tuple[str, int]] = []

    def __call__(self, url: str, max_bytes: int) -> FetchedFile:
        self.calls.append((url, max_bytes))
        if len(self.data) > max_bytes:
            raise FetchError(f"The file is larger than the {max_bytes / 1048576:.1f} MiB limit.")
        return FetchedFile(self.data, self.content_type, url)


def test_attach_saves_under_attachments(backend: StorageBackend) -> None:
    fetch = FakeFetch()
    out = attachments.attach_file_from_url(
        backend, "projects", "demo", "paper.pdf", "https://x.example/p.pdf", fetch=fetch
    )
    assert "Attached projects/demo/attachments/paper.pdf (13 bytes" in out
    assert "[paper.pdf](attachments/paper.pdf)" in out
    assert backend.read_binary("projects", "demo", "attachments/paper.pdf") == fetch.data
    assert "attachments/paper.pdf" in backend.list_files("projects", "demo")
    assert fetch.calls == [("https://x.example/p.pdf", attachments.MAX_ATTACHMENT_BYTES)]


def test_attach_to_notes_is_flat_and_dated(backend: StorageBackend) -> None:
    attachments.attach_file_from_url(
        backend, "notes", "", "2026-12-08_talk.mp3", "https://x.example/a", fetch=FakeFetch()
    )
    assert backend.list_files("notes", "") == ["2026-12-08_talk.mp3"]
    with pytest.raises(InvalidPathError, match="YYYY-MM-DD"):
        attachments.attach_file_from_url(
            backend, "notes", "", "talk.mp3", "https://x.example/a", fetch=FakeFetch()
        )


@pytest.mark.parametrize(
    "filename",
    ["tool.exe", "a.zip", "run.sh", "PAPER.PDF", "dir/a.pdf", "../a.pdf", ".hidden.pdf", "noext"],
)
def test_attach_rejects_bad_names(backend: StorageBackend, filename: str) -> None:
    fetch = FakeFetch()
    with pytest.raises(InvalidPathError):
        attachments.attach_file_from_url(
            backend, "projects", "demo", filename, "https://x.example/a", fetch=fetch
        )
    assert fetch.calls == []  # validated before any download


def test_attach_quota(tmp_path: Path) -> None:
    gw = FakeGateway()
    storage = CloudStorageBackend(gw, USER)
    storage.save_binary("projects", "demo", "diagrams/hld.png", b"x" * 900)
    fetch = FakeFetch(b"y" * 50)
    out = attachments.attach_file_from_url(
        storage, "projects", "demo", "a.pdf", "https://x.example/a", fetch=fetch, quota_bytes=1000
    )
    assert fetch.calls[0][1] == 100  # the cap shrinks to the headroom
    assert "left" in out
    # Another user's files don't count.
    CloudStorageBackend(gw, "22222222-2222-4222-8222-222222222222").save_binary(
        "projects", "x", "big.png", b"z" * 5000
    )
    with pytest.raises(FetchError, match="Only 0.0 MiB of the vault"):
        attachments.attach_file_from_url(
            storage,
            "projects",
            "demo",
            "b.pdf",
            "https://x.example/b",
            fetch=FakeFetch(b"y" * 60),
            quota_bytes=1000,
        )
    storage.save_binary("projects", "demo", "diagrams/lld.png", b"x" * 50)
    with pytest.raises(InvalidPathError, match="storage is full"):
        attachments.attach_file_from_url(
            storage,
            "projects",
            "demo",
            "c.pdf",
            "https://x.example/c",
            fetch=FakeFetch(),
            quota_bytes=1000,
        )


def test_attach_tool_through_mcp(storage: LocalStorageBackend, clones_root: Path) -> None:
    fetch = FakeFetch(b"<svg/>", "image/svg+xml")
    mode = replace(local_mode(storage, clones_root), fetch_file=fetch)
    server = build_mode_server(mode)
    args = {"space": "handbooks", "folder": "web", "filename": "logo.svg", "url": "https://x/l"}
    out = asyncio.run(server.call_tool("attach_file_from_url", args))
    assert "Attached handbooks/web/attachments/logo.svg" in "".join(c.text for c in out.content)
    with pytest.raises(ToolError, match="must end in"):
        asyncio.run(server.call_tool("attach_file_from_url", {**args, "filename": "x.exe"}))


# -- Unit 6: get_download_url -----------------------------------------------------


def test_download_url_returns_signed_location() -> None:
    gw = FakeGateway()
    storage = CloudStorageBackend(gw, USER)
    storage.save_binary("projects", "demo", "attachments/paper.pdf", b"%PDF")
    out = attachments.get_download_url(storage, "projects", "demo", "attachments/paper.pdf")
    assert "valid for about 1 hour" in out
    assert f"https://cdn.fake/{USER}/projects/demo/attachments/paper.pdf?" in out


def test_download_url_for_cloud_text_document_points_at_viewer() -> None:
    storage = CloudStorageBackend(FakeGateway(), USER)
    vault.save_document(storage, "notes", "", "2026-12-08_demo-page.html", PAGE)
    out = attachments.get_download_url(
        storage, "notes", "", "2026-12-08_demo-page.html", viewer_url="https://rr.example/"
    )
    assert "https://rr.example/#/notes/_/2026-12-08_demo-page.html" in out
    assert "no direct download link" in out


def test_download_url_local_is_file_uri(storage: LocalStorageBackend) -> None:
    storage.save_binary("projects", "demo", "diagrams/hld.png", b"png")
    out = attachments.get_download_url(storage, "projects", "demo", "diagrams/hld.png")
    assert "file://" in out and out.rstrip().endswith("/projects/demo/diagrams/hld.png")


def test_download_url_missing(backend: StorageBackend) -> None:
    with pytest.raises(NotFoundError):
        attachments.get_download_url(backend, "projects", "demo", "attachments/nope.pdf")
