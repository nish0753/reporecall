from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from reporecall import vault
from reporecall.harness.cloner import HarnessError, RepoRef, parse_github_url
from reporecall.storage.local import LocalStorageBackend


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/tiangolo/fastapi",
        "https://github.com/tiangolo/fastapi.git",
        "https://github.com/tiangolo/fastapi/",
        "https://github.com/tiangolo/fastapi/tree/master/docs",
        "http://www.github.com/tiangolo/fastapi",
        "github.com/tiangolo/fastapi",
        "git@github.com:tiangolo/fastapi.git",
    ],
)
def test_parse_github_url_variants(url: str) -> None:
    ref = parse_github_url(url)
    assert (ref.owner, ref.name) == ("tiangolo", "fastapi")
    assert ref.clone_url == "https://github.com/tiangolo/fastapi.git"


@pytest.mark.parametrize(
    "url", ["https://gitlab.com/a/b", "file:///etc", "not a url", "https://github.com/onlyowner"]
)
def test_parse_github_url_rejects_others(url: str) -> None:
    with pytest.raises(HarnessError):
        parse_github_url(url)


def test_resync_is_incremental(
    storage: LocalStorageBackend,
    clones_root: Path,
    repo_ref: RepoRef,
    commit: Callable[[dict[str, str | None]], str],
) -> None:
    first = vault.ingest_ref(storage, clones_root, repo_ref)
    assert first.mode == "full"

    again = vault.ingest_ref(storage, clones_root, repo_ref)
    assert again.mode == "unchanged"

    new_sha = commit(
        {
            "app/admin.py": "def purge() -> None:\n    pass\n",
            "web/format.ts": None,
        }
    )
    third = vault.ingest_ref(storage, clones_root, repo_ref)
    assert third.mode == "incremental"
    assert sorted(third.changed_files) == ["app/admin.py", "web/format.ts"]
    saved = storage.get_manifest(third.folder)
    assert saved is not None and saved["last_commit_sha"] == new_sha
    assert "app/admin.py" in saved["files"] and "web/format.ts" not in saved["files"]
    # Untouched files keep their parsed data.
    assert "app/service.py" in saved["files"]


def test_missing_branch_gives_helpful_error(
    storage: LocalStorageBackend, clones_root: Path, repo_ref: RepoRef
) -> None:
    with pytest.raises(HarnessError, match="branch"):
        vault.ingest_ref(storage, clones_root, repo_ref, branch="does-not-exist")


def test_folder_collision_uses_owner_prefix(
    storage: LocalStorageBackend, clones_root: Path, repo_ref: RepoRef
) -> None:
    storage.save_manifest("sample-app", {"repo_url": "https://github.com/someone/sample-app"})
    result = vault.ingest_ref(storage, clones_root, repo_ref)
    assert result.folder == "local-sample-app"
