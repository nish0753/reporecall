"""Validation for vault coordinates: (space, folder, relative path).

Every StorageBackend implementation calls these before any I/O, so path rules are
identical for local and cloud storage.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

SPACES: tuple[str, ...] = ("projects", "resume", "handbooks", "notes")

# Spaces whose files live directly under the space, with no folder level.
FLAT_SPACES: frozenset[str] = frozenset({"notes"})

_SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]*$")


class VaultError(Exception):
    """Base error for vault operations."""


class InvalidPathError(VaultError):
    """A space, folder or path failed validation."""


class NotFoundError(VaultError):
    """The requested vault entry does not exist."""


def validate_space(space: str) -> str:
    if space not in SPACES:
        raise InvalidPathError(f"Unknown space {space!r}. Expected one of: {', '.join(SPACES)}.")
    return space


def _validate_segment(segment: str, what: str) -> str:
    if not _SEGMENT_RE.match(segment) or segment in {".", ".."} or segment.endswith("."):
        raise InvalidPathError(
            f"Invalid {what} {segment!r}: use letters, digits, '.', '_', '-' or spaces, "
            "starting with a letter or digit."
        )
    return segment


def validate_folder(space: str, folder: str) -> str:
    """Validate a folder name. Flat spaces (notes) require an empty folder."""
    validate_space(space)
    if space in FLAT_SPACES:
        if folder:
            raise InvalidPathError(
                f"The {space!r} space has no folders: pass folder='' and put the date and "
                "slug in the filename, e.g. '2026-01-31_consistent-hashing.md'."
            )
        return ""
    if not folder:
        raise InvalidPathError(f"The {space!r} space requires a folder name.")
    return _validate_segment(folder, "folder")


def validate_rel_path(path: str) -> str:
    """Validate a relative file path inside a folder, e.g. '02_workflows/login.md'."""
    if not path or "\x00" in path or "\\" in path:
        raise InvalidPathError(f"Invalid file path {path!r}.")
    pure = PurePosixPath(path)
    if pure.is_absolute():
        raise InvalidPathError(f"File path must be relative, got {path!r}.")
    for part in pure.parts:
        _validate_segment(part, "path segment")
    return pure.as_posix()
