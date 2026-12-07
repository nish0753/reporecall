"""Tool logic as plain functions over a StorageBackend, independent of the MCP transport."""

from __future__ import annotations

import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from importlib.resources import files as package_files
from pathlib import Path, PurePosixPath

from pydantic import ValidationError

from reporecall.config import github_token
from reporecall.harness.cloner import (
    HarnessError,
    RepoRef,
    detect_default_branch,
    parse_github_url,
    remote_head_sha,
    sync_repo,
)
from reporecall.harness.models import MANIFEST_SCHEMA_VERSION, Manifest
from reporecall.harness.parser import build_manifest, now_iso, update_manifest
from reporecall.harness.summary import render_symbol_map
from reporecall.storage.base import MANIFEST_FILENAME, StorageBackend
from reporecall.storage.paths import (
    FLAT_SPACES,
    InvalidPathError,
    NotFoundError,
    VaultError,
    validate_folder,
    validate_rel_path,
    validate_space,
)
from reporecall.storage.revision import CROSS_QUESTIONS_FILE, RevisionNote

MAX_SLICE_LINES = 400
# What save_document writes. `.html` is for self-contained pages the AI built (an artifact
# dump): stored and downloadable, never rendered by the viewer.
WRITABLE_TEXT_SUFFIXES = (".md", ".txt", ".json", ".csv", ".html")
MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
NOTE_FILENAME_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})_[a-z0-9][a-z0-9-]*(?P<ext>\.[a-z0-9]+)$"
)
# What read_vault returns as text. `.html` is left out on purpose: a stray read_vault call
# shouldn't pull a whole page of markup into the model's context.
TEXT_SUFFIXES = (".md", ".json", ".txt", ".csv")


@dataclass(frozen=True)
class IngestResult:
    folder: str
    manifest: Manifest
    mode: str  # "full" | "incremental" | "unchanged"
    changed_files: list[str]

    def render(self, existing_docs: list[str]) -> str:
        lines = [
            f"## Ingested `{self.manifest.repo_url}` → vault folder `projects/{self.folder}`",
            f"Branch `{self.manifest.branch}`.",
        ]
        if self.mode == "unchanged":
            lines.append("No new commits since the last ingest; the manifest is unchanged.")
        elif self.mode == "incremental":
            shown = ", ".join(f"`{p}`" for p in self.changed_files[:50]) or "(none)"
            more = (
                f" … (+{len(self.changed_files) - 50} more)" if len(self.changed_files) > 50 else ""
            )
            lines.append(
                f"Incremental re-sync: {len(self.changed_files)} changed file(s): {shown}{more}"
            )
        else:
            lines.append("Full parse.")
        docs = [d for d in existing_docs if d != MANIFEST_FILENAME]
        lines.append(
            "Existing documents: " + (", ".join(f"`{d}`" for d in docs) if docs else "none yet")
        )
        lines.append("\n" + render_symbol_map(self.manifest))
        lines.append("\n---\n" + load_contract(self.folder, self.manifest.last_commit_sha))
        return "\n".join(lines)


def load_prompt(filename: str, **values: str) -> str:
    """Load a prompt contract and fill `{key}` placeholders (no str.format: braces abound)."""
    text = package_files("reporecall.prompts").joinpath(filename).read_text("utf-8")
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


def load_contract(repo: str, sha: str) -> str:
    return load_prompt("vault_contract.md", repo=repo, last_commit_sha=sha)


def _load_manifest(storage: StorageBackend, folder: str) -> Manifest | None:
    raw = storage.get_manifest(folder)
    if raw is None or raw.get("schema_version") != MANIFEST_SCHEMA_VERSION:
        return None
    try:
        return Manifest.model_validate(raw)
    except ValidationError:
        return None


