"""Phase 1 verification chain: parse repo → manifest.json → save_document →
save_revision_note → read_vault, plus get_code_slice grounding."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from reporecall import vault
from reporecall.harness.cloner import RepoRef
from reporecall.harness.models import Manifest
from reporecall.storage.local import LocalStorageBackend
from reporecall.storage.paths import InvalidPathError, NotFoundError

WORKFLOW = """\
# Workflow: Fetch User

Handles GET /users/{user_id} and returns the stored user.

## Step 1: Route handler
FastAPI dispatches to `get_user`.
**Code:** `app/main.py:8`

## Step 2: Lookup
The service reads from its in-memory dict.
**Code:** `app/service.py:5-6`, `app/service.py:12-13`
"""


def test_full_chain(storage: LocalStorageBackend, clones_root: Path, repo_ref: RepoRef) -> None:
    # 1. Parse the repo → manifest.json
    result = vault.ingest_ref(storage, clones_root, repo_ref)
    assert result.folder == "sample-app"
    manifest_path = storage.root / "projects" / "sample-app" / "manifest.json"
    manifest = Manifest.model_validate(json.loads(manifest_path.read_text()))
    assert set(manifest.files) == {
        "app/__init__.py",
        "app/main.py",
        "app/service.py",
        "web/server.js",
        "web/format.ts",
    }
    assert len(manifest.last_commit_sha) == 40
    assert {e.detail for e in manifest.entry_points} >= {
        "GET /users/{user_id}",
        "POST /users",
        "GET /api/users",
    }
    rendered = result.render(storage.list_files("projects", "sample-app"))
    assert "`app/main.py:8`" in rendered  # symbol map cites real lines
    assert "## Step 1: <Short Title>" in rendered  # contract is included
    assert "{repo}" not in rendered and 'folder="sample-app"' in rendered

    # 2. Grounding: cited lines are real
    slice_text = vault.get_code_slice(clones_root, "sample-app", "app/main.py", 8, 9)
    assert '8 | @app.get("/users/{user_id}")' in slice_text
    assert "9 | def get_user(user_id: int) -> dict:" in slice_text

    # 3. save_document
    msg = vault.save_document(
        storage, "projects", "sample-app", "02_workflows/fetch-user.md", WORKFLOW
    )
    assert msg.startswith("Saved projects/sample-app/02_workflows/fetch-user.md")
    vault.save_document(storage, "notes", "", "2026-12-07_caching.md", "# Caching\n")

    # 4. save_revision_note (twice: must append, never overwrite)
    vault.save_revision_note(
        storage,
        "projects",
        "sample-app",
        "fetch-user#Step 2",
        "Why an in-memory dict?",
        "Demo only; swap for Postgres.",
    )
    vault.save_revision_note(
        storage,
        "projects",
        "sample-app",
        "",
        "What if the user is missing?",
        "Returns {} (app/service.py:13).",
    )

    # 5. read_vault
    overview = vault.read_vault(storage)
    assert "## projects (1 folders)" in overview and "- sample-app" in overview
    assert "- 2026-12-07_caching.md" in overview
    listing = vault.read_vault(storage, "projects", "sample-app")
    for name in ("manifest.json", "02_workflows/fetch-user.md", "04_cross_questions.md"):
        assert f"- {name}" in listing
    assert (
        vault.read_vault(storage, "projects", "sample-app", "02_workflows/fetch-user.md")
        == WORKFLOW
    )

    qa = vault.read_vault(storage, "projects", "sample-app", "04_cross_questions.md")
    headings = re.findall(r"^## \[(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)\] (.+)$", qa, re.M)
    assert [h[1] for h in headings] == ["fetch-user#Step 2", "General"]
    assert qa.startswith("# Cross-Questions: sample-app\n")
    assert "**Q:** Why an in-memory dict?" in qa and "**A:** Demo only; swap for Postgres." in qa


def test_save_document_guards(storage: LocalStorageBackend) -> None:
    with pytest.raises(InvalidPathError, match="ingest_repo only"):
        vault.save_document(storage, "projects", "x", "manifest.json", "{}")
    with pytest.raises(InvalidPathError, match="append-only"):
        vault.save_document(storage, "projects", "x", "04_cross_questions.md", "x")
    with pytest.raises(InvalidPathError, match="no folders"):
        vault.save_document(storage, "notes", "x", "a.md", "x")


def test_get_code_slice_guards(
    storage: LocalStorageBackend, clones_root: Path, repo_ref: RepoRef
) -> None:
    with pytest.raises(NotFoundError, match="ingest_repo"):
        vault.get_code_slice(clones_root, "sample-app", "app/main.py", 1, 2)
    vault.ingest_ref(storage, clones_root, repo_ref)
    with pytest.raises(InvalidPathError):
        vault.get_code_slice(clones_root, "sample-app", "../../etc/passwd", 1, 2)
    with pytest.raises(InvalidPathError):
        vault.get_code_slice(clones_root, "sample-app", ".git/config", 1, 2)
    with pytest.raises(InvalidPathError, match="at most|At most"):
        vault.get_code_slice(clones_root, "sample-app", "app/main.py", 1, 1000)
    # Real source names that vault-name rules would reject must still work.
    init = vault.get_code_slice(clones_root, "sample-app", "app/__init__.py", 1, 1)
    assert '1 | """Sample app."""' in init
    clamped = vault.get_code_slice(clones_root, "sample-app", "app/service.py", 12, 99)
    assert clamped.startswith("`app/service.py:12-13`")


def test_read_vault_errors(storage: LocalStorageBackend) -> None:
    with pytest.raises(NotFoundError):
        vault.read_vault(storage, "projects", "ghost")
    with pytest.raises(NotFoundError):
        vault.read_vault(storage, "projects", "ghost", "a.md")
    with pytest.raises(InvalidPathError):
        vault.read_vault(storage, "", "folder")
