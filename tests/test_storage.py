from __future__ import annotations

from pathlib import Path

import pytest

from reporecall.storage.local import LocalStorageBackend
from reporecall.storage.paths import InvalidPathError, NotFoundError


def test_write_read_and_list(storage: LocalStorageBackend) -> None:
    storage.write_file("projects", "demo", "02_workflows/login.md", "# Login\n")
    storage.write_file("projects", "demo", "00_cheatsheet.md", "# Cheat\n")
    assert storage.read_file("projects", "demo", "02_workflows/login.md") == "# Login\n"
    assert storage.list_folders("projects") == ["demo"]
    assert storage.list_files("projects", "demo") == ["00_cheatsheet.md", "02_workflows/login.md"]


def test_append_creates_then_appends(storage: LocalStorageBackend) -> None:
    storage.append_file("handbooks", "dsa", "notes.md", "a")
    storage.append_file("handbooks", "dsa", "notes.md", "b")
    assert storage.read_file("handbooks", "dsa", "notes.md") == "ab"


def test_binary_and_manifest_roundtrip(storage: LocalStorageBackend) -> None:
    storage.save_binary("projects", "demo", "diagrams/hld.png", b"\x89PNG data")
    assert storage.read_binary("projects", "demo", "diagrams/hld.png") == b"\x89PNG data"
    assert storage.get_manifest("demo") is None
    storage.save_manifest("demo", {"repo": "demo"})
    assert storage.get_manifest("demo") == {"repo": "demo"}


def test_notes_space_is_flat(storage: LocalStorageBackend) -> None:
    storage.write_file("notes", "", "2026-01-31_hashing.md", "x")
    assert storage.list_folders("notes") == []
    assert storage.list_files("notes", "") == ["2026-01-31_hashing.md"]
    with pytest.raises(InvalidPathError):
        storage.write_file("notes", "sub", "x.md", "x")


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
    storage: LocalStorageBackend, space: str, folder: str, path: str
) -> None:
    with pytest.raises(InvalidPathError):
        storage.write_file(space, folder, path, "x")


def test_missing_file_raises_not_found(storage: LocalStorageBackend) -> None:
    with pytest.raises(NotFoundError):
        storage.read_file("projects", "demo", "nope.md")


def test_env_var_overrides_vault_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPORECALL_VAULT_DIR", str(tmp_path / "custom"))
    assert LocalStorageBackend().root == (tmp_path / "custom").resolve()


def test_writes_leave_no_temp_files(storage: LocalStorageBackend) -> None:
    storage.write_file("projects", "demo", "a.md", "x")
    assert [p.name for p in (storage.root / "projects" / "demo").iterdir()] == ["a.md"]