def resolve_project_folder(storage: StorageBackend, ref: RepoRef) -> str:
    """Use the repo name as the folder. If a different repo already holds it, use owner-repo."""
    for candidate in (ref.name, f"{ref.owner}-{ref.name}"):
        validate_folder("projects", candidate)
        existing = storage.get_manifest(candidate)
        if existing is None or existing.get("repo_url") == ref.canonical_url:
            return candidate
    raise VaultError(
        f"Both projects/{ref.name} and projects/{ref.owner}-{ref.name} hold other repos."
    )


def ingest_ref(
    storage: StorageBackend,
    clones_root: Path,
    ref: RepoRef,
    branch: str | None = None,
    token: str | None = None,
) -> IngestResult:
    """Clone or update `ref`, then build or incrementally update its manifest.

    `branch=None` uses the remote's default branch. `token` authenticates private
    GitHub repos and is never persisted.
    """
    branch = branch or detect_default_branch(ref, token)
    folder = resolve_project_folder(storage, ref)
    previous = _load_manifest(storage, folder)
    if previous is not None and previous.branch != branch:
        previous = None  # a branch switch means the old diff base is meaningless

    sync = sync_repo(
        ref, branch, clones_root / folder, previous.last_commit_sha if previous else None, token
    )

    if previous is not None and sync.changed_files == []:
        return IngestResult(folder, previous, "unchanged", [])
    if previous is not None and sync.changed_files is not None:
        manifest = update_manifest(previous, sync.repo_dir, sync.changed_files, sha=sync.head_sha)
        mode, changed = "incremental", sync.changed_files
    else:
        manifest = build_manifest(
            sync.repo_dir, repo=folder, repo_url=ref.canonical_url, branch=branch, sha=sync.head_sha
        )
        mode, changed = "full", []
    storage.save_manifest(folder, manifest.model_dump(mode="json"))
    return IngestResult(folder, manifest, mode, changed)


def ingest_repo(
    storage: StorageBackend, clones_root: Path, github_url: str, branch: str | None = None
) -> str:
    result = ingest_ref(
        storage, clones_root, parse_github_url(github_url), branch or None, github_token()
    )
    return result.render(storage.list_files("projects", result.folder))


def ingest_ref_ephemeral(
    storage: StorageBackend, ref: RepoRef, branch: str | None = None
) -> IngestResult:
    """Cloud ingest: no clone cache. Skip if the remote head is unchanged, otherwise
    clone into a temporary directory, parse, save the manifest and delete the clone.
    Public repos only: no token is ever used here.
    """
    branch = branch or detect_default_branch(ref)
    folder = resolve_project_folder(storage, ref)
    previous = _load_manifest(storage, folder)
    if (
        previous is not None
        and previous.branch == branch
        and remote_head_sha(ref, branch) == previous.last_commit_sha
    ):
        return IngestResult(folder, previous, "unchanged", [])
    with tempfile.TemporaryDirectory(prefix="reporecall-") as tmp:
        return ingest_ref(storage, Path(tmp), ref, branch)


def ingest_repo_ephemeral(
    storage: StorageBackend, github_url: str, branch: str | None = None
) -> str:
    result = ingest_ref_ephemeral(storage, parse_github_url(github_url), branch or None)
    return result.render(storage.list_files("projects", result.folder))


def validate_note_filename(filename: str, suffixes: tuple[str, ...] = (".md",)) -> str:
    """Notes are `YYYY-MM-DD_<slug>.<ext>` so they sort by date in the viewer.

    `suffixes` is what the caller may write: text suffixes for save_document, attachment
    suffixes for attach_file_from_url.
    """
    m = NOTE_FILENAME_RE.match(filename)
    valid = False
    if m and m.group("ext") in suffixes:
        try:
            date.fromisoformat(m.group("date"))
            valid = True
        except ValueError:
            valid = False
    if not valid:
        exts = "|".join(x.lstrip(".") for x in suffixes)
        raise InvalidPathError(
            f"Note filenames must look like 'YYYY-MM-DD_lowercase-slug.<{exts}>' (today: "
            f"'{date.today().isoformat()}_<slug>.md'), got {filename!r}."
        )
    return filename


