"""Filesystem-backed vault rooted at ~/.repo-vault (or $REPORECALL_VAULT_DIR)."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from reporecall.config import vault_dir
from reporecall.storage.base import MANIFEST_FILENAME, StorageBackend
from reporecall.storage.paths import (
    FLAT_SPACES,
    InvalidPathError,
    NotFoundError,
    validate_folder,
    validate_rel_path,
    validate_space,
)


class LocalStorageBackend(StorageBackend):
    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or vault_dir()).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    # -- path resolution -------------------------------------------------

    def _folder_dir(self, space: str, folder: str) -> Path:
        validate_space(space)
        folder = validate_folder(space, folder)
        return self.root / space / folder if folder else self.root / space

    def _file_path(self, space: str, folder: str, path: str) -> Path:
        target = (self._folder_dir(space, folder) / validate_rel_path(path)).resolve()
        if not target.is_relative_to(self.root):  # defence in depth against symlinks
            raise InvalidPathError(f"Path {path!r} escapes the vault.")
        return target

    def download_url(self, space: str, folder: str, path: str) -> str | None:
        """A file:// URI: the vault is on this machine, so the file itself is the link."""
        target = self._file_path(space, folder, path)
        return target.as_uri() if target.is_file() else None

    # -- listing ---------------------------------------------------------

    def list_folders(self, space: str) -> list[str]:
        validate_space(space)
        base = self.root / space
        if space in FLAT_SPACES or not base.is_dir():
            return []
        return sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))

    def list_files(self, space: str, folder: str) -> list[str]:
        base = self._folder_dir(space, folder)
        if not base.is_dir():
            return []
        if space in FLAT_SPACES:
            files = (p for p in base.iterdir() if p.is_file())
        else:
            files = (p for p in base.rglob("*") if p.is_file())
        return sorted(
            p.relative_to(base).as_posix()
            for p in files
            if not any(part.startswith(".") for part in p.relative_to(base).parts)
        )

    def exists(self, space: str, folder: str, path: str) -> bool:
        return self._file_path(space, folder, path).is_file()

    # -- reading ---------------------------------------------------------

    def read_file(self, space: str, folder: str, path: str) -> str:
        return self._read(space, folder, path).decode("utf-8")

    def read_binary(self, space: str, folder: str, path: str) -> bytes:
        return self._read(space, folder, path)

    def _read(self, space: str, folder: str, path: str) -> bytes:
        target = self._file_path(space, folder, path)
        if not target.is_file():
            where = f"{space}/{folder}/{path}" if folder else f"{space}/{path}"
            raise NotFoundError(f"No such vault file: {where}")
        return target.read_bytes()

    # -- writing ---------------------------------------------------------

    def write_file(self, space: str, folder: str, path: str, content: str) -> None:
        self._atomic_write(self._file_path(space, folder, path), content.encode("utf-8"))

    def save_binary(self, space: str, folder: str, path: str, data: bytes) -> None:
        self._atomic_write(self._file_path(space, folder, path), data)

    def append_file(self, space: str, folder: str, path: str, content: str) -> None:
        target = self._file_path(space, folder, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as fh:
            fh.write(content)

    @staticmethod
    def _atomic_write(target: Path, data: bytes) -> None:
        """Write via temp file + rename so watchers never see a half-written file."""
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp, target)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    # -- manifest --------------------------------------------------------

    def get_manifest(self, repo: str) -> dict[str, Any] | None:
        try:
            raw = self.read_file("projects", repo, MANIFEST_FILENAME)
        except NotFoundError:
            return None
        data: dict[str, Any] = json.loads(raw)
        return data

    def save_manifest(self, repo: str, manifest: dict[str, Any]) -> None:
        self.write_file("projects", repo, MANIFEST_FILENAME, json.dumps(manifest, indent=2) + "\n")
