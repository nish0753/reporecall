"""Walk a cloned repo, parse source files and build or update the manifest."""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path

from reporecall.harness.js_parser import parse_js
from reporecall.harness.models import (
    CallEdge,
    FileInfo,
    Manifest,
    ManifestStats,
)
from reporecall.harness.python_parser import parse_python

IGNORED_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "env",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "dist",
        "build",
        ".next",
        ".nuxt",
        "coverage",
        ".cache",
        "vendor",
        "target",
        "site-packages",
        ".idea",
        ".vscode",
    }
)
LOCKFILES = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "uv.lock",
        "Pipfile.lock",
        "Cargo.lock",
        "Gemfile.lock",
        "composer.lock",
        "bun.lockb",
    }
)
PY_EXTS = frozenset({".py"})
JS_EXTS = frozenset({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"})
MAX_FILE_BYTES = 1_000_000


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def iter_repo_files(repo_dir: Path) -> Iterator[str]:
    """Yield repo-relative POSIX paths of all files outside ignored directories."""
    for dirpath, dirnames, filenames in os.walk(repo_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        rel_dir = Path(dirpath).relative_to(repo_dir)
        for name in sorted(filenames):
            yield (rel_dir / name).as_posix()


def is_parseable(rel_path: str) -> bool:
    name = rel_path.rsplit("/", 1)[-1]
    if name in LOCKFILES or name.endswith((".min.js", ".d.ts", ".bundle.js")):
        return False
    if any(part in IGNORED_DIRS for part in rel_path.split("/")[:-1]):
        return False
    suffix = Path(name).suffix
    return suffix in PY_EXTS or suffix in JS_EXTS


def parse_file(repo_dir: Path, rel_path: str) -> FileInfo | None:
    """Parse one file. Returns None for missing, oversized, binary or non-UTF-8 files."""
    full = repo_dir / rel_path
    if not full.is_file() or full.is_symlink() or full.stat().st_size > MAX_FILE_BYTES:
        return None
    raw = full.read_bytes()
    if b"\x00" in raw[:8192]:
        return None
    try:
        source = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if Path(rel_path).suffix in PY_EXTS:
        return parse_python(rel_path, source)
    return parse_js(rel_path, source)


def resolve_call_edges(files: dict[str, FileInfo]) -> list[CallEdge]:
    """Resolve raw callee names to repo symbols when the match is unambiguous."""
    by_short: dict[str, list[tuple[str, str]]] = defaultdict(list)  # short -> [(path, qual)]
    known: set[str] = set()
    for path, info in files.items():
        for sym in info.symbols:
            if sym.kind == "class":
                continue
            by_short[sym.name.rsplit(".", 1)[-1]].append((path, sym.name))
            known.add(f"{path}::{sym.name}")

    edges: dict[tuple[str, str], None] = {}
    for path, info in files.items():
        for sym in info.symbols:
            caller = f"{path}::{sym.name}"
            owner_class = sym.name.rsplit(".", 1)[0] if sym.kind == "method" else None
            for call in sym.calls:
                short = call.rsplit(".", 1)[-1]
                if short.startswith("__") and short.endswith("__"):
                    continue  # dunders (__class__, __init__) are too generic to resolve
                callee: str | None = None
                if call.split(".")[0] in {"self", "this", "cls"}:
                    # Resolve only within the caller's own class; a global name match
                    # here would usually be a different class's method.
                    candidate = f"{path}::{owner_class}.{short}" if owner_class else ""
                    callee = candidate if candidate in known else None
                else:
                    cands = by_short.get(short, [])
                    same_file = [c for c in cands if c[0] == path]
                    pick = same_file if same_file else cands
                    if len(pick) == 1:
                        callee = f"{pick[0][0]}::{pick[0][1]}"
                if callee and callee != caller:
                    edges.setdefault((caller, callee), None)
    return [CallEdge(caller=a, callee=b) for a, b in edges]


def _assemble(
    files: dict[str, FileInfo], skipped: int, *, repo: str, repo_url: str, branch: str, sha: str
) -> Manifest:
    files = dict(sorted(files.items()))
    entry_points = [e for info in files.values() for e in info.entry_points]
    edges = resolve_call_edges(files)
    return Manifest(
        repo=repo,
        repo_url=repo_url,
        branch=branch,
        last_commit_sha=sha,
        updated_at=now_iso(),
        stats=ManifestStats(
            files_parsed=len(files),
            files_skipped=skipped,
            symbols=sum(len(i.symbols) for i in files.values()),
            entry_points=len(entry_points),
            call_edges=len(edges),
        ),
        entry_points=entry_points,
        files=files,
        call_edges=edges,
    )


def build_manifest(repo_dir: Path, *, repo: str, repo_url: str, branch: str, sha: str) -> Manifest:
    """Full parse of every source file in the clone."""
    files: dict[str, FileInfo] = {}
    skipped = 0
    for rel in iter_repo_files(repo_dir):
        info = parse_file(repo_dir, rel) if is_parseable(rel) else None
        if info is None:
            skipped += 1
        else:
            files[rel] = info
    return _assemble(files, skipped, repo=repo, repo_url=repo_url, branch=branch, sha=sha)


def update_manifest(
    previous: Manifest, repo_dir: Path, changed: Iterable[str], *, sha: str
) -> Manifest:
    """Re-parse only the changed paths (added, modified or deleted) and rebuild aggregates."""
    files = dict(previous.files)
    for rel in changed:
        files.pop(rel, None)
        info = parse_file(repo_dir, rel) if is_parseable(rel) else None
        if info is not None:
            files[rel] = info
    skipped = sum(1 for _ in iter_repo_files(repo_dir)) - len(files)
    return _assemble(
        files,
        skipped,
        repo=previous.repo,
        repo_url=previous.repo_url,
        branch=previous.branch,
        sha=sha,
    )