def save_document(
    storage: StorageBackend, space: str, folder: str, filename: str, content: str
) -> str:
    validate_space(space)
    folder = validate_folder(space, folder)
    filename = validate_rel_path(filename)
    if not filename.endswith(WRITABLE_TEXT_SUFFIXES):
        raise InvalidPathError(
            f"save_document writes text files ({', '.join(WRITABLE_TEXT_SUFFIXES)}), got "
            f"{filename!r}. Binary files go in with attach_file_from_url."
        )
    if filename == CROSS_QUESTIONS_FILE:
        raise InvalidPathError(
            f"{CROSS_QUESTIONS_FILE} is append-only: use save_revision_note instead."
        )
    if space == "projects" and filename == MANIFEST_FILENAME:
        raise InvalidPathError(f"{MANIFEST_FILENAME} is written by ingest_repo only.")
    if space == "notes":
        validate_note_filename(filename, WRITABLE_TEXT_SUFFIXES)
    size = len(content.encode("utf-8"))
    if size > MAX_DOCUMENT_BYTES:
        raise InvalidPathError(
            f"{filename} is {size:,} bytes; save_document takes at most "
            f"{MAX_DOCUMENT_BYTES:,} bytes ({MAX_DOCUMENT_BYTES // (1024 * 1024)} MiB). "
            "Split it into several files."
        )
    storage.write_file(space, folder, filename, content)
    where = f"{space}/{folder}/{filename}" if folder else f"{space}/{filename}"
    return f"Saved {where} ({size} bytes)."


def _validate_source_path(file_path: str) -> str:
    """Repo-relative source path. Looser than vault names (allows `__init__.py`, `.github/`)."""
    pure = PurePosixPath(file_path.strip())
    parts = pure.parts
    if (
        not parts
        or pure.is_absolute()
        or "\x00" in file_path
        or "\\" in file_path
        or any(p in {"..", "."} for p in parts)
        or parts[0] == ".git"
    ):
        raise InvalidPathError(
            f"Invalid repo file path {file_path!r}: use the repo-relative path from the symbol "
            "map (not absolute, no '..', not inside .git)."
        )
    return pure.as_posix()


@dataclass(frozen=True)
class CodeLines:
    path: str
    start: int
    end: int
    total: int
    lines: list[str]


def read_code_lines(
    clones_root: Path, repo: str, file_path: str, start_line: int, end_line: int
) -> CodeLines:
    """Validated read of a line range from a repo's local clone (1-based, inclusive)."""
    repo = validate_folder("projects", repo)
    rel = _validate_source_path(file_path)
    repo_dir = (clones_root / repo).resolve()
    if not repo_dir.is_dir():
        raise NotFoundError(f"No local clone for {repo!r}. Run ingest_repo first.")
    target = (repo_dir / rel).resolve()
    if not target.is_relative_to(repo_dir):
        raise InvalidPathError(f"{file_path!r} escapes the repository.")
    if not target.is_file():
        raise NotFoundError(f"No such file in {repo}: {file_path}")
    _check_range(start_line, end_line)

    return slice_lines(target.read_text("utf-8", errors="replace"), rel, start_line, end_line)


def _check_range(start_line: int, end_line: int) -> None:
    if start_line < 1 or end_line < start_line:
        raise InvalidPathError("Line range must satisfy 1 <= start_line <= end_line.")
    if end_line - start_line + 1 > MAX_SLICE_LINES:
        raise InvalidPathError(f"At most {MAX_SLICE_LINES} lines per slice; narrow the range.")


def slice_lines(text: str, rel: str, start_line: int, end_line: int) -> CodeLines:
    _check_range(start_line, end_line)
    lines = text.splitlines()
    if start_line > len(lines):
        raise InvalidPathError(f"{rel} has only {len(lines)} lines.")
    end = min(end_line, len(lines))
    return CodeLines(rel, start_line, end, len(lines), lines[start_line - 1 : end])


