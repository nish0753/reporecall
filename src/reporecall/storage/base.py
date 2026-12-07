"""The StorageBackend interface: the only gateway to vault content."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from reporecall.storage.paths import SPACES
from reporecall.storage.revision import (
    CROSS_QUESTIONS_FILE,
    RevisionNote,
    cross_questions_header,
    format_entry,
)

MANIFEST_FILENAME = "manifest.json"


class StorageBackend(ABC):
    """Reads and writes vault content addressed by (space, folder, relative path).

    `folder` is '' for flat spaces (notes). `path` may contain subfolders such as
    '02_workflows/login.md' or 'diagrams/hld.png'. Implementations must validate
    every coordinate with `reporecall.storage.paths` before doing I/O.
    """

    def list_spaces(self) -> list[str]:
        return list(SPACES)

    @abstractmethod
    def list_folders(self, space: str) -> list[str]:
        """Folder names in a space, sorted. Empty for flat spaces."""

    @abstractmethod
    def list_files(self, space: str, folder: str) -> list[str]:
        """Relative file paths in a folder (recursive, POSIX separators), sorted."""

    @abstractmethod
    def exists(self, space: str, folder: str, path: str) -> bool:
        """Whether a file exists."""

    @abstractmethod
    def read_file(self, space: str, folder: str, path: str) -> str:
        """Read a UTF-8 text file. Raises NotFoundError if missing."""

    @abstractmethod
    def read_binary(self, space: str, folder: str, path: str) -> bytes:
        """Read a binary file. Raises NotFoundError if missing."""

    @abstractmethod
    def write_file(self, space: str, folder: str, path: str, content: str) -> None:
        """Create or overwrite a UTF-8 text file."""

    @abstractmethod
    def append_file(self, space: str, folder: str, path: str, content: str) -> None:
        """Append to a UTF-8 text file, creating it if missing."""

    @abstractmethod
    def save_binary(self, space: str, folder: str, path: str, data: bytes) -> None:
        """Create or overwrite a binary file (PNG diagrams, PDF resumes)."""

    def download_url(self, space: str, folder: str, path: str) -> str | None:
        """A direct link to a stored file, or None if this backend has none for it."""
        return None

    def asset_bytes_used(self) -> int | None:
        """Bytes of binary files in this vault, for quotas; None where nobody meters it."""
        return None

    def append_revision_note(self, space: str, folder: str, note: RevisionNote) -> None:
        """Append one cross-question entry to the folder's 04_cross_questions.md.

        The default appends formatted Markdown; backends with structured storage
        override it and render the same document in read_file.
        """
        entry = format_entry(note)
        if not self.exists(space, folder, CROSS_QUESTIONS_FILE):
            entry = cross_questions_header(folder) + entry
        self.append_file(space, folder, CROSS_QUESTIONS_FILE, entry)

    @abstractmethod
    def get_manifest(self, repo: str) -> dict[str, Any] | None:
        """Return projects/<repo>/manifest.json as a dict, or None if absent."""

    @abstractmethod
    def save_manifest(self, repo: str, manifest: dict[str, Any]) -> None:
        """Write projects/<repo>/manifest.json."""
