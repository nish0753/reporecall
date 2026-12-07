from __future__ import annotations

from pathlib import Path

import pytest

from reporecall.storage.base import StorageBackend
from reporecall.storage.local import LocalStorageBackend
from reporecall.storage.paths import InvalidPathError, NotFoundError
from reporecall.storage.revision import RevisionNote
from reporecall.storage.supabase import SupabaseStorageBackend
from tests.supabase_fake import FakeSupabaseGateway

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"


@pytest.fixture(params=["local", "supabase"])
def backend(request: pytest.FixtureRequest, tmp_path: Path) -> StorageBackend:
    """Every StorageBackend must pass the contract tests below."""
    if request.param == "local":
        return LocalStorageBackend(root=tmp_path / "vault")
    return SupabaseStorageBackend(FakeSupabaseGateway(), USER_A)


def test_write_read_and_list(backend: StorageBackend) -> None:
    backend.write_file("projects", "demo", "02_workflows/login.md", "# Login\n")
    backend.write_file("projects", "demo", "00_cheatsheet.md", "# Cheat\n")
    assert backend.read_file("projects", "demo", "02_workflows/login.md") == "# Login\n"
    assert backend.list_folders("projects") == ["demo"]
    assert backend.list_files("projects", "demo") == ["00_cheatsheet.md", "02_workflows/login.md"]


def test_append_creates_then_appends(backend: StorageBackend) -> None:
    backend.append_file("handbooks", "dsa", "notes.md", "a")
    backend.append_file("handbooks", "dsa", "notes.md", "b")
    assert backend.read_file("handbooks", "dsa", "notes.md") == "ab"


def test_binary_and_manifest_roundtrip(backend: StorageBackend) -> None:
    backend.save_binary("projects", "demo", "diagrams/hld.png", b"\x89PNG data")
    assert backend.read_binary("projects", "demo", "diagrams/hld.png") == b"\x89PNG data"
    assert backend.get_manifest("demo") is None
    backend.save_manifest("demo", {"repo": "demo"})
    assert backend.get_manifest("demo") == {"repo": "demo"}


def test_notes_space_is_flat(backend: StorageBackend) -> None:
    backend.write_file("notes", "", "2026-01-31_hashing.md", "x")
    assert backend.list_folders("notes") == []
    assert backend.list_files("notes", "") == ["2026-01-31_hashing.md"]
    with pytest.raises(InvalidPathError):
        backend.write_file("notes", "sub", "x.md", "x")


@pytest.mark.parametrize(
    ("space", "folder", "path"),
    [
        ("secrets", "a", "x.md"),
        ("projects", "", "x.md"),
        ("projects", "..", "x.md"),
        ("projects", "a", "../b/x.md"),
        ("projects", "a", "/etc/passwd"),
        ("projects", "a", ".hidden.md"),
        ("projects", "a", "dir\\x.md"),
    ],
)
def test_invalid_coordinates_rejected(
    backend: StorageBackend, space: str, folder: str, path: str
) -> None:
    with pytest.raises(InvalidPathError):
        backend.write_file(space, folder, path, "x")


def test_missing_file_raises_not_found(backend: StorageBackend) -> None:
    with pytest.raises(NotFoundError):
        backend.read_file("projects", "demo", "nope.md")


def test_env_var_overrides_vault_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPORECALL_VAULT_DIR", str(tmp_path / "custom"))
    assert LocalStorageBackend().root == (tmp_path / "custom").resolve()


def test_writes_leave_no_temp_files(storage: LocalStorageBackend) -> None:
    storage.write_file("projects", "demo", "a.md", "x")
    assert [p.name for p in (storage.root / "projects" / "demo").iterdir()] == ["a.md"]


def test_manifest_is_listed_and_readable(backend: StorageBackend) -> None:
    backend.save_manifest("demo", {"repo_url": "https://github.com/o/demo", "files": {}})
    assert backend.list_folders("projects") == ["demo"]
    assert "manifest.json" in backend.list_files("projects", "demo")
    assert '"repo_url": "https://github.com/o/demo"' in backend.read_file(
        "projects", "demo", "manifest.json"
    )