def get_code_slice(
    clones_root: Path, repo: str, file_path: str, start_line: int, end_line: int
) -> str:
    return format_code_lines(read_code_lines(clones_root, repo, file_path, start_line, end_line))


SourceFetcher = Callable[[RepoRef, str, str], str]
"""(repo, commit sha, repo-relative path) -> file text. Raises NotFoundError if absent."""


def get_code_slice_remote(
    storage: StorageBackend,
    fetch: SourceFetcher,
    repo: str,
    file_path: str,
    start_line: int,
    end_line: int,
) -> str:
    """Cloud get_code_slice: read one file at the manifest's commit, without a clone."""
    repo = validate_folder("projects", repo)
    rel = _validate_source_path(file_path)
    _check_range(start_line, end_line)
    manifest = _load_manifest(storage, repo)
    if manifest is None:
        raise NotFoundError(f"No manifest for {repo!r}. Run ingest_repo first.")
    ref = parse_github_url(manifest.repo_url)
    text = fetch(ref, manifest.last_commit_sha, rel)
    return format_code_lines(slice_lines(text, rel, start_line, end_line))


def format_code_lines(code: CodeLines) -> str:
    width = len(str(code.end))
    body = "\n".join(
        f"{n:>{width}} | {text}" for n, text in enumerate(code.lines, start=code.start)
    )
    return f"`{code.path}:{code.start}-{code.end}` ({code.total} lines total)\n```\n{body}\n```"


def save_revision_note(
    storage: StorageBackend, space: str, folder: str, step_ref: str, question: str, answer: str
) -> str:
    validate_space(space)
    if space in FLAT_SPACES:
        raise InvalidPathError(
            f"Revision notes belong to a folder; the {space!r} space has none. "
            "Use projects, resume or handbooks."
        )
    folder = validate_folder(space, folder)
    if not question.strip() or not answer.strip():
        raise InvalidPathError("Both question and answer are required.")
    timestamp = now_iso()
    ref = " ".join(step_ref.split()) or "General"
    note = RevisionNote(timestamp, ref, question.strip(), answer.strip())
    storage.append_revision_note(space, folder, note)
    return f"Appended Q&A to {space}/{folder}/{CROSS_QUESTIONS_FILE} at {timestamp}."


def read_vault(
    storage: StorageBackend, space: str = "", folder: str = "", filename: str = ""
) -> str:
    if not space:
        if folder or filename:
            raise InvalidPathError("Pass a space when passing a folder or filename.")
        out = ["# Vault"]
        for sp in storage.list_spaces():
            if sp in FLAT_SPACES:
                names = storage.list_files(sp, "")
                label = "files"
            else:
                names = storage.list_folders(sp)
                label = "folders"
            out.append(f"\n## {sp} ({len(names)} {label})")
            out.extend([f"- {n}" for n in names] or ["- (empty)"])
        return "\n".join(out)

    validate_space(space)
    if filename:
        folder = validate_folder(space, folder)
        rel = validate_rel_path(filename)
        if not rel.endswith(TEXT_SUFFIXES):
            size = len(storage.read_binary(space, folder, rel))
            return (
                f"{rel} ({size} bytes) isn't returned as text. Use get_download_url to give "
                "the user a link to it."
            )
        return storage.read_file(space, folder, rel)

    if folder or space in FLAT_SPACES:
        folder = validate_folder(space, folder)
        names = storage.list_files(space, folder)
        where = f"{space}/{folder}" if folder else space
        if not names and folder and folder not in storage.list_folders(space):
            raise NotFoundError(f"No such folder: {where}")
        return f"# {where}\n" + ("\n".join(f"- {n}" for n in names) or "- (empty)")

    names = storage.list_folders(space)
    return f"# {space}\n" + ("\n".join(f"- {n}" for n in names) or "- (empty)")


__all__ = [
    "HarnessError",
    "IngestResult",
    "get_code_slice",
    "ingest_ref",
    "ingest_repo",
    "read_vault",
    "save_document",
    "save_revision_note",
    "validate_note_filename",
]
