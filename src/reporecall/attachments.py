"""Phase 6 tool logic: files fetched into the vault from a URL, and download links.

The bytes come from a server-side fetch (`harness/fetch_url.py`), so they never pass
through the model's context. The stored name comes only from the `filename` argument,
never from the URL or a Content-Disposition header.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import PurePosixPath
from urllib.parse import quote

from reporecall.harness.fetch_url import FetchedFile, FetchError, fetch_url
from reporecall.storage.base import StorageBackend
from reporecall.storage.paths import (
    FLAT_SPACES,
    InvalidPathError,
    NotFoundError,
    validate_folder,
    validate_rel_path,
    validate_space,
)
from reporecall.vault import validate_note_filename

ATTACHMENTS_DIR = "attachments"
SIGNED_URL_TTL = "about 1 hour"  # InsForge's signed CDN URLs, measured 2026-12-08
MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024
CLOUD_QUOTA_BYTES = 250 * 1024 * 1024  # per user, bucket files (diagrams included)
# Documents, images, audio/video and text. No archives or executables: an injected prompt
# shouldn't be able to plant something the user would run.
ATTACHMENT_SUFFIXES = (
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".mp3",
    ".m4a",
    ".wav",
    ".ogg",
    ".mp4",
    ".webm",
    ".mov",
    ".txt",
    ".md",
    ".csv",
    ".json",
    ".html",
)

Fetcher = Callable[[str, int], FetchedFile]  # (url, max_bytes) -> file


def default_fetcher(url: str, max_bytes: int) -> FetchedFile:
    return fetch_url(url, max_bytes=max_bytes)


def _mib(n: int) -> str:
    return f"{n / (1024 * 1024):.1f} MiB"


def attachment_path(space: str, folder: str, filename: str) -> tuple[str, str]:
    """Validated (folder, vault-relative path) for an attachment named `filename`."""
    validate_space(space)
    folder = validate_folder(space, folder)
    filename = validate_rel_path(filename)
    if "/" in filename:
        raise InvalidPathError(f"Attachment filenames are a single name, got {filename!r}.")
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in ATTACHMENT_SUFFIXES or suffix != PurePosixPath(filename).suffix:
        raise InvalidPathError(
            f"Attachments must end in one of {', '.join(ATTACHMENT_SUFFIXES)} (lowercase), "
            f"got {filename!r}."
        )
    if space in FLAT_SPACES:
        # Flat listings drop anything with a '/', so notes attachments sit at the top level
        # and are dated like notes.
        return folder, validate_note_filename(filename, ATTACHMENT_SUFFIXES)
    return folder, f"{ATTACHMENTS_DIR}/{filename}"


def attach_file_from_url(
    storage: StorageBackend,
    space: str,
    folder: str,
    filename: str,
    url: str,
    *,
    fetch: Fetcher = default_fetcher,
    quota_bytes: int | None = None,
) -> str:
    folder, rel = attachment_path(space, folder, filename)
    cap = MAX_ATTACHMENT_BYTES
    used = storage.asset_bytes_used() if quota_bytes is not None else None
    if quota_bytes is not None and used is not None:
        headroom = max(quota_bytes - used, 0)
        if headroom == 0:
            raise InvalidPathError(
                f"The vault's file storage is full ({_mib(used)} of {_mib(quota_bytes)}). "
                "Ask the user to remove some files first."
            )
        cap = min(cap, headroom)
    try:
        fetched = fetch(url, cap)
    except FetchError as exc:
        if cap < MAX_ATTACHMENT_BYTES and "larger than" in str(exc):
            raise FetchError(
                f"{exc} Only {_mib(cap)} of the vault's {_mib(quota_bytes or 0)} file "
                "storage is left; ask the user to remove some files."
            ) from None
        raise
    if len(fetched.data) > cap:  # a fetcher must honour the cap; don't trust it blindly
        raise InvalidPathError(f"The file is larger than the {_mib(cap)} allowed.")
    storage.save_binary(space, folder, rel, fetched.data)
    where = "/".join(p for p in (space, folder, rel) if p)
    lines = [
        f"Attached {where} ({len(fetched.data):,} bytes"
        + (f", served as {fetched.content_type}" if fetched.content_type else "")
        + ")."
    ]
    if used is not None and quota_bytes is not None:
        left = quota_bytes - used - len(fetched.data)
        lines.append(f"Vault file storage: {_mib(max(left, 0))} of {_mib(quota_bytes)} left.")
    lines.append(
        f"Link it from a document in the same folder as [{filename}]({rel}), or call "
        "get_download_url for a link to give the user."
    )
    return "\n".join(lines)


def get_download_url(
    storage: StorageBackend, space: str, folder: str, path: str, *, viewer_url: str | None = None
) -> str:
    validate_space(space)
    folder = validate_folder(space, folder)
    path = validate_rel_path(path)
    where = "/".join(p for p in (space, folder, path) if p)
    if not storage.exists(space, folder, path):
        raise NotFoundError(f"No such vault file: {where}")
    url = storage.download_url(space, folder, path)
    if url and url.startswith("file://"):
        return f"{where} is on this computer:\n{url}"
    if url:
        return (
            f"Download link for {where} (valid for {SIGNED_URL_TTL}; call again for a fresh "
            f"one):\n{url}"
        )
    if viewer_url:
        segs = [space, folder or "_", *path.split("/")]
        link = f"{viewer_url.rstrip('/')}/#/" + "/".join(quote(s, safe="") for s in segs)
        return (
            f"{where} is a text document, so it has no direct download link. The user can "
            f"open it in the RepoRecall viewer (signed in) and use its Download button:\n{link}"
        )
    return f"{where} has no direct download link; open it in the RepoRecall viewer."
