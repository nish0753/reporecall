"""Cloud (Supabase) vault for one user.

Mapping (see supabase/migrations/20261208072537_init_vault.sql):
- a folder is a `folders` row (the flat notes space uses `name = ''`); a project's
  manifest lives in its `manifest_json`, with `repo_url` / `last_commit_sha` copied out;
- Markdown and other text files are `documents` rows keyed by `(folder_id, filename)`;
- `04_cross_questions.md` is rendered from `revision_notes` rows;
- binary files go to the `vault-assets` bucket at `{user_id}/{space}/{folder or _}/{path}`.

The gateway uses the project's secret key, which bypasses RLS, so every query and object
path here carries `user_id`. That scoping is this class's core invariant.
"""

from __future__ import annotations

import json
import mimetypes
import uuid
from typing import Any

from reporecall.storage.base import MANIFEST_FILENAME, StorageBackend
from reporecall.storage.gateway import Row, VaultGateway
from reporecall.storage.paths import (
    FLAT_SPACES,
    InvalidPathError,
    NotFoundError,
    validate_folder,
    validate_rel_path,
    validate_space,
)
from reporecall.storage.revision import (
    CROSS_QUESTIONS_FILE,
    RevisionNote,
    iso_z,
    render_cross_questions,
)

FLAT_FOLDER_KEY = "_"  # bucket path segment for the flat notes folder (matches the UI)