def test_revision_notes_render_identically(backend: StorageBackend, tmp_path: Path) -> None:
    notes = [
        RevisionNote("2026-12-07T10:00:00Z", "login#Step 1", "Why JWT?", "Stateless."),
        RevisionNote("2026-12-07T10:05:00Z", "General", "Scale?", "Shard by user."),
    ]
    reference = LocalStorageBackend(root=tmp_path / "reference")
    for note in notes:
        backend.append_revision_note("projects", "demo", note)
        reference.append_revision_note("projects", "demo", note)
    expected = reference.read_file("projects", "demo", "04_cross_questions.md")
    assert backend.read_file("projects", "demo", "04_cross_questions.md") == expected
    assert expected.startswith("# Cross-Questions: demo\n\n## [2026-12-07T10:00:00Z] login#Step 1")
    assert "04_cross_questions.md" in backend.list_files("projects", "demo")


def test_supabase_users_are_isolated() -> None:
    gateway = FakeSupabaseGateway()
    alice = SupabaseStorageBackend(gateway, USER_A)
    bob = SupabaseStorageBackend(gateway, USER_B)
    alice.write_file("projects", "demo", "00_cheatsheet.md", "alice")
    alice.save_binary("projects", "demo", "diagrams/hld.png", b"png")
    alice.save_manifest("demo", {"repo_url": "u"})
    alice.append_revision_note(
        "projects", "demo", RevisionNote("2026-12-07T10:00:00Z", "r", "q", "a")
    )
    alice.write_file("notes", "", "2026-12-07_x.md", "n")

    assert bob.list_folders("projects") == []
    assert bob.list_files("projects", "demo") == []
    assert bob.list_files("notes", "") == []
    assert bob.get_manifest("demo") is None
    with pytest.raises(NotFoundError):
        bob.read_file("projects", "demo", "00_cheatsheet.md")
    with pytest.raises(NotFoundError):
        bob.read_binary("projects", "demo", "diagrams/hld.png")

    bob.write_file("projects", "demo", "00_cheatsheet.md", "bob")
    assert alice.read_file("projects", "demo", "00_cheatsheet.md") == "alice"
    assert bob.read_file("projects", "demo", "00_cheatsheet.md") == "bob"


def test_supabase_scopes_every_request_to_the_user() -> None:
    gateway = FakeSupabaseGateway()
    backend = SupabaseStorageBackend(gateway, USER_A)
    backend.write_file("projects", "demo", "a.md", "x")
    backend.append_file("projects", "demo", "a.md", "y")
    backend.save_binary("projects", "demo", "diagrams/hld.png", b"png")
    backend.save_manifest("demo", {})
    backend.append_revision_note(
        "projects", "demo", RevisionNote("2026-12-07T10:00:00Z", "r", "q", "a")
    )
    backend.write_file("notes", "", "2026-12-07_x.md", "n")
    for name in ("projects", "notes"):
        for folder in backend.list_folders(name) or [""]:
            for path in backend.list_files(name, folder):
                backend.read_binary(name, folder, path)
    assert gateway.calls
    for action, target, payload in gateway.calls:
        if action in ("upload", "download", "list"):
            assert target.startswith(f"{USER_A}/"), (action, target)
        elif action != "update":
            assert payload.get("user_id") == USER_A, (action, target, payload)


def test_supabase_layout() -> None:
    gateway = FakeSupabaseGateway()
    backend = SupabaseStorageBackend(gateway, USER_A)
    backend.write_file("notes", "", "2026-12-07_x.md", "n")
    backend.save_binary("projects", "demo", "diagrams/hld.png", b"png")
    backend.save_manifest("demo", {"repo_url": "u", "last_commit_sha": "abc"})
    assert set(gateway.objects) == {f"{USER_A}/projects/demo/diagrams/hld.png"}
    folders = {(r["space"], r["name"]): r for r in gateway.tables["folders"]}
    assert set(folders) == {("notes", ""), ("projects", "demo")}
    assert folders[("projects", "demo")]["last_commit_sha"] == "abc"
    assert [d["filename"] for d in gateway.tables["documents"]] == ["2026-12-07_x.md"]
    with pytest.raises(InvalidPathError):
        backend.write_file("projects", "demo", "04_cross_questions.md", "x")
    with pytest.raises(InvalidPathError):
        SupabaseStorageBackend(gateway, "not-a-uuid")
