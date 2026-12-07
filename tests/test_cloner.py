from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from git import GitCommandError, Repo

from reporecall import vault
from reporecall.harness.cloner import (
    HarnessError,
    RepoRef,
    _git_error,
    detect_default_branch,
    git_env,
    parse_github_url,
)
from reporecall.storage.local import LocalStorageBackend
from tests.conftest import AUTHOR, write_files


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


def test_default_branch_is_detected(
    storage: LocalStorageBackend, clones_root: Path, tmp_path: Path
) -> None:
    path = tmp_path / "upstream" / "trunk-repo"
    upstream = Repo.init(path, initial_branch="develop")
    write_files(path, {"main.py": "def run() -> None:\n    pass\n"})
    upstream.git.add(A=True)
    upstream.index.commit("init", author=AUTHOR, committer=AUTHOR)
    ref = RepoRef(owner="local", name="trunk-repo", clone_url=f"file://{path}")

    assert detect_default_branch(ref) == "develop"
    result = vault.ingest_ref(storage, clones_root, ref)  # no branch given
    assert result.manifest.branch == "develop"
    assert "Branch `develop`." in result.render([])


def test_explicit_branch_overrides_default(
    storage: LocalStorageBackend, clones_root: Path, upstream: Repo, repo_ref: RepoRef
) -> None:
    upstream.git.checkout("-b", "feature")
    result = vault.ingest_ref(storage, clones_root, repo_ref, branch="feature")
    assert result.manifest.branch == "feature"


TOKEN = "ghp_SuperSecret0123456789"


def test_git_env_scopes_token_to_github_header() -> None:
    assert git_env(None) == {"GIT_TERMINAL_PROMPT": "0"}
    env = git_env(TOKEN)
    assert env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraheader"
    assert env["GIT_CONFIG_VALUE_0"].startswith("AUTHORIZATION: basic ")
    assert TOKEN not in env["GIT_CONFIG_VALUE_0"]  # only the encoded form is passed


def test_token_never_persisted(
    storage: LocalStorageBackend, clones_root: Path, repo_ref: RepoRef
) -> None:
    result = vault.ingest_ref(storage, clones_root, repo_ref, token=TOKEN)
    encoded = git_env(TOKEN)["GIT_CONFIG_VALUE_0"].split()[-1]
    for text in (
        (clones_root / result.folder / ".git" / "config").read_text(),
        (storage.root / "projects" / result.folder / "manifest.json").read_text(),
        result.render([]),
    ):
        assert TOKEN not in text and encoded not in text


def test_git_errors_scrub_token() -> None:
    encoded = git_env(TOKEN)["GIT_CONFIG_VALUE_0"].split()[-1]
    exc = GitCommandError(["git", "clone"], 128, stderr=f"fatal: bad {TOKEN} / {encoded}")
    message = str(_git_error("clone", exc, TOKEN))
    assert TOKEN not in message and encoded not in message and "***" in message


def test_auth_failure_hint_mentions_github_token() -> None:
    exc = GitCommandError(["git", "clone"], 128, stderr="fatal: could not read Username")
    assert "GITHUB_TOKEN" in str(_git_error("clone", exc, None))
    assert "GITHUB_TOKEN" not in str(_git_error("clone", exc, TOKEN))