class CloudStorageBackend(StorageBackend):
    def __init__(self, gateway: VaultGateway, user_id: str) -> None:
        try:
            self.user_id = str(uuid.UUID(user_id))
        except (ValueError, TypeError):
            raise InvalidPathError("user_id must be a UUID.") from None
        self.gateway = gateway

    # -- helpers ---------------------------------------------------------

    def _coords(self, space: str, folder: str, path: str | None = None) -> tuple[str, str, str]:
        validate_space(space)
        folder = validate_folder(space, folder)
        rel = validate_rel_path(path) if path is not None else ""
        return space, folder, rel

    def _folder_row(self, space: str, folder: str) -> Row | None:
        rows = self.gateway.select(
            "folders", {"user_id": self.user_id, "space": space, "name": folder}
        )
        return rows[0] if rows else None

    def _ensure_folder(self, space: str, folder: str) -> Row:
        row = self._folder_row(space, folder)
        if row is not None:
            return row
        return self.gateway.upsert(
            "folders",
            {"user_id": self.user_id, "space": space, "name": folder},
            on_conflict="user_id,space,name",
        )

    def _document(self, folder_row: Row, rel: str) -> Row | None:
        rows = self.gateway.select(
            "documents",
            {"user_id": self.user_id, "folder_id": folder_row["id"], "filename": rel},
        )
        return rows[0] if rows else None

    def _notes(self, folder_row: Row) -> list[RevisionNote]:
        rows = self.gateway.select(
            "revision_notes",
            {"user_id": self.user_id, "folder_id": folder_row["id"]},
            order="created_at.asc",
        )
        return [
            RevisionNote(iso_z(r["created_at"]), r["step_ref"], r["question"], r["answer"])
            for r in rows
        ]

    def _object_prefix(self, space: str, folder: str) -> str:
        return f"{self.user_id}/{space}/{folder or FLAT_FOLDER_KEY}"

    @staticmethod
    def _missing(space: str, folder: str, path: str) -> NotFoundError:
        where = f"{space}/{folder}/{path}" if folder else f"{space}/{path}"
        return NotFoundError(f"No such vault file: {where}")

    @staticmethod
    def _is_manifest(space: str, rel: str) -> bool:
        return space == "projects" and rel == MANIFEST_FILENAME

    # -- listing ---------------------------------------------------------

    def list_folders(self, space: str) -> list[str]:
        validate_space(space)
        if space in FLAT_SPACES:
            return []
        rows = self.gateway.select(
            "folders", {"user_id": self.user_id, "space": space}, columns="name"
        )
        return sorted(r["name"] for r in rows)

    def list_files(self, space: str, folder: str) -> list[str]:
        space, folder, _ = self._coords(space, folder)
        row = self._folder_row(space, folder)
        if row is None:
            return []
        docs = self.gateway.select(
            "documents", {"user_id": self.user_id, "folder_id": row["id"]}, columns="filename"
        )
        names = {d["filename"] for d in docs}
        if space == "projects" and row.get("manifest_json") is not None:
            names.add(MANIFEST_FILENAME)
        if space not in FLAT_SPACES and self._notes(row):
            names.add(CROSS_QUESTIONS_FILE)
        names.update(self.gateway.list_objects(self._object_prefix(space, folder)))
        if space in FLAT_SPACES:
            names = {n for n in names if "/" not in n}
        return sorted(names)

    def exists(self, space: str, folder: str, path: str) -> bool:
        space, folder, rel = self._coords(space, folder, path)
        return rel in self.list_files(space, folder)

    # -- reading ---------------------------------------------------------

    def read_file(self, space: str, folder: str, path: str) -> str:
        space, folder, rel = self._coords(space, folder, path)
        row = self._folder_row(space, folder)
        if row is None:
            raise self._missing(space, folder, rel)
        if self._is_manifest(space, rel):
            if row.get("manifest_json") is None:
                raise self._missing(space, folder, rel)
            return json.dumps(row["manifest_json"], indent=2) + "\n"
        if rel == CROSS_QUESTIONS_FILE and space not in FLAT_SPACES:
            notes = self._notes(row)
            if notes:
                return render_cross_questions(folder, notes)
        doc = self._document(row, rel)
        if doc is not None:
            content: str = doc["content_md"]
            return content
        data = self.gateway.download(f"{self._object_prefix(space, folder)}/{rel}")
        if data is None:
            raise self._missing(space, folder, rel)
        return data.decode("utf-8")

    def read_binary(self, space: str, folder: str, path: str) -> bytes:
        space, folder, rel = self._coords(space, folder, path)
        data = self.gateway.download(f"{self._object_prefix(space, folder)}/{rel}")
        if data is not None:
            return data
        return self.read_file(space, folder, rel).encode("utf-8")

    # -- writing ---------------------------------------------------------

    def write_file(self, space: str, folder: str, path: str, content: str) -> None:
        space, folder, rel = self._coords(space, folder, path)
        if self._is_manifest(space, rel):
            self.save_manifest(folder, json.loads(content))
            return
        if rel == CROSS_QUESTIONS_FILE and space not in FLAT_SPACES:
            raise InvalidPathError(f"{CROSS_QUESTIONS_FILE} is append-only.")
        row = self._ensure_folder(space, folder)
        self.gateway.upsert(
            "documents",
            {
                "user_id": self.user_id,
                "folder_id": row["id"],
                "filename": rel,
                "content_md": content,
            },
            on_conflict="folder_id,filename",
        )

    def append_file(self, space: str, folder: str, path: str, content: str) -> None:
        space, folder, rel = self._coords(space, folder, path)
        if rel == CROSS_QUESTIONS_FILE and space not in FLAT_SPACES:
            raise InvalidPathError(f"Append to {CROSS_QUESTIONS_FILE} via append_revision_note.")
        row = self._folder_row(space, folder)
        doc = self._document(row, rel) if row is not None else None
        existing = doc["content_md"] if doc is not None else ""
        self.write_file(space, folder, rel, existing + content)

    def append_revision_note(self, space: str, folder: str, note: RevisionNote) -> None:
        space, folder, _ = self._coords(space, folder)
        if space in FLAT_SPACES:
            raise InvalidPathError(f"The {space!r} space has no folders for revision notes.")
        row = self._ensure_folder(space, folder)
        self.gateway.insert(
            "revision_notes",
            {
                "user_id": self.user_id,
                "folder_id": row["id"],
                "step_ref": note.step_ref,
                "question": note.question,
                "answer": note.answer,
                "created_at": note.timestamp,
            },
        )

    def save_binary(self, space: str, folder: str, path: str, data: bytes) -> None:
        space, folder, rel = self._coords(space, folder, path)
        self._ensure_folder(space, folder)
        content_type = mimetypes.guess_type(rel)[0] or "application/octet-stream"
        self.gateway.upload(f"{self._object_prefix(space, folder)}/{rel}", data, content_type)

    def download_url(self, space: str, folder: str, path: str) -> str | None:
        """Signed CDN URL for a bucket file; None for text documents (they're table rows)."""
        space, folder, rel = self._coords(space, folder, path)
        return self.gateway.object_url(f"{self._object_prefix(space, folder)}/{rel}")

    def asset_bytes_used(self) -> int | None:
        return self.gateway.usage(self.user_id)

    # -- manifest --------------------------------------------------------

    def get_manifest(self, repo: str) -> dict[str, Any] | None:
        _, folder, _ = self._coords("projects", repo)
        row = self._folder_row("projects", folder)
        if row is None or row.get("manifest_json") is None:
            return None
        manifest: dict[str, Any] = row["manifest_json"]
        return manifest

    def save_manifest(self, repo: str, manifest: dict[str, Any]) -> None:
        _, folder, _ = self._coords("projects", repo)
        self.gateway.upsert(
            "folders",
            {
                "user_id": self.user_id,
                "space": "projects",
                "name": folder,
                "manifest_json": manifest,
                "repo_url": manifest.get("repo_url"),
                "last_commit_sha": manifest.get("last_commit_sha"),
            },
            on_conflict="user_id,space,name",
        )
